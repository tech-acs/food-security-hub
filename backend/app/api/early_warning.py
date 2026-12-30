"""M5 climate products and M7 early warning: documented watch rules and the analyst review queue.

Watch rules and their documentation are public. Alerts are internal analyst-review prompts and require the
analyst role; they are never published or sent externally by the Hub.
"""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.climate import rainfall_anomaly_summary
from app.db import get_db, session_scope
from app.models import Observation, ProductRun, WatchAlert
from app.models.common import Role
from app.registry.countries import ISO3
from app.security import Principal, require_role
from app.services import public_cache, watch
from app.services.admin1_layers import admin1_layers
from app.services.climate import (RAIN_INDICATORS, RAIN_SERIES, era5_summary, latest_period, outlook_agreement, rain_series,
                                  rainfall_summary_inputs, run_rainfall_summary, seasonal_outlook)
from app.services.review import WorkflowError

router = APIRouter(prefix="/api/v1", tags=["early-warning"])


def _iso3(c: str) -> str:
    c = c.upper()
    if c not in ISO3:
        raise HTTPException(404, f"{c} is not an ECA member State")
    return c


@router.get("/watch/rules")
def rules():
    return watch.rules_out()


def _alert_out(a: WatchAlert) -> dict:
    return {"id": a.id, "rule_id": a.rule_id, "rule_version": a.rule_version, "rule_status": a.rule_status,
            "module_id": a.module_id, "iso3": a.iso3, "geography_label": a.geography_label,
            "commodity_id": a.commodity_id, "period_start": a.period_start, "period_end": a.period_end,
            "severity": a.severity, "summary": a.summary, "values": a.values, "evidence": a.evidence,
            "trigger_mode": a.trigger_mode, "automated_trigger_allowed": a.automated_trigger_allowed,
            "status": a.status, "review_note": a.review_note, "linked_question_id": a.linked_question_id,
            "history": a.history, "first_seen_at": a.first_seen_at, "last_evaluated_at": a.last_evaluated_at}


@router.get("/watch/alerts")
def alerts(status: str | None = "open", iso3: str | None = None, rule_id: str | None = None, limit: int = 200,
           db: Session = Depends(get_db), p: Principal = Depends(require_role(Role.analyst))):
    q = select(WatchAlert).order_by(WatchAlert.period_start.desc(), WatchAlert.severity.desc()).limit(min(limit, 500))
    if status and status != "all":
        q = q.where(WatchAlert.status == status)
    if iso3:
        q = q.where(WatchAlert.iso3 == _iso3(iso3))
    if rule_id:
        q = q.where(WatchAlert.rule_id == rule_id)
    rows = [a for a in db.scalars(q) if p.can_see_country(a.iso3)]
    counts = dict(db.execute(select(WatchAlert.status, func.count()).group_by(WatchAlert.status)).all())
    return {"counts": counts, "alerts": [_alert_out(a) for a in rows],
            "note": "Rules prompt analyst review only; no alert is published or triggers a decision."}


class EvaluateIn(BaseModel):
    rule_ids: list[str] | None = None
    countries: list[str] | None = Field(default=None, max_length=54)


@router.post("/watch/evaluate")
def evaluate(body: EvaluateIn, p: Principal = Depends(require_role(Role.analyst))):
    rule_ids = body.rule_ids or [r for r, d in watch.RULES.items() if not d.get("inactive_reason")]
    unknown = [r for r in rule_ids if r not in watch.RULES]
    if unknown:
        raise HTTPException(422, f"Unknown rule(s): {unknown}")
    countries = [_iso3(c) for c in body.countries] if body.countries else sorted(ISO3)
    countries = [c for c in countries if p.can_see_country(c)]
    with session_scope() as s:
        return watch.evaluate(s, rule_ids, countries, actor=p.id)


class AlertReviewIn(BaseModel):
    status: str = Field(pattern="^(open|dismissed|escalated|resolved)$")
    note: str = Field(min_length=3, max_length=4000)
    question_id: str | None = None


@router.post("/watch/alerts/{alert_id}/review")
def review_alert(alert_id: str, body: AlertReviewIn, p: Principal = Depends(require_role(Role.analyst))):
    with session_scope() as s:
        try:
            a = watch.review_alert(s, alert_id, p.id, body.status, body.note, body.question_id)
        except WorkflowError as e:
            raise HTTPException(e.status, str(e))
        return _alert_out(a)


