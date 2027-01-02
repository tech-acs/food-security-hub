"""Modules, countries, RECs, profiles and the availability matrix."""
from collections import Counter
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.registry import PRODUCTS
from app.db import get_db
from app.models import Country, Dataset, Indicator, IngestionRun, Module, Rec
from app.registry import country_groups
from app.registry.indicators import INDICATOR_SOURCES
from app.security import PUBLIC as PUBLIC_VIEW, Principal, current_principal
from app.services import public_cache
from app.services import readiness as R
from app.services.status import indicator_freshness

router = APIRouter(prefix="/api/v1", tags=["reference"])
country_groups.load()  # refuse to start on a broken groupings registry


@router.get("/indicators")
def indicators(db: Session = Depends(get_db)):
    """Every indicator with its module and unit (a light list for pickers such as the data-request form)."""
    return [{"id": i.id, "name": i.name, "module_id": i.module_id, "standard_unit": i.standard_unit}
            for i in db.scalars(select(Indicator).order_by(Indicator.module_id, Indicator.name))]


@router.get("/modules")
def list_modules(db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    """Modules with a compact readiness summary: how many of their indicators have any available value, in how
    many countries, the latest reference date, and the furthest stage each registered product has reached."""
    mods = db.scalars(select(Module).order_by(Module.sort_order)).all()
    inds = db.scalars(select(Indicator)).all()
    cov = R.coverage(db, [c.iso3 for c in db.scalars(select(Country))], p)
    prods = R.product_readiness(db, cov)
    out = []
    for m in mods:
        ids = [i.id for i in inds if i.module_id == m.id]
        with_data = [i for i in ids if any(i in c for c in cov.values())]
        countries = sorted(iso for iso, c in cov.items() if any(i in c for i in ids))
        cells = [c[i] for c in cov.values() for i in ids if i in c]
        lasts = [c["last"] for c in cells]
        kinds = {(c.get("ahead") or {}).get("type") for c in cells if c["last"] == max(lasts)}
        out.append({"id": m.id, "name": m.name, "kind": m.kind, "question": m.question, "pilot": m.pilot,
                    "indicators": ids, "products": [k for k, pr in PRODUCTS.items() if pr["module_id"] == m.id],
                    "coverage": {"indicators_with_data": len(with_data), "indicators_total": len(ids),
                                 "countries_with_any": len(countries),
                                 "latest_period_end": max(lasts).isoformat() if lasts else None,
                                 # projection | forecast | consensus_classification ... for a period running past today
                                 "latest_period_type": min(kinds - {None}, default=None)},
                    "product_stages": {pr["id"]: pr["stage"] for pr in prods if pr["module_id"] == m.id},
                    # products whose input has alternatives: countries per alternative used (e.g. wage-only)
                    "product_input_basis": {pr["id"]: dict(Counter(pr["input_basis_by_country"].values()))
                                            for pr in prods if pr["module_id"] == m.id
                                            and pr.get("input_basis_by_country")}})
    return out


@router.get("/modules/{module_id}")
def get_module(module_id: str, db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    m = db.get(Module, module_id.upper())
    if m is None:
        raise HTTPException(404, "Unknown module")
    inds = db.scalars(select(Indicator).where(Indicator.module_id == m.id)).all()
    datasets = [d for d in db.scalars(select(Dataset)) if m.id in (d.modules or [])]
    n_countries = db.scalar(select(func.count()).select_from(Country))
    # Same definition as profiles and the availability matrix: a country counts when it has at least one record
    # with an available value (reported zeros included, reporting-gap placeholders excluded).
    cov = R.coverage(db, [c.iso3 for c in db.scalars(select(Country))], p)
    readiness = R.product_readiness(db, cov, m.id)

    def ind_cov(i_id: str) -> dict:
        cells = [c[i_id] for c in cov.values() if i_id in c]
        return {"countries_with_data": len(cells), "countries_total": n_countries,
                "first_period": min(c["first"] for c in cells).isoformat() if cells else None,
                "last_period": max(c["last"] for c in cells).isoformat() if cells else None}
    return {
        "id": m.id, "name": m.name, "kind": m.kind, "question": m.question, "analysis": m.analysis,
        "products_text": m.products, "minimum": m.minimum, "cadence": m.cadence, "pilot": m.pilot,
        "indicators": [{"id": i.id, "name": i.name, "definition": i.definition, "unit": i.standard_unit,
                        **ind_cov(i.id)} for i in inds],
        "coverage_definition": "Countries with at least one record holding an available value, any commodity and "
                               "period. Reported zeros count; reporting-gap placeholders and restricted records "
                               "you cannot see do not.",
        "products": [{"id": k, **{f: pr[f] for f in ("question", "method", "units", "version", "implemented",
                                                      "failure_behaviour")},
                      "readiness": next((r for r in readiness if r["id"] == k), None)}
                     for k, pr in PRODUCTS.items() if pr["module_id"] == m.id],
        "datasets": [{"id": d.id, "name": d.name, "family_id": d.family_id, "adapter_status": d.adapter_status}
                     for d in datasets],
    }


def _rec_map(db: Session | None = None, on: date | None = None) -> dict[str, list[str]]:
    """ISO3 -> REC codes, from the ECA country groupings (ECAStats classification). The arguments are kept for
    callers written for the former dated list; membership no longer depends on a date."""
    return country_groups.rec_map()


def _rec_out(r: Rec) -> dict:
    g = country_groups.group(country_groups.REC_GROUPS[r.code])
    return {"code": r.code, "name_en": r.name_en, "name_fr": r.name_fr, "group_id": g["id"], "count": g["count"],
            "verification_note": g["note"], "note_fr": g["note_fr"], "membership": country_groups.MEMBERSHIP,
            "members": sorted(m["iso3"] for m in g["members"])}


@router.get("/countries")
def list_countries(request: Request, db: Session = Depends(get_db)):
    """Country directory with a public coverage preview. Counts describe indicators with any available value
    (historical availability), and separately how many of those are current by each indicator's own threshold."""
    return public_cache.answer(request, db, lambda: _list_countries(db))


def _list_countries(db: Session) -> list[dict]:
    recs = _rec_map(db, date.today())
    full = R.coverage(db, [c.iso3 for c in db.scalars(select(Country))], PUBLIC_VIEW)
    inds = db.scalars(select(Indicator)).all()
    n_total = len(inds)
    out = []
    for c in db.scalars(select(Country).order_by(Country.name_en)):
        cov = full.get(c.iso3, {})
        fresh = {i.id: indicator_freshness(i, cov[i.id]["last"], cov[i.id].get("ahead"))
                 for i in inds if i.id in cov}
        modules_without = sorted({i.module_id for i in inds} - {i.module_id for i in inds if i.id in cov})
        out.append({"iso3": c.iso3, "iso2": c.iso2, "name_en": c.name_en, "name_fr": c.name_fr,
                    "eca_subregion": c.eca_subregion, "is_island": c.is_island, "recs": sorted(recs.get(c.iso3, [])),
                    "indicators_available": len(cov), "indicators_total": n_total,
                    "indicators_current": sum(v == "current" for v in fresh.values()),
                    "indicators_stale": sum(v in ("stale", "expired") for v in fresh.values()),
                    "indicators_unconfirmed": sum(v == "future_dated" for v in fresh.values()),
                    "modules_without_data": modules_without,
                    "latest_period_end": max((v["last"] for v in cov.values()), default=None)})
    return out


# Kept for callers that imported the coverage helpers from here.
_coverage = R.coverage


def _latest_runs(db: Session, iso3: str) -> dict[str, IngestionRun]:
    """Most recent ingestion run per dataset for this country or for an all-Africa scope."""
    rows = db.scalars(select(IngestionRun).where(IngestionRun.scope.in_((iso3, "AFRICA")))
                      .order_by(IngestionRun.started_at)).all()
    return {r.dataset_id: r for r in rows}


def _runs_by_scope(runs: dict[str, IngestionRun], iso3: str) -> dict[tuple[str, str], IngestionRun]:
    return {(ds, r.scope if r.scope in (iso3, "AFRICA") else iso3): r for ds, r in runs.items()}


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
                         "freshness": indicator_freshness(i, c["last"], c.get("ahead")),
                         "quality_flags": R.latest_flags(c),
                         "markets": c["markets"], "commodities": c["commodities"], "datasets": c["datasets"]})
        else:
            reasons = []
            for d in expected:
                r = runs.get(d.id)
                if r is not None and r.status in ("unavailable", "failed", "quarantined"):
                    reasons.append(f"{d.id}: last acquisition {r.status} ({(r.error or '')[:160]})")
                elif r is not None and r.status in ("succeeded", "no_change"):
                    reasons.append(f"{d.id}: acquired, but no value was returned for this country at retrieval")
                else:
                    reasons.append(f"{d.id}: {d.adapter_status}" + (f" ({d.blocked_reason})" if d.blocked_reason else
                                                                    "; not yet acquired for this country"))
            category = R.missing_reason(INDICATOR_SOURCES.get(i.id, []), datasets,
                                        _runs_by_scope(runs, iso3 or ""), iso3 or "")["category"]
            rows.append({"indicator_id": i.id, "indicator_name": i.name, "module_id": i.module_id,
                         "availability": "missing", "observations": 0, "reference_period": None,
                         "freshness": "unknown", "missing_category": category,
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
                        "is_island": c.is_island, "recs": sorted(_rec_map(db, date.today()).get(c.iso3, [])),
                        "groups": country_groups.groups_of(c.iso3)},
            "indicators": _indicator_rows(db, cov, c.iso3)}


