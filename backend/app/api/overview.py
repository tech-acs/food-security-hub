"""Overview data: insight cards, alert review summary and upcoming deadlines (detail depends on the role)."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.common import Role
from app.security import Principal, current_principal
from app.services import overview as svc

router = APIRouter(prefix="/api/v1", tags=["overview"])


@router.get("/overview")
def overview(locale: str = Query("en", pattern="^(en|fr)$"), db: Session = Depends(get_db),
             p: Principal = Depends(current_principal)):
    """Public: cards for current publications. Analysts and above: also escalated alerts, the review backlog and
    deadlines for actions, follow-ups, verification requests and decision questions in the next 30 days."""
    return svc.overview(db, signed_in=p.is_authenticated and p.at_least(Role.analyst), locale=locale)