# ------------------------------------------------------------------ climate products
class RainfallIn(BaseModel):
    iso3: str
    dekad: date | None = None
    indicator: str = "rainfall_3m_anomaly_pct"
    min_coverage: float = Field(default=0.9, ge=0.5, le=1.0)


@router.post("/products/rainfall_anomaly_summary/run")
def rainfall_run(body: RainfallIn, p: Principal = Depends(require_role(Role.analyst))):
    if body.indicator not in RAIN_INDICATORS:
        raise HTTPException(422, f"indicator must be one of {RAIN_INDICATORS}")
    with session_scope() as s:
        run = run_rainfall_summary(s, iso3=_iso3(body.iso3), dekad=body.dekad, indicator=body.indicator,
                                   min_coverage=body.min_coverage, actor_id=p.id)
        return {"id": run.id, "product_id": run.product_id, "status": run.status, "params": run.params,
                "eligibility": run.eligibility, "outputs": run.outputs}


@router.get("/climate/{iso3}/summary")
def climate_summary(request: Request, iso3: str, db: Session = Depends(get_db)):
    """Latest national rainfall anomaly (not persisted), ERA5-Land temperature and soil moisture, NMME seasonal outlook, and latest ASIS
    readings, for profiles and module views."""
    iso3 = _iso3(iso3)
    return public_cache.answer(request, db, lambda: _climate_summary(db, iso3))


def _climate_summary(db: Session, iso3: str) -> dict:
    out = {"iso3": iso3, "rainfall": {}, "agricultural_stress": None, "temperature_soil": era5_summary(db, iso3),
           "seasonal_outlook": seasonal_outlook(db, iso3), "second_outlook": seasonal_outlook(db, iso3, second=True)}
    out["outlook_agreement"] = outlook_agreement(out["seasonal_outlook"], out["second_outlook"])
    for ind in RAIN_INDICATORS:
        series = rain_series(db, iso3, ind)
        dekad = latest_period(db, iso3, ind, dataset=series) if series else None
        if dekad is None:
            out["rainfall"][ind] = {"available": False, "reason": "No rainfall observations acquired for this country"}
            continue
        obs, units, expected = rainfall_summary_inputs(db, iso3, dekad, ind, series)
        res = rainfall_anomaly_summary(units, expected, baseline=RAIN_SERIES[series]["baseline"])
        out["rainfall"][ind] = {"available": res["eligible"], "dekad": dekad, "checks": res["checks"],
                                "gaps": res["gaps"], "outputs": res["outputs"],
                                "units": sorted([{"unit": u.unit_id, "value": u.value, "prelim": u.prelim}
                                                 for u in units], key=lambda x: x["unit"]),
                                "source": RAIN_SERIES[series]["label"], "series": series,
                                "baseline": RAIN_SERIES[series]["baseline"],
                                "method": "pixel-weighted mean over admin 1"}
    latest = db.scalar(select(func.max(Observation.period_start)).where(
        Observation.iso3 == iso3, Observation.indicator_id == "agricultural_stress_index"))
    if latest:
        rows = db.scalars(select(Observation).where(Observation.iso3 == iso3, Observation.period_start == latest,
                                                    Observation.indicator_id == "agricultural_stress_index")).all()
        out["agricultural_stress"] = {"dekad": latest, "source": "FAO ASIS (season 1)",
                                      "regions": sorted([{"region": o.geography_label, "asi_pct": o.value,
                                                          "observation_id": o.id} for o in rows],
                                                        key=lambda r: -(r["asi_pct"] or 0)),
                                      "note": "% of cropland with mean VHI below 35; environmental stress only."}
    return out


@router.get("/climate/{iso3}/admin1-map")
def climate_admin1_map(request: Request, iso3: str, db: Session = Depends(get_db)):
    """Newest vegetation health, rainfall, water use and population of each admin-1 unit, with the boundaries to draw them."""
    iso3 = _iso3(iso3)
    return public_cache.answer(request, db, lambda: admin1_layers(db, iso3))


@router.get("/products/rainfall_anomaly_summary/runs")
def rainfall_runs(iso3: str | None = None, db: Session = Depends(get_db),
                  p: Principal = Depends(require_role(Role.analyst))):
    q = select(ProductRun).where(ProductRun.product_id == "rainfall_anomaly_summary").order_by(
        ProductRun.created_at.desc()).limit(100)
    rows = db.scalars(q).all()
    return [{"id": r.id, "status": r.status, "params": r.params, "outputs": r.outputs, "created_at": r.created_at}
            for r in rows if not iso3 or r.params.get("iso3") == iso3.upper()]
