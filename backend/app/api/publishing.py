"""M5 review and publication, verification requests and the decision/action register (M9 workspace).

Every rule is enforced in `app.services.review` / `app.services.tracking`; these routes only map roles, scope
and errors. Drafts and internal review records are never served to anonymous or viewer principals.
"""
from datetime import date

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db, session_scope
from app.models import (
    ActionItem, AuditEvent, Brief, BriefVersion, DecisionQuestion, DecisionRecord, EvidencePack, Publication,
    ReviewComment, ReviewItem, User, VerificationRequest,
)
from app.models.common import ROLE_RANK, Role
from app.pipeline import object_store
from app.security import Principal, current_principal, require_role
from app.services import exports, review, tracking
from app.services.review import WorkflowError

router = APIRouter(prefix="/api/v1", tags=["review-publication"])


def _names(db: Session, ids) -> dict:
    ids = {i for i in ids if i}
    return {u.id: u.name for u in db.scalars(select(User).where(User.id.in_(ids)))} if ids else {}


def _err(e: WorkflowError):
    raise HTTPException(e.status, str(e))


def _internal(p: Principal) -> bool:
    return p.is_authenticated and p.at_least(Role.analyst)


def _visible_pack(s: Session, v: BriefVersion, p: Principal) -> EvidencePack:
    pack = s.get(EvidencePack, v.evidence_pack_id)
    if pack.restricted and not p.can_access_restricted:
        raise HTTPException(404, "Brief not found")
    return pack


def _publication_out(pub: Publication, b: Brief | None = None) -> dict:
    return {"id": pub.id, "brief_id": pub.brief_id, "brief_title": b.title if b else None,
            "workflow": b.workflow if b else None, "brief_version": pub.brief_version, "kind": pub.kind,
            "status": pub.status, "note": pub.note, "published_at": pub.published_at, "content_hash": pub.content_hash,
            "evidence_pack_id": pub.evidence_pack_id, "supersedes_id": pub.supersedes_id,
            "formats": {k: {"sha256": a["sha256"], "bytes": a["bytes"]} for k, a in (pub.artifacts or {}).items()}}


def brief_out(s: Session, b: Brief, v: BriefVersion, p: Principal) -> dict:
    pack = s.get(EvidencePack, v.evidence_pack_id)
    pub = s.scalar(select(Publication).where(Publication.brief_id == b.id, Publication.brief_version == v.version))
    out = {"id": b.id, "workflow": b.workflow, "title": b.title, "audience": b.audience, "state": b.state,
           "geography": b.geography, "period": b.period, "version": v.version, "current_version": b.current_version
           if _internal(p) else b.published_version, "published_version": b.published_version,
           "evidence_pack_id": v.evidence_pack_id, "evidence_pack_snapshot_hash": pack.snapshot_hash if pack else None,
           "sections": v.sections, "claims": v.claims, "assumptions": v.assumptions, "content_hash": v.content_hash,
           "generation": v.generation, "claim_check": v.claim_check, "edit_kind": v.edit_kind,
           "changed_sections": v.changed_sections, "superseded_by_id": b.superseded_by_id,
           "publication": _publication_out(pub) if pub else None}
    if v.decision is not None:
        from app.services import brief_checks
        d = v.decision
        out["decision"] = {k: d[k] for k in ("question", "domain", "owner", "purpose", "why_now", "stakes", "persona", "edition",
                                             "audience_layer")}
        out["recommendations"] = v.recommendations or []
        out["checks_since_clearance"] = [{k: c[k] for k in ("id", "title", "action")} for c in brief_checks.since_clearance(s, b, v)] \
            if b.state in ("approved", "published", "corrected") else []
    if _internal(p):
        out["review_stages"] = b.review_stages
        out["evidence_status"] = review.evidence_status(s, b)
        out["publication_blockers"] = review.publication_blockers(s, b)
    return out


