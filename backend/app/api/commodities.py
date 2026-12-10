"""Commodity view (M8): coverage by country and an indicative year-on-year price change."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.security import Principal, current_principal
from app.services import commodities

router = APIRouter(prefix="/api/v1", tags=["commodities"])


@router.get("/commodity-overview")
def commodity_index(db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    return commodities.commodity_index(db, p.can_access_restricted)


@router.get("/commodity-overview/{commodity_id}")
def commodity_overview(commodity_id: str, db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    out = commodities.commodity_overview(db, commodity_id, p.can_access_restricted)
    if out is None:
        raise HTTPException(404, "Unknown commodity")
    return out
