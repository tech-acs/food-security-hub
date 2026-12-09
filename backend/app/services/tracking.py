"""Decision questions, verification requests, decisions and implementation actions.

Decisions are recorded separately from actions and outcomes. Completing an action records follow-up evidence;
it never claims causal impact. Every change appends to the record's `history` and to the audit log.
"""
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    ActionItem, AuditEvent, Brief, BriefVersion, DecisionQuestion, DecisionRecord, Observation, Publication,
    VerificationRequest,
)
from app.services.review import WorkflowError

ACTION_STATUSES = ("planned", "in_progress", "done", "blocked", "cancelled")
EVIDENCE_KINDS = ("brief", "publication", "observation", "url", "note")


def _now() -> datetime:
    return datetime.now(UTC)


def _audit(s: Session, actor: str, action: str, etype: str, eid: str, **detail) -> None:
    s.add(AuditEvent(actor_id=actor, action=action, entity_type=etype, entity_id=eid, detail=detail))


def _hist(entry: dict, actor: str) -> dict:
    return {"at": _now().isoformat(), "by": actor, **entry}


# ------------------------------------------------------------------ decision questions
def create_question(s: Session, actor: str, *, question: str, workflow: str, owner_institution: str | None,
                    deadline: date | None, geography: dict, period: dict, evidence_requirements: list) -> DecisionQuestion:
    q = DecisionQuestion(question=question, workflow=workflow, owner_id=actor, owner_institution=owner_institution,
                         deadline=deadline, geography=geography, period=period,
                         evidence_requirements=evidence_requirements, status="open")
    s.add(q)
    s.flush()
    _audit(s, actor, "question.created", "decision_question", q.id, workflow=workflow)
    return q


def update_question(s: Session, actor: str, question_id: str, *, status: str, note: str,
                    deadline: date | None) -> DecisionQuestion:
    q = s.get(DecisionQuestion, question_id)
    if q is None:
        raise WorkflowError("Decision question not found", 404)
    if status not in ("open", "answered", "closed"):
        raise WorkflowError("status must be open, answered or closed", 422)
    entry = {"event": "updated", "from": q.status, "to": status, "note": note}
    if deadline:
        entry["deadline"] = deadline.isoformat()
        q.deadline = deadline
    q.history = (q.history or []) + [_hist(entry, actor)]
    q.status = status
    _audit(s, actor, "question.updated", "decision_question", q.id, status=status)
    return q


# ------------------------------------------------------------------ verification requests
def _check_claims_exist(s: Session, brief: Brief, claim_ids: list[str]) -> list[str]:
    v = s.scalar(select(BriefVersion).where(BriefVersion.brief_id == brief.id, BriefVersion.version == brief.current_version))
    claims = {c["id"]: c for c in v.claims}
    missing = [c for c in claim_ids if c not in claims]
    if missing:
        raise WorkflowError(f"Unknown claim(s) in the current version: {missing}", 422)
    return sorted({o for c in claim_ids for o in claims[c].get("observation_ids", [])})


def create_verification(s: Session, actor: str, *, brief_id: str | None, claim_ids: list[str],
                        observation_ids: list[str], addressed_to: str, contact: str | None, question: str,
                        blocking: bool, due_date: date | None) -> VerificationRequest:
    obs = list(observation_ids)
    if brief_id:
        b = s.get(Brief, brief_id)
        if b is None:
            raise WorkflowError("Brief not found", 404)
        obs = sorted(set(obs) | set(_check_claims_exist(s, b, claim_ids)))
    unknown = [o for o in obs if s.get(Observation, o) is None]
    if unknown:
        raise WorkflowError(f"Unknown observation(s): {unknown[:5]}", 422)
    vr = VerificationRequest(brief_id=brief_id, claim_ids=claim_ids, observation_ids=obs, addressed_to=addressed_to,
                             contact=contact, question=question, blocking=blocking, due_date=due_date, status="open",
                             created_by=actor, history=[_hist({"event": "opened"}, actor)])
    s.add(vr)
    s.flush()
    _audit(s, actor, "verification.opened", "verification_request", vr.id, brief=brief_id, blocking=blocking)
    return vr


def record_verification_response(s: Session, actor: str, vr_id: str, *, status: str, response: str) -> VerificationRequest:
    vr = s.get(VerificationRequest, vr_id)
    if vr is None:
        raise WorkflowError("Verification request not found", 404)
    if status not in ("confirmed", "disputed", "withdrawn"):
        raise WorkflowError("status must be confirmed, disputed or withdrawn", 422)
    if vr.status in ("confirmed", "withdrawn"):
        raise WorkflowError(f"Request is already {vr.status}")
    if not response.strip():
        raise WorkflowError("Record the response or the reason", 422)
    vr.history = vr.history + [_hist({"event": status, "from": vr.status, "response": response}, actor)]
    vr.status, vr.response, vr.responded_at = status, response.strip(), _now()
    _audit(s, actor, f"verification.{status}", "verification_request", vr.id, brief=vr.brief_id)
    return vr