# ------------------------------------------------------------------ briefs: read
@router.get("/briefs")
def list_briefs(state: str | None = None, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=200),
                db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    q = select(Brief).order_by(Brief.created_at.desc(), Brief.id).offset(offset).limit(limit)
    if not _internal(p):
        q = q.where(Brief.published_version.is_not(None))  # drafts are never public
    elif state:
        q = q.where(Brief.state == state)
    return [{"id": b.id, "title": b.title, "workflow": b.workflow, "state": b.state, "created_at": b.created_at,
             "updated_at": b.updated_at, "current_version": b.current_version if _internal(p) else b.published_version,
             "published_version": b.published_version, "superseded_by_id": b.superseded_by_id}
            for b in db.scalars(q)]


@router.get("/briefs/{brief_id}")
def get_brief(brief_id: str, version: int | None = None, db: Session = Depends(get_db),
              p: Principal = Depends(current_principal)):
    b = db.get(Brief, brief_id)
    internal = _internal(p)
    if b is None or (not internal and b.published_version is None):
        raise HTTPException(404, "Brief not found")
    if not internal:
        published = set(db.scalars(select(Publication.brief_version).where(Publication.brief_id == b.id)))
        version = version if version in published else b.published_version
    v = review.current_version(db, b, version or b.current_version)
    if v is None:
        raise HTTPException(404, "Version not found")
    _visible_pack(db, v, p)
    return brief_out(db, b, v, p)


@router.get("/briefs/{brief_id}/versions")
def list_versions(brief_id: str, db: Session = Depends(get_db), p: Principal = Depends(require_role(Role.analyst))):
    b = db.get(Brief, brief_id)
    if b is None:
        raise HTTPException(404, "Brief not found")
    rows = db.scalars(select(BriefVersion).where(BriefVersion.brief_id == b.id).order_by(BriefVersion.version)).all()
    pubs = {x.brief_version: x for x in db.scalars(select(Publication).where(Publication.brief_id == b.id))}
    names = _names(db, {v.created_by for v in rows})
    return [{"version": v.version, "edit_kind": v.edit_kind, "parent_version": v.parent_version,
             "changed_sections": v.changed_sections, "content_hash": v.content_hash, "evidence_pack_id": v.evidence_pack_id,
             "claim_check_passed": (v.claim_check or {}).get("passed"), "created_by": v.created_by,
             "created_by_name": names.get(v.created_by),
             "created_at": v.created_at, "note": v.note,
             "publication": _publication_out(pubs[v.version]) if v.version in pubs else None} for v in rows]


@router.get("/briefs/{brief_id}/review")
def brief_review(brief_id: str, db: Session = Depends(get_db), p: Principal = Depends(require_role(Role.analyst))):
    b = db.get(Brief, brief_id)
    if b is None:
        raise HTTPException(404, "Brief not found")
    items = db.scalars(select(ReviewItem).where(ReviewItem.brief_id == b.id).order_by(ReviewItem.created_at)).all()
    comments = db.scalars(select(ReviewComment).where(ReviewComment.review_item_id.in_([i.id for i in items]))
                          .order_by(ReviewComment.created_at)).all() if items else []
    names = {u.id: u.name for u in db.scalars(select(User).where(User.id.in_(
        {i.reviewer_id for i in items} | {c.author_id for c in comments})))}
    by_item: dict = {}
    for c in comments:
        by_item.setdefault(c.review_item_id, []).append({"id": c.id, "author": names.get(c.author_id, c.author_id),
                                                         "body": c.body, "created_at": c.created_at})
    vrs = db.scalars(select(VerificationRequest).where(VerificationRequest.brief_id == b.id)
                     .order_by(VerificationRequest.created_at)).all()
    return {"brief_id": b.id, "state": b.state, "current_version": b.current_version, "review_stages": b.review_stages,
            "self_review_allowed": review.get_settings().allow_self_review,
            "is_author": p.id in review.authors(db, b),
            "assignments": _assignments_out(db, b),
            "can_assign": b.state in review.ASSIGNABLE_STATES and (
                p.id in review.authors(db, b) or p.at_least(Role.reviewer)),
            "items": [{"id": i.id, "version": i.brief_version, "stage": i.stage, "target": i.target, "status": i.status,
                       "reviewer": names.get(i.reviewer_id, i.reviewer_id), "responded_at": i.responded_at,
                       "carried_forward_from": i.carried_forward_from, "current": i.brief_version == b.current_version,
                       "comments": by_item.get(i.id, [])} for i in items],
            "verification_requests": [_vr_out(x) for x in vrs],
            "publication_blockers": review.publication_blockers(db, b)}


