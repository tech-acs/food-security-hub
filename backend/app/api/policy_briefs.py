"""M1 policy briefs: framing, evidence, judgment, sign-off and clearance. Every rule is enforced in
`app.services.policy_brief` and `app.services.review`; submission and publication use the ordinary brief routes."""
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.food_security import _iso3
from app.db import get_db, session_scope
from app.models import Brief, EvidencePack
from app.models.common import Role
from app.registry import policy_briefs as R
from app.security import Principal, require_role
from app.services import policy_brief as P
from app.services import review
from app.services.briefs import NOTICE_RUN, PREVIOUS_RUN
from app.services.review import WorkflowError

router = APIRouter(prefix="/api/v1", tags=["policy-briefs"])
analyst = require_role(Role.analyst)


class DecisionIn(BaseModel):
    question: str = Field(max_length=2000)
    owner: str = Field("", max_length=2000)
    purpose: str = Field("", max_length=2000)
    why_now: str = Field("", max_length=4000)
    stakes: str = Field("", max_length=4000)
    persona: str = Field("", max_length=2000)
    audience_layer: str = "L2"
    edition: str = "operational"


class PolicyBriefIn(DecisionIn):
    domain: str
    title: str | None = Field(None, max_length=300)
    tiers: dict[str, str] = Field(default_factory=dict)
    waivers: dict[str, str] = Field(default_factory=dict)


class DecisionEditIn(DecisionIn):
    base_version: int


class RecommendationIn(BaseModel):
    actor: str = Field(max_length=2000)
    action: str = Field(max_length=4000)
    horizon: str
    expected_effect: str = Field(max_length=4000)
    evidence: list[str] = Field(default_factory=list, max_length=30)
    ai_assisted: bool = False


class JudgmentIn(BaseModel):
    base_version: int
    implications: str | None = Field(None, max_length=20_000)  # None: keep what is stored
    recommendations: list[RecommendationIn] | None = Field(None, max_length=20)


class ChangeIn(BaseModel):
    target: str = Field(max_length=60)
    text: str = Field(max_length=20_000)


class FixIn(BaseModel):
    base_version: int
    request_id: str | None = Field(None, max_length=64)
    changes: list[ChangeIn] = Field(min_length=1, max_length=40)


class EvidenceIn(BaseModel):
    base_version: int
    tiers: dict[str, str] | None = None
    waivers: dict[str, str] | None = None


class SignoffIn(BaseModel):
    content_hash: str = Field(max_length=64)
    sections: list[str]


class AnswerIn(BaseModel):
    answer: Literal["acceptable", "changes_required", "not_applicable"] | None = None
    reason: str = Field("", max_length=2000)


class VerdictIn(BaseModel):
    verdict: Literal["suitable", "limited", "unsuitable"] | None = None
    reason: str = Field("", max_length=2000)


class ClearanceIn(BaseModel):
    content_hash: str = Field(max_length=64)
    checklist_fingerprint: str = Field(max_length=64)
    answers: dict[str, AnswerIn] = Field(default_factory=dict)
    suitability: dict[str, VerdictIn] = Field(default_factory=dict)
    note: str | None = Field(None, max_length=4000)
    authorize: bool = False


def _refuse(e: Exception):
    raise HTTPException(e.status if isinstance(e, WorkflowError) else 422, str(e))


@router.get("/policy-briefs/meta")
def meta(p: Principal = Depends(analyst)):
    return R.meta()


@router.get("/food-security/{iso3}/policy-evidence")
def evidence_held(iso3: str, db: Session = Depends(get_db), p: Principal = Depends(analyst)):
    """The kinds of evidence M1 holds for the country and their periods, without any figure."""
    iso3 = _iso3(iso3)
    return {"iso3": iso3, "held": P.evidence_held(db, iso3)}


@router.post("/food-security/{iso3}/policy-brief", status_code=201)
def create(iso3: str, body: PolicyBriefIn, p: Principal = Depends(analyst)):
    """Frame a decision, then build its evidence and draft the brief. The decision is committed first: if no planned
    evidence exists the question stays on record, unanswered."""
    from app.api.publishing import brief_out
    iso3 = _iso3(iso3)
    try:
        with session_scope() as s:
            question_id, decision = P.store_decision(s, iso3, body.model_dump(), p.id)
        with session_scope() as s:
            b, v = P.create(s, iso3, decision, question_id, title=body.title, actor=p.id)
            return brief_out(s, b, v, p)
    except (WorkflowError, ValueError) as e:
        _refuse(e)