# ------------------------------------------------------------------ decisions and actions
def create_decision(s: Session, actor: str, *, question_id: str | None, publication_id: str | None,
                    decided_by_institution: str, decision_date: date, summary: str) -> DecisionRecord:
    if publication_id and s.get(Publication, publication_id) is None:
        raise WorkflowError("Publication not found", 404)
    if question_id and s.get(DecisionQuestion, question_id) is None:
        raise WorkflowError("Decision question not found", 404)
    d = DecisionRecord(question_id=question_id, publication_id=publication_id,
                       decided_by_institution=decided_by_institution, decision_date=decision_date, summary=summary,
                       status="recorded", recorded_by=actor, history=[_hist({"event": "recorded"}, actor)])
    s.add(d)
    s.flush()
    _audit(s, actor, "decision.recorded", "decision_record", d.id, publication=publication_id)
    return d


def revise_decision(s: Session, actor: str, decision_id: str, *, status: str, summary: str | None, note: str) -> DecisionRecord:
    d = s.get(DecisionRecord, decision_id)
    if d is None:
        raise WorkflowError("Decision not found", 404)
    if status not in ("revised", "rescinded"):
        raise WorkflowError("status must be revised or rescinded", 422)
    if d.status == "rescinded":
        raise WorkflowError("A rescinded decision cannot be changed")
    d.history = d.history + [_hist({"event": status, "previous_summary": d.summary, "note": note}, actor)]
    d.status = status
    if summary:
        d.summary = summary
    _audit(s, actor, f"decision.{status}", "decision_record", d.id)
    return d


def _validate_evidence(s: Session, refs: list[dict]) -> list[dict]:
    out = []
    for ref in refs:
        kind, rid = ref.get("kind"), ref.get("id")
        if kind not in EVIDENCE_KINDS:
            raise WorkflowError(f"evidence kind must be one of {EVIDENCE_KINDS}", 422)
        model = {"brief": Brief, "publication": Publication, "observation": Observation}.get(kind)
        if model is not None and s.get(model, rid) is None:
            raise WorkflowError(f"{kind} {rid} not found", 422)
        if kind == "url" and not str(rid or "").startswith(("https://", "http://")):
            raise WorkflowError("url evidence must be an http(s) URL", 422)
        out.append({"kind": kind, "id": rid, "note": ref.get("note"), "added_at": _now().isoformat()})
    return out


def create_action(s: Session, actor: str, decision_id: str, *, description: str, responsible_institution: str,
                  responsible_person: str | None, deadline: date | None, follow_up_date: date | None,
                  supporting_evidence: list[dict]) -> ActionItem:
    if s.get(DecisionRecord, decision_id) is None:
        raise WorkflowError("Decision not found", 404)
    a = ActionItem(decision_id=decision_id, description=description, responsible_institution=responsible_institution,
                   responsible_person=responsible_person, deadline=deadline, follow_up_date=follow_up_date,
                   status="planned", supporting_evidence=_validate_evidence(s, supporting_evidence),
                   history=[_hist({"event": "created", "status": "planned"}, actor)])
    s.add(a)
    s.flush()
    _audit(s, actor, "action.created", "action_item", a.id, decision=decision_id)
    return a


def update_action(s: Session, actor: str, action_id: str, *, status: str | None, note: str | None,
                  add_evidence: list[dict], follow_up_date: date | None, deadline: date | None) -> ActionItem:
    a = s.get(ActionItem, action_id)
    if a is None:
        raise WorkflowError("Action not found", 404)
    if status and status not in ACTION_STATUSES:
        raise WorkflowError(f"status must be one of {ACTION_STATUSES}", 422)
    if a.status in ("done", "cancelled") and status and status != a.status:
        raise WorkflowError(f"A {a.status} action is closed; record a new action instead")
    if status in ("blocked", "cancelled") and not (note or "").strip():
        raise WorkflowError(f"A note is required when an action is {status}", 422)
    if status == "done" and not (add_evidence or a.supporting_evidence):
        raise WorkflowError("Record follow-up evidence before marking an action done", 422)
    entry = {"event": "updated", "note": note}
    if status and status != a.status:
        entry.update({"from": a.status, "to": status})
        a.status = status
    if add_evidence:
        ev = _validate_evidence(s, add_evidence)
        a.supporting_evidence = a.supporting_evidence + ev
        entry["evidence_added"] = len(ev)
    if follow_up_date:
        entry["follow_up_date"] = follow_up_date.isoformat()
        a.follow_up_date = follow_up_date
    if deadline:
        entry["deadline"] = deadline.isoformat()
        a.deadline = deadline
    a.history = a.history + [_hist(entry, actor)]
    a.updated_at = _now()
    _audit(s, actor, "action.updated", "action_item", a.id, **{k: v for k, v in entry.items() if k != "event"})
    return a


def action_out(a: ActionItem, today: date | None = None) -> dict:
    today = today or date.today()
    open_ = a.status in ("planned", "in_progress", "blocked")
    return {"id": a.id, "decision_id": a.decision_id, "description": a.description,
            "responsible_institution": a.responsible_institution, "responsible_person": a.responsible_person,
            "deadline": a.deadline, "follow_up_date": a.follow_up_date, "status": a.status,
            "overdue": bool(open_ and a.deadline and a.deadline < today),
            "follow_up_due": bool(open_ and a.follow_up_date and a.follow_up_date <= today),
            "supporting_evidence": a.supporting_evidence, "history": a.history,
            "created_at": a.created_at, "updated_at": a.updated_at}