@router.get("/briefs/{brief_id}/audit")
def brief_audit(brief_id: str, db: Session = Depends(get_db), p: Principal = Depends(require_role(Role.analyst))):
    rows = db.scalars(select(AuditEvent).where(AuditEvent.entity_type == "brief", AuditEvent.entity_id == brief_id)
                      .order_by(AuditEvent.at)).all()
    names = _names(db, {a.actor_id for a in rows})
    return [{"action": a.action, "actor_id": a.actor_id, "actor": names.get(a.actor_id), "detail": a.detail, "at": a.at}
            for a in rows]


@router.get("/briefs/{brief_id}/export/{fmt}")
def export_draft(brief_id: str, fmt: str, version: int | None = None, db: Session = Depends(get_db),
                 p: Principal = Depends(require_role(Role.analyst))):
    """Internal preview export of any version (marked DRAFT unless it is the published version)."""
    try:
        layer, _ = exports.split_format(fmt)
    except KeyError:
        raise HTTPException(404, "Unknown format")
    b = db.get(Brief, brief_id)
    if b is None:
        raise HTTPException(404, "Brief not found")
    v = review.current_version(db, b, version or b.current_version)
    if v is None:
        raise HTTPException(404, "Version not found")
    _visible_pack(db, v, p)
    pub = db.scalar(select(Publication).where(Publication.brief_id == b.id, Publication.brief_version == v.version))
    from app.services import brief_checks
    older = [c["title"] for c in brief_checks.since_clearance(db, b, v)]
    doc = exports.build_document(db, b, v, publication=pub, audience_scope="internal",
                                 can_access_restricted=p.can_access_restricted, older_checks=older)
    try:
        data, suffix, mime = exports.render(doc, fmt)
    except KeyError:
        raise HTTPException(404, "This brief has no such edition")
    except exports.DoesNotFit as e:
        raise HTTPException(409, f"Export refused: {e}. Shorten the first recommendation, the implications or the decision text.")
    return Response(data, media_type=mime, headers={
        "Content-Disposition": f'attachment; filename="brief-{b.id[:8]}-v{v.version}{"" if layer == "L3" else f"-{layer}"}{"" if pub else "-draft"}{suffix}"'})


# ------------------------------------------------------------------ briefs: change
class SubmitIn(BaseModel):
    stages: list[str] | None = None
    # optional stage -> reviewer user id, applied with the submission (all or nothing)
    assignees: dict[str, str] | None = None


def _assignments_out(db: Session, b: Brief) -> list[dict]:
    rows = review.assignments(db, b)
    names = _names(db, rows.values())
    return [{"stage": st, "reviewer_id": rows[st], "reviewer_name": names.get(rows[st])}
            for st in review.STAGES if st in rows and st in (b.review_stages or [])]


@router.post("/briefs/{brief_id}/submit")
def submit(brief_id: str, body: SubmitIn, p: Principal = Depends(require_role(Role.analyst))):
    with session_scope() as s:
        try:
            b = review.submit_for_review(s, brief_id, p.id, body.stages)
            for stage, reviewer_id in (body.assignees or {}).items():
                review.assign(s, brief_id, actor=p.id, actor_role=p.role, stage=stage, reviewer_id=reviewer_id or None)
        except WorkflowError as e:
            _err(e)
        return {"id": b.id, "state": b.state, "review_stages": b.review_stages,
                "assignments": _assignments_out(s, b)}