@router.get("/country-groups")
def list_country_groups(response: Response):
    """ECA country groupings (ECAStats snapshot classifications): categories, groups, declared counts, caveat notes and
    members with their names. Static reference data, so it may be cached for a day."""
    response.headers["Cache-Control"] = "public, max-age=86400"
    return country_groups.load()


@router.get("/recs")
def list_recs(db: Session = Depends(get_db)):
    """The eight RECs with their ECAStats membership and caveat notes (ECA country groupings)."""
    return [_rec_out(r) for r in db.scalars(select(Rec).order_by(Rec.code))]


@router.get("/recs/{code}/profile")
def rec_profile(code: str, db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    r = db.get(Rec, code.upper())
    if r is None:
        raise HTTPException(404, "Unknown REC")
    rec = _rec_out(r)
    members = rec["members"]
    cov = _coverage(db, members, p)
    inds = db.scalars(select(Indicator)).all()
    return {"rec": rec,
            "coverage": [{"indicator_id": i.id, "indicator_name": i.name,
                          "countries_with_data": sorted(m for m in members if i.id in cov.get(m, {})),
                          "countries_missing": sorted(m for m in members if i.id not in cov.get(m, {}))}
                         for i in inds],
            "note": "Regional aggregates are only computed from compatible indicators; continental totals count "
                    "each country once regardless of overlapping REC memberships."}


@router.get("/availability-matrix")
def availability_matrix(request: Request, db: Session = Depends(get_db), p: Principal = Depends(current_principal),
                        module: str | None = Query(None)):
    if p.is_authenticated:  # an account may see restricted records: made for that account alone
        return _availability_matrix(db, p, module)
    return public_cache.answer(request, db, lambda: _availability_matrix(db, p, module))


def _availability_matrix(db: Session, p: Principal, module: str | None) -> dict:
    countries = db.scalars(select(Country).order_by(Country.name_en)).all()
    inds = [i for i in db.scalars(select(Indicator)) if module is None or i.module_id == module.upper()]
    cov = R.coverage(db, [c.iso3 for c in countries], p)
    datasets = {d.id: d for d in db.scalars(select(Dataset))}
    runs = R.latest_runs_by_scope(db)
    cells = []
    for c in countries:
        for i in inds:
            v = cov.get(c.iso3, {}).get(i.id)
            cell = {"iso3": c.iso3, "indicator_id": i.id, "availability": "available" if v else "missing",
                    "freshness": indicator_freshness(i, v["last"], v.get("ahead")) if v else "unknown",
                    "first": v["first"].isoformat() if v else None,
                    "last": v["last"].isoformat() if v else None, "n": v["n"] if v else 0}
            if v:
                cell["flags"] = R.latest_flags(v)
            else:
                cell["missing_category"] = R.missing_reason(INDICATOR_SOURCES.get(i.id, []), datasets, runs,
                                                            c.iso3)["category"]
            cells.append(cell)
    return {"countries": [{"iso3": c.iso3, "name_en": c.name_en, "name_fr": c.name_fr, "is_island": c.is_island,
                           "recs": sorted(_rec_map(db, date.today()).get(c.iso3, []))} for c in countries],
            "indicators": [{"id": i.id, "name": i.name, "module_id": i.module_id, "unit": i.standard_unit,
                            "stale_after_days": i.stale_after_days} for i in inds],
            "cells": cells,
            "definitions": {
                "available": "At least one record with an available value (reported zeros count; reporting-gap "
                             "placeholders do not).",
                "freshness": "From the latest reference period: current, stale or expired by the indicator's own "
                             "thresholds; projection when that period is a projection still running or to come; "
                             "future_dated when another period ends after today (period basis unconfirmed).",
                "missing_category": "no_value_returned: the Hub's acquisition ran and returned no value; "
                                    "failed_retrieval: the last acquisition failed; not_acquired: not yet acquired for "
                                    "this country; blocked: source access is blocked; no_source: no dataset "
                                    "registered for this indicator."}}
