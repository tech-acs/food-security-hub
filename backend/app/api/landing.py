"""Public landing-page endpoints: map layers, the price-change strip, the latest briefs and Atom feeds."""
from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.registry.countries import ISO3
from app.services import landing

router = APIRouter(prefix="/api/v1", tags=["landing"])


def _web_base() -> str:
    cfg = get_settings()
    if cfg.public_web_url:
        return cfg.public_web_url.rstrip("/")
    return next((o.rstrip("/") for o in cfg.cors_origins if o.startswith("https://")), "").rstrip("/") or \
        (cfg.cors_origins[0].rstrip("/") if cfg.cors_origins else "")


@router.get("/landing/map")
def map_layers(db: Session = Depends(get_db)):
    return landing.map_layers(db)


@router.get("/landing/prices")
def price_strip(db: Session = Depends(get_db)):
    return landing.price_strip(db)


@router.get("/landing/briefs")
def latest_briefs(limit: int = Query(8, ge=1, le=20), db: Session = Depends(get_db)):
    return landing.latest_briefs(db, limit=limit)


@router.get("/feeds/briefs.xml")
def briefs_feed(request: Request, iso3: str | None = Query(None, min_length=3, max_length=3),
                db: Session = Depends(get_db)):
    code = iso3.upper() if iso3 else None
    if code and code not in ISO3:
        return Response("Unknown country code", status_code=404, media_type="text/plain")
    body = landing.briefs_feed(db, _web_base(), str(request.base_url).rstrip("/"), code)
    return Response(body, media_type="application/atom+xml; charset=utf-8",
                    headers={"Cache-Control": "public, max-age=900"})