class AssignIn(BaseModel):
    reviewer_id: str | None = Field(default=None, max_length=64)


@router.put("/briefs/{brief_id}/assignments/{stage}")
def assign_reviewer(brief_id: str, stage: str, body: AssignIn, p: Principal = Depends(require_role(Role.analyst))):
    """Assign the reviewer expected to clear one stage; `reviewer_id: null` removes the assignment."""
    with session_scope() as s:
        try:
            b = review.assign(s, brief_id, actor=p.id, actor_role=p.role, stage=stage, reviewer_id=body.reviewer_id)
        except WorkflowError as e:
            _err(e)
        s.flush()
        return {"id": b.id, "assignments": _assignments_out(s, b)}


@router.get("/reviewers")
def list_reviewers(db: Session = Depends(get_db), p: Principal = Depends(require_role(Role.analyst))):
    """Active users who can be assigned a review stage (names and roles only)."""
    eligible = [r.value for r in Role if ROLE_RANK[r] >= ROLE_RANK[Role.reviewer]]
    rows = db.scalars(select(User).where(User.status == "active", User.role.in_(eligible)).order_by(User.name))
    return [{"id": u.id, "name": u.name, "role": u.role} for u in rows]


class EditIn(BaseModel):
    sections: dict[str, str] = Field(min_length=1)
    note: str | None = Field(default=None, max_length=2000)


@router.put("/briefs/{brief_id}/sections")
def edit(brief_id: str, body: EditIn, p: Principal = Depends(require_role(Role.analyst))):
    if any(len(t) > 50_000 for t in body.sections.values()):
        raise HTTPException(413, "Section too long")
    with session_scope() as s:
        try:
            v = review.edit_sections(s, brief_id, p.id, body.sections, body.note)
        except WorkflowError as e:
            _err(e)
        b = s.get(Brief, brief_id)
        return {"id": b.id, "state": b.state, "version": v.version, "changed_sections": v.changed_sections,
                "claim_check": v.claim_check}


class RedraftIn(BaseModel):
    pack_id: str
    note: str | None = None


@router.post("/briefs/{brief_id}/redraft")
def redraft(brief_id: str, body: RedraftIn, p: Principal = Depends(require_role(Role.analyst))):
    with session_scope() as s:
        pack = s.get(EvidencePack, body.pack_id)
        if pack is None or (pack.restricted and not p.can_access_restricted):
            raise HTTPException(404, "Evidence pack not found")
        try:
            v = review.redraft(s, brief_id, p.id, body.pack_id, body.note)
        except (WorkflowError, ValueError) as e:
            _err(e if isinstance(e, WorkflowError) else WorkflowError(str(e), 400))
        b = s.get(Brief, brief_id)
        return {"id": b.id, "state": b.state, "version": v.version, "changed_sections": v.changed_sections,
                "claim_check": v.claim_check}


class PublishIn(BaseModel):
    kind: str | None = Field(default=None, pattern="^(correction|update)$")
    note: str | None = Field(default=None, max_length=4000)


@router.post("/briefs/{brief_id}/publish", status_code=201)
def publish(brief_id: str, body: PublishIn, p: Principal = Depends(require_role(Role.publisher))):
    with session_scope() as s:
        try:
            pub = review.publish(s, brief_id, actor=p.id, actor_role=p.role, kind=body.kind, note=body.note)
        except WorkflowError as e:
            _err(e)
        return _publication_out(pub, s.get(Brief, brief_id))


class SupersedeIn(BaseModel):
    by_brief_id: str
    note: str = Field(min_length=3, max_length=2000)


