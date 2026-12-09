"""Modules, countries, RECs, profiles and the availability matrix."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.registry import PRODUCTS
from app.db import get_db
from app.models import Country, Dataset, Indicator, IngestionRun, Module, Observation, Rec, RecMembership
from app.registry.indicators import INDICATOR_SOURCES
from app.security import PUBLIC as PUBLIC_VIEW, Principal, current_principal
from app.services.status import freshness

router = APIRouter(prefix="/api/v1", tags=["reference"])


@router.get("/modules")
def list_modules(db: Session = Depends(get_db)):
    mods = db.scalars(select(Module).order_by(Module.sort_order)).all()
    inds = db.scalars(select(Indicator)).all()
    return [{"id": m.id, "name": m.name, "kind": m.kind, "question": m.question, "pilot": m.pilot,
             "indicators": [i.id for i in inds if i.module_id == m.id],
             "products": [k for k, p in PRODUCTS.items() if p["module_id"] == m.id]} for m in mods]


@router.get("/modules/{module_id}")
def get_module(module_id: str, db: Session = Depends(get_db)):
    m = db.get(Module, module_id.upper())
    if m is None:
        raise HTTPException(404, "Unknown module")
    inds = db.scalars(select(Indicator).where(Indicator.module_id == m.id)).all()
    datasets = [d for d in db.scalars(select(Dataset)) if m.id in (d.modules or [])]
    counts = dict(db.execute(select(Observation.indicator_id, func.count(func.distinct(Observation.iso3)))
                             .where(Observation.indicator_id.in_([i.id for i in inds]))
                             .group_by(Observation.indicator_id)).all())
    return {
        "id": m.id, "name": m.name, "kind": m.kind, "question": m.question, "analysis": m.analysis,
        "products_text": m.products, "minimum": m.minimum, "cadence": m.cadence, "pilot": m.pilot,
        "indicators": [{"id": i.id, "name": i.name, "definition": i.definition, "unit": i.standard_unit,
                        "countries_with_data": counts.get(i.id, 0)} for i in inds],
        "products": [{"id": k, **{f: p[f] for f in ("question", "method", "units", "version", "implemented",
                                                     "failure_behaviour")}}
                     for k, p in PRODUCTS.items() if p["module_id"] == m.id],
        "datasets": [{"id": d.id, "name": d.name, "family_id": d.family_id, "adapter_status": d.adapter_status}
                     for d in datasets],
    }


def _rec_map(db: Session, on: date) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for m in db.scalars(select(RecMembership)):
        if (m.valid_from is None or m.valid_from <= on) and (m.valid_to is None or on < m.valid_to):
            out.setdefault(m.iso3, []).append(m.rec_code)
    return out


@router.get("/countries")
def list_countries(db: Session = Depends(get_db)):
    recs = _rec_map(db, date.today())
    full = _coverage(db, [c.iso3 for c in db.scalars(select(Country))], PUBLIC_VIEW)
    cov = {iso3: (len(inds), max(v["last"] for v in inds.values())) for iso3, inds in full.items() if inds}
    n_total = db.scalar(select(func.count()).select_from(Indicator))
    return [{"iso3": c.iso3, "iso2": c.iso2, "name_en": c.name_en, "name_fr": c.name_fr,
             "eca_subregion": c.eca_subregion, "is_island": c.is_island, "recs": sorted(recs.get(c.iso3, [])),
             "indicators_available": cov.get(c.iso3, (0, None))[0], "indicators_total": n_total,
             "latest_period_end": cov.get(c.iso3, (0, None))[1]}
            for c in db.scalars(select(Country).order_by(Country.name_en))]


_COVERAGE_CACHE: dict[tuple, tuple[str, dict]] = {}


def _data_version(db: Session) -> str:
    """Changes whenever an ingestion run finishes, so cached coverage can never outlive the data."""
    from app.models import IngestionRun
    v = db.execute(select(func.max(IngestionRun.finished_at), func.count()).select_from(IngestionRun)).one()
    return f"{v[0]}|{v[1]}"


def _coverage(db: Session, iso3_list: list[str], p: Principal) -> dict[str, dict]:
    key = (tuple(sorted(iso3_list)), p.can_access_restricted)
    version = _data_version(db)
    hit = _COVERAGE_CACHE.get(key)
    if hit and hit[0] == version:
        return hit[1]
    out = _coverage_query(db, iso3_list, p)
    if len(_COVERAGE_CACHE) > 500:
        _COVERAGE_CACHE.clear()
    _COVERAGE_CACHE[key] = (version, out)
    return out


def _coverage_query(db: Session, iso3_list: list[str], p: Principal) -> dict[str, dict]:
    """Reads the precomputed `observation_coverage` view; only records with available values count."""
    from sqlalchemy import bindparam, text
    sql = text("""
        SELECT iso3, indicator_id, sum(n_available) AS n, min(first_period) AS first, max(last_period) AS last,
               sum(markets) AS markets, sum(commodities) AS commodities,
               array_agg(DISTINCT dataset_id) AS datasets
        FROM observation_coverage
        WHERE iso3 IN :isos AND n_available > 0 AND (:restricted OR NOT restricted)
        GROUP BY iso3, indicator_id""").bindparams(bindparam("isos", expanding=True))
    out: dict[str, dict] = {}
    for iso3, ind, n, first, last, nm, nc, ds in db.execute(sql, {"isos": iso3_list,
                                                                    "restricted": p.can_access_restricted}):
        out.setdefault(iso3, {})[ind] = dict(n=int(n), first=first, last=last, markets=int(nm), commodities=int(nc),
                                             datasets=sorted(ds))
    return out


def _latest_runs(db: Session, iso3: str) -> dict[str, IngestionRun]:
    """Most recent ingestion run per dataset for this country or for an all-Africa scope."""
    rows = db.scalars(select(IngestionRun).where(IngestionRun.scope.in_((iso3, "AFRICA")))
                      .order_by(IngestionRun.started_at)).all()
    return {r.dataset_id: r for r in rows}


def _indicator_rows(db: Session, cov: dict[str, dict], iso3: str | None = None) -> list[dict]:
    inds = db.scalars(select(Indicator)).all()
    datasets = {d.id: d for d in db.scalars(select(Dataset))}
    runs = _latest_runs(db, iso3) if iso3 else {}
    rows = []
    for i in inds:
        c = cov.get(i.id)
        expected = [datasets[d] for d in INDICATOR_SOURCES.get(i.id, []) if d in datasets]
        if c:
            rows.append({"indicator_id": i.id, "indicator_name": i.name, "module_id": i.module_id,
                         "availability": "available", "observations": c["n"],
                         "reference_period": {"start": c["first"].isoformat(), "end": c["last"].isoformat()},
                         "freshness": freshness(c["last"], i.stale_after_days, i.expire_after_days),
                         "markets": c["markets"], "commodities": c["commodities"], "datasets": c["datasets"]})
        else:
            reasons = []
            for d in expected:
                r = runs.get(d.id)
                if r is not None and r.status in ("unavailable", "failed", "quarantined"):
                    reasons.append(f"{d.id}: last acquisition {r.status} ({(r.error or '')[:160]})")
                elif r is not None and r.status in ("succeeded", "no_change"):
                    reasons.append(f"{d.id}: acquired, but the provider published no value for this country")
                else:
                    reasons.append(f"{d.id}: {d.adapter_status}" + (f" ({d.blocked_reason})" if d.blocked_reason else
                                                                    "; not yet acquired for this country"))
            rows.append({"indicator_id": i.id, "indicator_name": i.name, "module_id": i.module_id,
                         "availability": "missing", "observations": 0, "reference_period": None,
                         "freshness": "unknown",
                         "missing_reason": "No accepted observations for this country. Expected sources: "
                                           + ("; ".join(reasons) if reasons else "none registered yet"),
                         "datasets": []})
    return rows


@router.get("/countries/{iso3}/profile")
def country_profile(iso3: str, db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    c = db.get(Country, iso3.upper())
    if c is None:
        raise HTTPException(404, "Not an ECA member State code")
    cov = _coverage(db, [c.iso3], p).get(c.iso3, {})
    return {"country": {"iso3": c.iso3, "name_en": c.name_en, "name_fr": c.name_fr, "eca_subregion": c.eca_subregion,
                        "is_island": c.is_island, "recs": sorted(_rec_map(db, date.today()).get(c.iso3, []))},
            "indicators": _indicator_rows(db, cov, c.iso3)}


@router.get("/recs")
def list_recs(on: date | None = None, db: Session = Depends(get_db)):
    on = on or date.today()
    mem = _rec_map(db, on)
    return [{"code": r.code, "name_en": r.name_en, "name_fr": r.name_fr, "verification_note": r.verification_note,
             "members": sorted(i for i, rs in mem.items() if r.code in rs)} for r in db.scalars(select(Rec))]


@router.get("/recs/{code}/profile")
def rec_profile(code: str, on: date | None = None, db: Session = Depends(get_db),
                p: Principal = Depends(current_principal)):
    r = db.get(Rec, code.upper())
    if r is None:
        raise HTTPException(404, "Unknown REC")
    on = on or date.today()
    members = sorted(i for i, rs in _rec_map(db, on).items() if r.code in rs)
    cov = _coverage(db, members, p)
    inds = db.scalars(select(Indicator)).all()
    return {"rec": {"code": r.code, "name_en": r.name_en, "name_fr": r.name_fr, "as_of": on.isoformat(),
                    "verification_note": r.verification_note, "members": members},
            "coverage": [{"indicator_id": i.id, "indicator_name": i.name,
                          "countries_with_data": sorted(m for m in members if i.id in cov.get(m, {})),
                          "countries_missing": sorted(m for m in members if i.id not in cov.get(m, {}))}
                         for i in inds],
            "note": "Regional aggregates are only computed from compatible indicators; continental totals count "
                    "each country once regardless of overlapping REC memberships."}


@router.get("/availability-matrix")
def availability_matrix(db: Session = Depends(get_db), p: Principal = Depends(current_principal),
                        module: str | None = Query(None)):
    countries = db.scalars(select(Country).order_by(Country.name_en)).all()
    inds = [i for i in db.scalars(select(Indicator)) if module is None or i.module_id == module.upper()]
    cov = _coverage(db, [c.iso3 for c in countries], p)
    cells = []
    for c in countries:
        for i in inds:
            v = cov.get(c.iso3, {}).get(i.id)
            cells.append({"iso3": c.iso3, "indicator_id": i.id,
                          "availability": "available" if v else "missing",
                          "freshness": freshness(v["last"], i.stale_after_days, i.expire_after_days) if v else "unknown",
                          "last": v["last"].isoformat() if v else None, "n": v["n"] if v else 0})
    return {"countries": [{"iso3": c.iso3, "name_en": c.name_en} for c in countries],
            "indicators": [{"id": i.id, "name": i.name, "module_id": i.module_id} for i in inds], "cells": cells}