def _visible(s: Session, brief_id: str, p: Principal) -> Brief:
    b = s.get(Brief, brief_id)
    v = review.current_version(s, b) if b else None
    pack = s.get(EvidencePack, v.evidence_pack_id) if v else None
    if pack is None or (pack.restricted and not p.can_access_restricted):
        raise HTTPException(404, "Brief not found")
    if v.decision is None:
        raise HTTPException(404, "This brief was not framed as a policy brief")
    return b


def _edited(brief_id: str, p: Principal, change) -> dict:
    try:
        with session_scope() as s:
            b = _visible(s, brief_id, p)
            v = change(s)
            return {"id": b.id, "state": b.state, "version": v.version, "changed_sections": v.changed_sections,
                    "claim_check": v.claim_check, "note": v.note}
    except (WorkflowError, ValueError) as e:
        _refuse(e)


@router.put("/briefs/{brief_id}/decision")
def edit_decision(brief_id: str, body: DecisionEditIn, p: Principal = Depends(analyst)):
    return _edited(brief_id, p, lambda s: P.save_decision(s, brief_id, p.id, base_version=body.base_version, data=body.model_dump()))


@router.put("/briefs/{brief_id}/judgment")
def edit_judgment(brief_id: str, body: JudgmentIn, p: Principal = Depends(analyst)):
    """Implications, or all recommendations (numbered P1..Pn as listed), or both in one save."""
    return _edited(brief_id, p, lambda s: P.save_judgment(
        s, brief_id, p.id, base_version=body.base_version, implications=body.implications,
        recommendations=None if body.recommendations is None else [r.model_dump() for r in body.recommendations]))


@router.put("/briefs/{brief_id}/fix")
def fix(brief_id: str, body: FixIn, p: Principal = Depends(analyst)):
    """Accept corrections of failed checks (POST /briefs/{id}/ai with task `fix` proposes them), as given or reworded."""
    return _edited(brief_id, p, lambda s: P.save_fix(s, brief_id, p.id, base_version=body.base_version, request_id=body.request_id,
                                                     changes=[c.model_dump() for c in body.changes]))


@router.post("/briefs/{brief_id}/evidence")
def rebuild(brief_id: str, body: EvidenceIn, p: Principal = Depends(analyst)):
    """Read the planned evidence again, freeze a new pack and rewrite the evidence sections; judgment is kept."""
    return _edited(brief_id, p, lambda s: P.rebuild_evidence(s, brief_id, p.id, base_version=body.base_version,
                                                             tiers=body.tiers, waivers=body.waivers))


@router.put("/briefs/{brief_id}/signoff")
def signoff(brief_id: str, body: SignoffIn, p: Principal = Depends(analyst)):
    try:
        with session_scope() as s:
            _visible(s, brief_id, p)
            row = P.sign_off(s, brief_id, p.id, content_hash=body.content_hash, sections=body.sections)
            return {"version": row.version, "content_hash": row.content_hash, "signed_at": row.signed_at}
    except WorkflowError as e:
        _refuse(e)


@router.put("/briefs/{brief_id}/clearance")
def clearance(brief_id: str, body: ClearanceIn, p: Principal = Depends(require_role(Role.reviewer))):
    """Save the reviewer's answers; with `authorize`, also authorize the release. The answers are committed first, so a
    refused authorization loses nothing."""
    args = dict(actor=p.id, actor_role=p.role, content_hash=body.content_hash, checklist_fingerprint=body.checklist_fingerprint,
                answers={k: x.model_dump() for k, x in body.answers.items()},
                suitability={k: x.model_dump() for k, x in body.suitability.items()}, note=body.note)
    try:
        for authorize in ([False, True] if body.authorize else [False]):
            with session_scope() as s:
                b = _visible(s, brief_id, p)
                row = P.save_clearance(s, brief_id, authorize=authorize, **args)
                out = {"authorized": row.authorized, "state": b.state, "updated_at": row.updated_at}
        return out
    except WorkflowError as e:
        _refuse(e)


# ------------------------------------------------------------------ the page's view of the workflow
def _step(n: int, key: str, done: bool, who: str, action: str | None = None, blockers: list | None = None) -> dict:
    return {"n": n, "key": key, "done": done, "who": who, "next_action": None if done else action, "blockers": [] if done else blockers or []}