@router.post("/briefs/{brief_id}/supersede")
def supersede(brief_id: str, body: SupersedeIn, p: Principal = Depends(require_role(Role.publisher))):
    with session_scope() as s:
        try:
            b = review.supersede(s, brief_id, actor=p.id, actor_role=p.role, by_brief_id=body.by_brief_id, note=body.note)
        except WorkflowError as e:
            _err(e)
        return {"id": b.id, "state": b.state, "superseded_by_id": b.superseded_by_id}


# ------------------------------------------------------------------ review queue and responses
@router.get("/review/queue")
def review_queue(assigned: Literal["me", "unassigned"] | None = None,
                 stage: Literal["technical", "statistical", "policy"] | None = None,
                 db: Session = Depends(get_db), p: Principal = Depends(require_role(Role.reviewer))):
    """Briefs in review. `assigned=me`: a stage is assigned to the caller; `assigned=unassigned`: some stage has
    nobody assigned. `stage` narrows both to that stage (alone: briefs with pending items in it)."""
    briefs = db.scalars(select(Brief).where(Brief.state == "in_review").order_by(Brief.updated_at)).all()
    out = []
    for b in briefs:
        items = [i for i in review.items_for(db, b) if i.status != "invalidated"]
        assigned_rows = _assignments_out(db, b)
        by_stage = {a["stage"]: a["reviewer_id"] for a in assigned_rows}
        stages = [st for st in (b.review_stages or []) if not stage or st == stage]
        my_stages = [st for st in stages if by_stage.get(st) == p.id]
        open_stages = [st for st in stages if st not in by_stage]
        if assigned == "me" and not my_stages:
            continue
        if assigned == "unassigned" and not open_stages:
            continue
        if stage and not assigned and not any(i.stage == stage and i.status == "pending" for i in items):
            continue
        mine = p.id in review.authors(db, b)
        out.append({"brief_id": b.id, "title": b.title, "workflow": b.workflow, "version": b.current_version,
                    "updated_at": b.updated_at, "is_author": mine,
                    "can_review": not mine or review.get_settings().allow_self_review,
                    "pending": sum(i.status == "pending" for i in items),
                    "approved": sum(i.status == "approved" for i in items), "total": len(items),
                    "review_stages": b.review_stages, "assignments": assigned_rows,
                    "assigned_to_me": [st for st in (b.review_stages or []) if by_stage.get(st) == p.id],
                    "my_pending": sum(i.status == "pending" and by_stage.get(i.stage) == p.id for i in items),
                    "items": [{"id": i.id, "stage": i.stage, "target": i.target, "status": i.status,
                               "carried_forward": bool(i.carried_forward_from)} for i in items]})
    return out


class RespondIn(BaseModel):
    decision: str = Field(pattern="^(approve|request_changes)$")
    comment: str | None = Field(default=None, max_length=8000)


@router.post("/review-items/{item_id}/respond")
def respond(item_id: str, body: RespondIn, p: Principal = Depends(require_role(Role.reviewer))):
    with session_scope() as s:
        try:
            item = review.respond(s, item_id, actor=p.id, actor_role=p.role, decision=body.decision, comment=body.comment)
        except WorkflowError as e:
            _err(e)
        b = s.get(Brief, item.brief_id)
        return {"id": item.id, "status": item.status, "brief_state": b.state}


class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=8000)


@router.post("/review-items/{item_id}/comments", status_code=201)
def comment(item_id: str, body: CommentIn, p: Principal = Depends(require_role(Role.analyst))):
    with session_scope() as s:
        try:
            c = review.add_comment(s, item_id, p.id, body.body)
        except WorkflowError as e:
            _err(e)
        return {"id": c.id, "created_at": c.created_at}


# ------------------------------------------------------------------ publications (approved product library)
@router.get("/publications")
def list_publications(include_history: bool = False, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=200),
                      db: Session = Depends(get_db)):
    q = select(Publication, Brief).join(Brief, Brief.id == Publication.brief_id).order_by(Publication.published_at.desc())
    if not include_history:
        q = q.where(Publication.status == "current")
    return [_publication_out(pub, b) | {"brief_state": b.state} for pub, b in db.execute(q.offset(offset).limit(limit))]


