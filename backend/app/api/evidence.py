"""Evidence explorer: observations, series, markets, commodities, lineage."""
import base64
import binascii
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.orm import Session

from app.api.serializers import evidence_panel
from app.db import get_db
from app.models import (
    Commodity, Dataset, Indicator, Market, Observation, ObservationRevision, SourceRelease,
)
from app.security import Principal, current_principal
from app.services import public_cache
from app.services.status import freshness

router = APIRouter(prefix="/api/v1", tags=["evidence"])
MAX_PAGE = 500
# Counting every match of a broad filter reads millions of rows; past this cap the total is reported as a floor.
COUNT_CAP = 10_000


def _visible(q, p: Principal):
    return q if p.can_access_restricted else q.where(Observation.restricted.is_(False))


# Keyset cursors for the newest-first listing: (period_start, id) of a boundary row, matching the
# ix_obs_period_start_id index (period_start DESC, id). Deep pages then cost the same as the first one.
def encode_cursor(o: Observation) -> str:
    return base64.urlsafe_b64encode(f"{o.period_start.isoformat()}|{o.id}".encode()).decode().rstrip("=")


def decode_cursor(raw: str) -> tuple[date, str]:
    try:
        ps, oid = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)).decode().split("|", 1)
        if not oid:
            raise ValueError
        return date.fromisoformat(ps), oid
    except (ValueError, UnicodeDecodeError, binascii.Error):
        raise HTTPException(422, "Invalid page cursor") from None


@router.get("/observations")
def list_observations(
    iso3: str | None = None, indicator: str | None = None, commodity_id: str | None = None,
    market_id: str | None = None, price_type: str | None = None, evidence_type: str | None = None,
    dataset_id: str | None = None,
    availability: Literal["available", "missing"] | None = Query(
        None, description="available: records holding a value (reported zeros included); missing: placeholders"),
    period_from: date | None = Query(None, alias="from"),
    period_to: date | None = Query(None, alias="to"), page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=MAX_PAGE),
    after: str | None = Query(None, description="next_cursor of the previous response: the rows after it"),
    before: str | None = Query(None, description="prev_cursor of the previous response: the rows before it"),
    db: Session = Depends(get_db), p: Principal = Depends(current_principal),
):
    """Newest first. Page with `after`/`before` cursors (constant cost at any depth); `page` is an
    offset kept for shallow pages and existing callers, and is ignored when a cursor is given."""
    if after and before:
        raise HTTPException(422, "Give either after or before, not both")
    q = _visible(select(Observation), p)
    for col, val in ((Observation.iso3, iso3 and iso3.upper()), (Observation.indicator_id, indicator),
                     (Observation.commodity_id, commodity_id), (Observation.market_id, market_id),
                     (Observation.price_type, price_type), (Observation.evidence_type, evidence_type),
                     (Observation.dataset_id, dataset_id), (Observation.availability, availability)):
        if val:
            q = q.where(col == val)
    if period_from:
        q = q.where(Observation.period_end >= period_from)
    if period_to:
        q = q.where(Observation.period_start <= period_to)
    total = db.scalar(select(func.count()).select_from(q.limit(COUNT_CAP + 1).subquery()))
    total_capped = total > COUNT_CAP
    total = min(total, COUNT_CAP)
    if after:
        ps, oid = decode_cursor(after)
        # period_start <= ps bounds the index range scan; the OR then skips the boundary row and its ties.
        page_q = q.where(Observation.period_start <= ps,
                         or_(Observation.period_start < ps, and_(Observation.period_start == ps, Observation.id > oid)))
        rows = db.scalars(page_q.order_by(Observation.period_start.desc(), Observation.id).limit(page_size + 1)).all()
        has_prev, has_next = True, len(rows) > page_size
        rows = rows[:page_size]
    elif before:
        ps, oid = decode_cursor(before)
        page_q = q.where(Observation.period_start >= ps,
                         or_(Observation.period_start > ps, and_(Observation.period_start == ps, Observation.id < oid)))
        rows = db.scalars(page_q.order_by(Observation.period_start.asc(), Observation.id.desc()).limit(page_size + 1)).all()
        has_prev, has_next = len(rows) > page_size, True
        rows = list(reversed(rows[:page_size]))
    else:
        rows = db.scalars(q.order_by(Observation.period_start.desc(), Observation.id)
                          .offset((page - 1) * page_size).limit(page_size + 1)).all()
        has_prev, has_next = page > 1, len(rows) > page_size
        rows = rows[:page_size]
    mnames = {m.id: m.name for m in db.scalars(select(Market).where(Market.id.in_({o.market_id for o in rows if o.market_id})))}
    cnames = {c.id: c.name for c in db.scalars(select(Commodity).where(Commodity.id.in_({o.commodity_id for o in rows if o.commodity_id})))}
    return {"total": total, "total_capped": total_capped, "page": page, "page_size": page_size,
            "next_cursor": encode_cursor(rows[-1]) if rows and has_next else None,
            "prev_cursor": encode_cursor(rows[0]) if rows and has_prev else None, "items": [
        {"id": o.id, "iso3": o.iso3, "indicator_id": o.indicator_id, "market_id": o.market_id,
         "market_name": mnames.get(o.market_id), "commodity_id": o.commodity_id,
         "commodity_name": cnames.get(o.commodity_id), "flow": o.flow, "partner_iso3": o.partner_iso3, "price_type": o.price_type, "currency": o.currency, "value": o.value,
         "unit": o.unit, "original_value": o.original_value, "original_unit": o.original_unit,
         "period_start": o.period_start, "period_end": o.period_end, "evidence_type": o.evidence_type,
         "availability": o.availability, "validation_status": o.validation_status,
         "quality_flags": o.quality_flags, "uncertainty": o.uncertainty, "dataset_id": o.dataset_id} for o in rows]}


