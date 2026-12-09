"""M5 climate products over persisted observations: national rainfall anomaly summary and ASIS stress context."""
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.climate import UnitValue, rainfall_anomaly_summary
from app.models import Observation, ProductRun
from app.services.products import persist_run

RAIN_INDICATORS = ("rainfall_1m_anomaly_pct", "rainfall_3m_anomaly_pct")


def latest_period(s: Session, iso3: str, indicator: str, final_only: bool = False) -> date | None:
    d = s.scalar(select(func.max(Observation.period_start)).where(
        Observation.iso3 == iso3, Observation.indicator_id == indicator, Observation.availability == "available"))
    if d is None or not final_only:
        return d
    rows = s.scalars(select(Observation).where(Observation.iso3 == iso3, Observation.indicator_id == indicator,
                                               Observation.period_start >= d - timedelta(days=40))).all()
    finals = [o.period_start for o in rows if "prelim" not in (o.quality_flags or [])]
    return max(finals) if finals else None


def expected_units(s: Session, iso3: str, indicator: str, around: date) -> dict[str, float]:
    """All admin units the provider published for the country in the last year, with their pixel weights."""
    rows = s.execute(select(Observation.geography_label, Observation.attrs).where(
        Observation.iso3 == iso3, Observation.indicator_id == indicator,
        Observation.period_start.between(around - timedelta(days=365), around))).all()
    out: dict[str, float] = {}
    for label, attrs in rows:
        w = (attrs or {}).get("n_pixels")
        if label and w:
            out[label] = max(out.get(label, 0.0), float(w))
    return out


def rainfall_summary_inputs(s: Session, iso3: str, dekad: date, indicator: str):
    obs = s.scalars(select(Observation).where(Observation.iso3 == iso3, Observation.indicator_id == indicator,
                                              Observation.period_start == dekad, Observation.restricted.is_(False))).all()
    units = [UnitValue(o.geography_label, o.value, (o.attrs or {}).get("n_pixels"), o.id,
                       "prelim" in (o.quality_flags or [])) for o in obs]
    return obs, units, expected_units(s, iso3, indicator, dekad)


def run_rainfall_summary(s: Session, *, iso3: str, dekad: date | None = None,
                         indicator: str = "rainfall_3m_anomaly_pct", min_coverage: float = 0.9,
                         actor_id: str | None = None) -> ProductRun:
    if indicator not in RAIN_INDICATORS:
        raise ValueError(f"indicator must be one of {RAIN_INDICATORS}")
    dekad = dekad or latest_period(s, iso3, indicator)
    obs, units, expected = rainfall_summary_inputs(s, iso3, dekad, indicator) if dekad else ([], [], {})
    res = rainfall_anomaly_summary(units, expected, min_coverage=min_coverage)
    if dekad is None:
        res["gaps"].append({"requirement": "any rainfall anomaly observation for the country", "status": "missing"})
    params = {"iso3": iso3, "dekad": dekad.isoformat() if dekad else None, "indicator": indicator,
              "min_coverage": min_coverage}
    if res["outputs"] is not None and dekad:
        res["outputs"]["dekad"] = dekad.isoformat()
    return persist_run(s, "rainfall_anomaly_summary", params, res, [("unit_anomaly", o) for o in obs], actor_id)