@router.get("/publications/{pub_id}")
def get_publication(pub_id: str, db: Session = Depends(get_db)):
    pub = db.get(Publication, pub_id)
    if pub is None:
        raise HTTPException(404, "Publication not found")
    return _publication_out(pub, db.get(Brief, pub.brief_id))


@router.get("/publications/{pub_id}/download/{fmt}")
def download(pub_id: str, fmt: str, db: Session = Depends(get_db)):
    pub = db.get(Publication, pub_id)
    if pub is None or fmt not in (pub.artifacts or {}):
        raise HTTPException(404, "Not found")
    art = pub.artifacts[fmt]
    data = object_store.get(art["key"])
    if object_store.sha256(data) != art["sha256"]:
        raise HTTPException(500, "Stored artifact failed its integrity check")
    layer, kind = exports.split_format(fmt)
    suffix, mime = exports.FORMATS[kind]
    return Response(data, media_type=mime, headers={
        "Content-Disposition": f'attachment; filename="brief-{pub.brief_id[:8]}-v{pub.brief_version}{"" if layer == "L3" else f"-{layer}"}{suffix}"',
        "X-Content-SHA256": art["sha256"]})


# ------------------------------------------------------------------ decision questions
class QuestionIn(BaseModel):
    question: str = Field(min_length=5, max_length=2000)
    workflow: str = Field(pattern="^(price_affordability|supply_import_risk|food_security_situation|other)$")
    owner_institution: str | None = None
    deadline: date | None = None
    geography: dict = Field(default_factory=dict)
    period: dict = Field(default_factory=dict)
    evidence_requirements: list[str] = Field(default_factory=list)


@router.post("/questions", status_code=201)
def create_question(body: QuestionIn, p: Principal = Depends(require_role(Role.analyst))):
    with session_scope() as s:
        q = tracking.create_question(s, p.id, **body.model_dump())
        return _question_out(q)


def _question_out(q: DecisionQuestion) -> dict:
    return {"id": q.id, "question": q.question, "workflow": q.workflow, "owner_institution": q.owner_institution,
            "deadline": q.deadline, "geography": q.geography, "period": q.period,
            "evidence_requirements": q.evidence_requirements, "status": q.status, "created_at": q.created_at,
            "history": q.history}


class QuestionUpdateIn(BaseModel):
    status: str = Field(pattern="^(open|answered|closed)$")
    note: str = Field(min_length=3, max_length=4000)
    deadline: date | None = None


@router.patch("/questions/{question_id}")
def update_question(question_id: str, body: QuestionUpdateIn, p: Principal = Depends(require_role(Role.analyst))):
    with session_scope() as s:
        try:
            q = tracking.update_question(s, p.id, question_id, status=body.status, note=body.note, deadline=body.deadline)
        except WorkflowError as e:
            _err(e)
        return _question_out(q)


@router.get("/questions")
def list_questions(db: Session = Depends(get_db), p: Principal = Depends(require_role(Role.analyst))):
    rows = db.scalars(select(DecisionQuestion).order_by(DecisionQuestion.created_at.desc()).limit(200)).all()
    out = []
    for q in rows:
        briefs = db.scalars(select(Brief).where(Brief.question_id == q.id)).all()
        out.append(_question_out(q) | {"briefs": [{"id": b.id, "title": b.title, "state": b.state} for b in briefs]})
    return out


# ------------------------------------------------------------------ verification requests
class VerificationIn(BaseModel):
    brief_id: str | None = None
    claim_ids: list[str] = Field(default_factory=list, max_length=200)
    observation_ids: list[str] = Field(default_factory=list, max_length=500)
    addressed_to: str = Field(min_length=2, max_length=200)
    contact: str | None = Field(default=None, max_length=200)
    question: str = Field(min_length=5, max_length=4000)
    blocking: bool = True
    due_date: date | None = None


