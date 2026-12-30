"""AI assistance routes (analyst and above). Disabled cleanly when no provider is configured."""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db, session_scope
from app.models import AIRequest, Brief, BriefVersion, EvidencePack
from app.models.common import Role
from app.security import Principal, require_role
from app.services import ai
from app.services.review import current_version

router = APIRouter(prefix="/api/v1", tags=["ai-assistance"])
analyst = require_role(Role.analyst)


class AIRunIn(BaseModel):
    task: str = Field(pattern="^(draft|explain|translate|questions|framing|implications|recommendations|fix)$")
    locale: str | None = Field(default=None, pattern="^(en|fr)$")
    checks: list[str] = Field(default_factory=list, max_length=30)  # task `fix`: the checks to put right


class ApplyIn(BaseModel):
    note: str | None = Field(default=None, max_length=2000)


def _visible(s: Session, brief_id: str, p: Principal) -> tuple[Brief, BriefVersion, EvidencePack]:
    b = s.get(Brief, brief_id)
    if b is None:
        raise HTTPException(404, "Brief not found")
    v = current_version(s, b)
    pack = s.get(EvidencePack, v.evidence_pack_id)
    # data-access control before retrieval: a restricted pack is invisible to principals without access
    if pack is None or (pack.restricted and not p.can_access_restricted):
        raise HTTPException(404, "Brief not found")
    return b, v, pack


@router.get("/ai/status")
def ai_status(db: Session = Depends(get_db), p: Principal = Depends(analyst)):
    return ai.status(db)


@router.post("/briefs/{brief_id}/ai")
def run_ai(brief_id: str, body: AIRunIn, p: Principal = Depends(analyst)):
    err = None
    with session_scope() as s:
        b, v, pack = _visible(s, brief_id, p)
        try:
            r = ai.run(s, brief=b, version=v, pack=pack, task=body.task, actor_id=p.id, locale=body.locale, checks=body.checks)
            result = ai.out(r)
        except ai.AIError as e:
            err = e  # the blocked attempt stays recorded: leave the block so the session commits
    if err is not None:
        raise HTTPException(err.status, str(err))
    return result


@router.get("/briefs/{brief_id}/ai")
def ai_history(brief_id: str, limit: int = Query(20, ge=1, le=100), db: Session = Depends(get_db),
               p: Principal = Depends(analyst)):
    _visible(db, brief_id, p)
    rows = db.scalars(select(AIRequest).where(AIRequest.brief_id == brief_id)
                      .order_by(AIRequest.created_at.desc()).limit(limit)).all()
    return [ai.out(r) for r in rows]


@router.post("/ai-requests/{request_id}/apply")
def apply(request_id: str, body: ApplyIn, p: Principal = Depends(analyst)):
    with session_scope() as s:
        r = s.get(AIRequest, request_id)
        if r is None:
            raise HTTPException(404, "AI request not found")
        b, _, _ = _visible(s, r.brief_id, p)
        try:
            v = ai.apply_draft(s, request_id, p.id, body.note)
        except ai.AIError as e:
            raise HTTPException(e.status, str(e)) from e
        return {"brief_id": b.id, "version": v.version, "state": b.state, "claim_check": v.claim_check,
                "changed_sections": v.changed_sections}