@router.get("/observations/{obs_id}")
def get_observation(obs_id: str, db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    o = db.get(Observation, obs_id)
    if o is None or (o.restricted and not p.can_access_restricted):
        raise HTTPException(404, "Observation not found")
    panel = evidence_panel(o, db.get(Indicator, o.indicator_id), db.get(Dataset, o.dataset_id),
                           db.get(SourceRelease, o.release_id))
    panel["revisions"] = [{"detected_at": r.detected_at, "previous": r.previous, "current": r.current,
                           "previous_release_id": r.previous_release_id, "new_release_id": r.new_release_id}
                          for r in db.scalars(select(ObservationRevision)
                                              .where(ObservationRevision.observation_id == o.id))]
    if o.upstream_key:
        panel["shared_upstream"] = [
            {"id": x.id, "dataset_id": x.dataset_id, "value": x.value, "unit": x.unit}
            for x in db.scalars(_visible(select(Observation).where(Observation.upstream_key == o.upstream_key,
                                                                   Observation.id != o.id), p).limit(20))]
    return panel


@router.get("/series")
def series(iso3: str, market_id: str, commodity_id: str, price_type: str | None = None,
           indicator: str = "market_price", db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    """One comparable series. If several units/currencies exist they are returned as separate series."""
    q = _visible(select(Observation).where(Observation.iso3 == iso3.upper(), Observation.market_id == market_id,
                                           Observation.commodity_id == commodity_id,
                                           Observation.indicator_id == indicator), p)
    if price_type:
        q = q.where(Observation.price_type == price_type)
    obs = db.scalars(q.order_by(Observation.period_start)).all()
    groups: dict[tuple, list[Observation]] = {}
    for o in obs:
        groups.setdefault((o.price_type, o.currency, o.unit), []).append(o)
    ind = db.get(Indicator, indicator)
    market, comm = db.get(Market, market_id), db.get(Commodity, commodity_id)
    datasets = {o.dataset_id for o in obs}
    releases = {o.release_id for o in obs}
    return {
        "indicator": {"id": ind.id, "name": ind.name} if ind else None,
        "market": {"id": market.id, "name": market.name, "admin1": market.admin1} if market else None,
        "commodity": {"id": comm.id, "name": comm.name, "category": comm.category} if comm else None,
        "freshness": freshness(obs[-1].period_end, ind.stale_after_days, ind.expire_after_days) if obs and ind else "unknown",
        "method_versions": sorted({o.method_version for o in obs}),
        "validation_status": sorted({o.validation_status for o in obs}),
        "series": [{"price_type": k[0], "currency": k[1], "unit": k[2],
                    "points": [{"observation_id": o.id, "period_start": o.period_start, "value": o.value,
                                "original_value": o.original_value, "original_unit": o.original_unit,
                                "flags": o.quality_flags, "evidence_type": o.evidence_type} for o in v]}
                   for k, v in groups.items()],
        "sources": [{"dataset_id": d.id, "name": d.name, "license": d.license, "provider": d.original_provider,
                     "platform": d.distributing_platform} for d in (db.get(Dataset, x) for x in datasets)],
        "releases": [{"id": r.id, "label": r.release_label, "retrieved_at": r.retrieved_at,
                      "checksum_sha256": r.checksum_sha256}
                     for r in (db.get(SourceRelease, x) for x in releases)],
    }


@router.get("/markets")
def markets(request: Request, iso3: str, db: Session = Depends(get_db)):
    return public_cache.answer(request, db, lambda: _markets(db, iso3))


def _markets(db: Session, iso3: str) -> list[dict]:
    counts = dict(db.execute(select(Observation.market_id, func.count()).where(Observation.iso3 == iso3.upper())
                             .group_by(Observation.market_id)).all())
    return [{"id": m.id, "name": m.name, "admin1": m.admin1, "admin2": m.admin2, "latitude": m.latitude,
             "longitude": m.longitude, "observations": counts.get(m.id, 0)}
            for m in db.scalars(select(Market).where(Market.iso3 == iso3.upper()).order_by(Market.name))]


@router.get("/commodities")
def commodities(iso3: str | None = None, market_id: str | None = None, db: Session = Depends(get_db),
                p: Principal = Depends(current_principal)):
    """Commodities with records, per indicator. Counts every record the caller may see, reported or missing, from
    the summary refreshed after each load; counting observations here took about 27 s in production."""
    rows = db.execute(text("""
        SELECT commodity_id, indicator_id, sum(n_records) AS n, max(last_period) AS latest
        FROM commodity_records
        WHERE (:r OR NOT restricted) AND (CAST(:iso3 AS varchar) IS NULL OR iso3 = :iso3)
          AND (CAST(:market AS varchar) IS NULL OR market_id = :market)
        GROUP BY commodity_id, indicator_id"""),
        {"r": p.can_access_restricted, "iso3": iso3.upper() if iso3 else None, "market": market_id or None}).all()
    comms = {c.id: c for c in db.scalars(select(Commodity).where(Commodity.id.in_([r[0] for r in rows])))}
    return sorted([{"id": cid, "name": comms[cid].name if cid in comms else cid,
                    "category": comms[cid].category if cid in comms else None, "indicator_id": ind,
                    "observations": int(n), "latest": last} for cid, ind, n, last in rows],
                  key=lambda x: (x["category"] or "", x["name"], x["id"], x["indicator_id"]))


@router.get("/lineage/shared-upstream")
def shared_upstream(limit: int = Query(50, le=500), db: Session = Depends(get_db)):
    """Upstream keys reported by more than one dataset (the same underlying record via several portals)."""
    rows = db.execute(select(Observation.upstream_key, func.count(func.distinct(Observation.dataset_id)))
                      .where(Observation.upstream_key.is_not(None)).group_by(Observation.upstream_key)
                      .having(func.count(func.distinct(Observation.dataset_id)) > 1).limit(limit)).all()
    return [{"upstream_key": k, "datasets": n} for k, n in rows]


@router.get("/vocabularies")
def vocabularies():
    """Controlled vocabularies used for filters and status display."""
    from app.models.common import AccessMode, AdapterStatus, Availability, EvidenceType, Freshness, Validation
    return {"evidence_type": [e.value for e in EvidenceType], "availability": [e.value for e in Availability],
            "freshness": [e.value for e in Freshness], "validation": [e.value for e in Validation],
            "adapter_status": [e.value for e in AdapterStatus], "access_mode": [e.value for e in AccessMode],
            "price_type": ["retail", "wholesale", "farmgate", "producer"], "flow": ["import", "export"]}