def _vr_out(x: VerificationRequest) -> dict:
    return {"id": x.id, "brief_id": x.brief_id, "claim_ids": x.claim_ids, "observation_ids": x.observation_ids,
            "addressed_to": x.addressed_to, "contact": x.contact, "question": x.question, "blocking": x.blocking,
            "due_date": x.due_date, "status": x.status, "response": x.response, "responded_at": x.responded_at,
            "history": x.history, "created_at": x.created_at,
            "overdue": bool(x.status == "open" and x.due_date and x.due_date < date.today())}


@router.post("/verification-requests", status_code=201)
def create_verification(body: VerificationIn, p: Principal = Depends(require_role(Role.analyst))):
    if not body.brief_id and not body.observation_ids:
        raise HTTPException(422, "Give a brief with claim ids, or observation ids")
    with session_scope() as s:
        try:
            vr = tracking.create_verification(s, p.id, **body.model_dump())
        except WorkflowError as e:
            _err(e)
        return _vr_out(vr)


@router.get("/verification-requests")
def list_verifications(status: str | None = None, brief_id: str | None = None, offset: int = Query(0, ge=0),
                       limit: int = Query(200, ge=1, le=500), db: Session = Depends(get_db),
                       p: Principal = Depends(require_role(Role.analyst))):
    q = select(VerificationRequest).order_by(VerificationRequest.created_at.desc(), VerificationRequest.id) \
        .offset(offset).limit(limit)
    if status:
        q = q.where(VerificationRequest.status == status)
    if brief_id:
        q = q.where(VerificationRequest.brief_id == brief_id)
    return [_vr_out(x) for x in db.scalars(q)]


class VerificationResponseIn(BaseModel):
    status: str = Field(pattern="^(confirmed|disputed|withdrawn)$")
    response: str = Field(min_length=2, max_length=8000)


@router.post("/verification-requests/{vr_id}/response")
def verification_response(vr_id: str, body: VerificationResponseIn, p: Principal = Depends(require_role(Role.analyst))):
    with session_scope() as s:
        try:
            vr = tracking.record_verification_response(s, p.id, vr_id, status=body.status, response=body.response)
        except WorkflowError as e:
            _err(e)
        return _vr_out(vr)


# ------------------------------------------------------------------ decisions and actions
class DecisionIn(BaseModel):
    question_id: str | None = None
    publication_id: str | None = None
    decided_by_institution: str = Field(min_length=2, max_length=200)
    decision_date: date
    summary: str = Field(min_length=5, max_length=8000)


def _decision_out(s: Session, d: DecisionRecord) -> dict:
    actions = s.scalars(select(ActionItem).where(ActionItem.decision_id == d.id).order_by(ActionItem.created_at)).all()
    pub = s.get(Publication, d.publication_id) if d.publication_id else None
    return {"id": d.id, "question_id": d.question_id, "publication_id": d.publication_id,
            "brief_id": pub.brief_id if pub else None, "brief_title": s.get(Brief, pub.brief_id).title if pub else None,
            "decided_by_institution": d.decided_by_institution, "decision_date": d.decision_date, "summary": d.summary,
            "status": d.status, "history": d.history, "created_at": d.created_at,
            "actions": [tracking.action_out(a) for a in actions]}


@router.post("/decisions", status_code=201)
def create_decision(body: DecisionIn, p: Principal = Depends(require_role(Role.analyst))):
    with session_scope() as s:
        try:
            d = tracking.create_decision(s, p.id, **body.model_dump())
        except WorkflowError as e:
            _err(e)
        return _decision_out(s, d)


@router.get("/decisions")
def list_decisions(offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=200), db: Session = Depends(get_db),
                   p: Principal = Depends(require_role(Role.analyst))):
    rows = db.scalars(select(DecisionRecord).order_by(DecisionRecord.decision_date.desc(), DecisionRecord.id)
                      .offset(offset).limit(limit)).all()
    return [_decision_out(db, d) for d in rows]