@router.get("/briefs/{brief_id}/workflow")
def workflow(brief_id: str, db: Session = Depends(get_db), p: Principal = Depends(analyst)):
    """The numbered steps, who acts next and what blocks them. The server owns this logic; the page displays it."""
    from app.api.publishing import _names
    from app.config import get_settings
    from app.services import brief_checks
    b = _visible(db, brief_id, p)
    v = review.current_version(db, b)
    snap, d = db.get(EvidencePack, v.evidence_pack_id).snapshot, v.decision
    checks = brief_checks.run(db, b, v)
    failed = {}
    for c in checks:
        if c["status"] == "fail":
            failed.setdefault("framing" if c["section"] == "decision" else "evidence" if c["section"] == "evidence" else
                              c["section"] if c["section"] in ("implications", "recommendations") else "draft", []).append(
                {"check": c["id"], "text": f"{c['title']}: {c['detail']}", "section": c["section"], "action": c["action"]})
    sign, cleared = P.signoff_for(db, v), P.clearance_for(db, v)
    mine = P.clearance_for(db, v, authorized=False, reviewer_id=p.id)
    names = _names(db, {sign.signed_by if sign else None, cleared.reviewer_id if cleared else None})
    items = [i for i in review.items_for(db, b) if i.status != "invalidated"]
    open_items = sum(i.status != "approved" for i in items)
    past_review = b.state in ("approved", "published", "corrected", "superseded")
    submitted = b.state == "in_review" or past_review
    steps = [
        _step(1, "decision", "framing" not in failed, "author", "Complete the decision.", failed.get("framing")),
        _step(2, "plan", True, "author"),
        _step(3, "evidence", "evidence" not in failed, "author", "Rebuild the evidence.", failed.get("evidence")),
        _step(4, "draft", "draft" not in failed, "author", "Correct the text.", failed.get("draft")),
        _step(5, "implications", "implications" not in failed, "author", "Write what the findings mean for the decision.", failed.get("implications")),
        _step(6, "recommendations", "recommendations" not in failed, "author", "Add or correct the recommendations.", failed.get("recommendations")),
        _step(7, "signoff", submitted, "author", "Submit the brief for review." if sign else "Read every section and sign off."),
        _step(8, "review", past_review, "reviewer",
              f"Approve the {open_items} open sections, answer the checklist and authorize the release." if open_items else
              "Answer the checklist and authorize the release."),
        _step(9, "publish", b.published_version == b.current_version, "publisher", "Publish the brief."),
    ]
    is_author = p.id in review.authors(db, b)
    status = {r["product_id"]: r for r in snap["runs"]}
    evidence = [{**r, "status": status[r["product_id"]]["status"] if r["product_id"] in status else "excluded",
                 "gaps": [g["requirement"] for g in status.get(r["product_id"], {}).get("eligibility", {}).get("gaps") or []]}
                for r in d["plan"]]
    editable = b.state != "superseded"
    return {"brief_id": b.id, "iso3": b.geography.get("iso3"), "state": b.state, "version": v.version, "content_hash": v.content_hash, "as_of": (b.period or {}).get("as_of"),
            "today": date.today().isoformat(), "decision": {k: x for k, x in d.items() if k not in ("plan", "checklist")},
            "steps": steps, "current": next((x["n"] for x in steps if not x["done"]), None), "checks": checks,
            "evidence": evidence, "notices": len(snap.get(NOTICE_RUN) or []), "previous": snap.get(PREVIOUS_RUN),
            "implications": next(x["body"] for x in v.sections if x["key"] == "implications"),
            "recommendations": v.recommendations or [], "sign_sections": P.signable(v),
            "signoff": {"by": names.get(sign.signed_by, sign.signed_by), "at": sign.signed_at} if sign else None,
            "checklist": {"version": d["checklist_version"], "fingerprint": R.fingerprint(d["checklist"]), "items": d["checklist"]},
            "judged_products": P.judged_products(snap), "open_items": open_items,
            "my_clearance": {"answers": mine.answers, "suitability": mine.suitability, "note": mine.note, "authorized": mine.authorized,
                             "problems": P.clearance_problems(d, P.judged_products(snap), mine.answers, mine.suitability)} if mine else None,
            "clearance": {"by": names.get(cleared.reviewer_id, cleared.reviewer_id), "at": cleared.updated_at,
                          "self_review": cleared.reviewer_id in review.authors(db, b)} if cleared else None,
            "can": {"edit": editable, "sign": is_author and b.state in ("draft", "changes_requested"),
                    "clear": p.at_least(Role.reviewer) and b.state == "in_review" and (not is_author or get_settings().allow_self_review)}}