class DecisionReviseIn(BaseModel):
    status: str = Field(pattern="^(revised|rescinded)$")
    summary: str | None = None
    note: str = Field(min_length=3, max_length=4000)


@router.patch("/decisions/{decision_id}")
def revise_decision(decision_id: str, body: DecisionReviseIn, p: Principal = Depends(require_role(Role.analyst))):
    with session_scope() as s:
        try:
            d = tracking.revise_decision(s, p.id, decision_id, **body.model_dump())
        except WorkflowError as e:
            _err(e)
        return _decision_out(s, d)


class EvidenceRef(BaseModel):
    kind: str = Field(pattern="^(brief|publication|observation|url|note)$")
    id: str = Field(min_length=1, max_length=2000)
    note: str | None = Field(default=None, max_length=2000)


class ActionIn(BaseModel):
    description: str = Field(min_length=3, max_length=4000)
    responsible_institution: str = Field(min_length=2, max_length=200)
    responsible_person: str | None = Field(default=None, max_length=200)
    deadline: date | None = None
    follow_up_date: date | None = None
    supporting_evidence: list[EvidenceRef] = Field(default_factory=list)


@router.post("/decisions/{decision_id}/actions", status_code=201)
def create_action(decision_id: str, body: ActionIn, p: Principal = Depends(require_role(Role.analyst))):
    with session_scope() as s:
        try:
            a = tracking.create_action(s, p.id, decision_id, **(body.model_dump() | {
                "supporting_evidence": [x.model_dump() for x in body.supporting_evidence]}))
        except WorkflowError as e:
            _err(e)
        return tracking.action_out(a)


class ActionUpdateIn(BaseModel):
    status: str | None = Field(default=None, pattern="^(planned|in_progress|done|blocked|cancelled)$")
    note: str | None = Field(default=None, max_length=4000)
    add_evidence: list[EvidenceRef] = Field(default_factory=list)
    follow_up_date: date | None = None
    deadline: date | None = None


@router.patch("/actions/{action_id}")
def update_action(action_id: str, body: ActionUpdateIn, p: Principal = Depends(require_role(Role.analyst))):
    with session_scope() as s:
        try:
            a = tracking.update_action(s, p.id, action_id, status=body.status, note=body.note,
                                       add_evidence=[x.model_dump() for x in body.add_evidence],
                                       follow_up_date=body.follow_up_date, deadline=body.deadline)
        except WorkflowError as e:
            _err(e)
        return tracking.action_out(a)


@router.get("/actions")
def list_actions(status: str | None = None, overdue: bool = False, offset: int = Query(0, ge=0),
                 limit: int = Query(200, ge=1, le=500), db: Session = Depends(get_db),
                 p: Principal = Depends(require_role(Role.analyst))):
    q = select(ActionItem).order_by(ActionItem.deadline.asc().nulls_last(), ActionItem.id).offset(offset).limit(limit)
    if status:
        q = q.where(ActionItem.status == status)
    rows = [tracking.action_out(a) for a in db.scalars(q)]
    return [r for r in rows if r["overdue"]] if overdue else rows


@router.get("/register/summary")
def register_summary(db: Session = Depends(get_db), p: Principal = Depends(require_role(Role.analyst))):
    acts = [tracking.action_out(a) for a in db.scalars(select(ActionItem))]
    return {"decisions": len(db.scalars(select(DecisionRecord.id)).all()),
            "actions": {s: sum(a["status"] == s for a in acts) for s in tracking.ACTION_STATUSES},
            "overdue": sum(a["overdue"] for a in acts), "follow_up_due": sum(a["follow_up_due"] for a in acts),
            "open_verifications": len(db.scalars(select(VerificationRequest.id).where(
                VerificationRequest.status.in_(("open", "disputed")))).all()),
            "in_review": len(db.scalars(select(Brief.id).where(Brief.state == "in_review")).all())}

