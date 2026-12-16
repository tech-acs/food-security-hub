"""M5 climate products over persisted observations: national rainfall anomaly summary and ASIS stress context.

Rainfall: the current series is CHIRPS v3 processed by the Hub (`chirps-v3-admin1`, 1991-2020 baseline, OCHA
COD-AB units), which covers the 54 member States. The CHIRPS v2 history from WFP (`wfp-hdx-rainfall`, 1989-2018
baseline, WFP units) is retired from summaries, the climate panel, early warning and watch rules (2026-12-16); its
records stay stored and are used only when asked for by name. Every query below is restricted to one series: a
summary over a mix would average anomalies on different baselines and count units twice.
"""
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.climate import UnitValue, rainfall_anomaly_summary
from app.models import Observation, ProductRun
from app.services.products import persist_run

RAIN_INDICATORS = ("rainfall_1m_anomaly_pct", "rainfall_3m_anomaly_pct")
# Series chosen automatically (current first). Retired series answer only when asked for by name.
CURRENT_SERIES = {
    "chirps-v3-admin1": {"label": "CHIRPS v3 (rasters processed by the Hub, OCHA COD-AB admin 1)",
                         "baseline": "1991-2020"},
}
RETIRED_SERIES = {
    "wfp-hdx-rainfall": {"label": "CHIRPS v2 via WFP (HDX), retired history", "baseline": "1989-2018"},
}
RAIN_SERIES = CURRENT_SERIES | RETIRED_SERIES  # labels and baselines of every series, for lookups


def rain_series(s: Session, iso3: str, indicator: str, dataset: str | None = None) -> str | None:
    """The rainfall series to use for a country: `dataset` if given, else the first current series with data."""
    if dataset is not None:
        if dataset not in RAIN_SERIES:
            raise ValueError(f"series must be one of {list(RAIN_SERIES)}")
        return dataset
    for ds in CURRENT_SERIES:
        if s.scalar(select(Observation.id).where(Observation.dataset_id == ds, Observation.iso3 == iso3,
                                                 Observation.indicator_id == indicator,
                                                 Observation.availability == "available").limit(1)):
            return ds
    return None


def latest_period(s: Session, iso3: str, indicator: str, final_only: bool = False,
                  dataset: str | None = None) -> date | None:
    dataset = dataset or rain_series(s, iso3, indicator)
    if dataset is None:
        return None
    d = s.scalar(select(func.max(Observation.period_start)).where(
        Observation.dataset_id == dataset, Observation.iso3 == iso3, Observation.indicator_id == indicator,
        Observation.availability == "available"))
    if d is None or not final_only:
        return d
    rows = s.scalars(select(Observation).where(Observation.dataset_id == dataset, Observation.iso3 == iso3,
                                               Observation.indicator_id == indicator,
                                               Observation.period_start >= d - timedelta(days=40))).all()
    finals = [o.period_start for o in rows if "prelim" not in (o.quality_flags or [])]
    return max(finals) if finals else None


def expected_units(s: Session, iso3: str, indicator: str, around: date, dataset: str) -> dict[str, float]:
    """All admin units the series published for the country in the last year, with their pixel weights."""
    rows = s.execute(select(Observation.geography_label, Observation.attrs).where(
        Observation.dataset_id == dataset, Observation.iso3 == iso3, Observation.indicator_id == indicator,
        Observation.period_start.between(around - timedelta(days=365), around))).all()
    out: dict[str, float] = {}
    for label, attrs in rows:
        w = (attrs or {}).get("n_pixels")
        if label and w:
            out[label] = max(out.get(label, 0.0), float(w))
    return out


def rainfall_summary_inputs(s: Session, iso3: str, dekad: date, indicator: str, dataset: str | None = None):
    dataset = dataset or rain_series(s, iso3, indicator)
    obs = s.scalars(select(Observation).where(Observation.dataset_id == dataset, Observation.iso3 == iso3,
                                              Observation.indicator_id == indicator,
                                              Observation.period_start == dekad, Observation.restricted.is_(False))).all()
    units = [UnitValue(o.geography_label, o.value, (o.attrs or {}).get("n_pixels"), o.id,
                       "prelim" in (o.quality_flags or [])) for o in obs]
    return obs, units, expected_units(s, iso3, indicator, dekad, dataset)


def run_rainfall_summary(s: Session, *, iso3: str, dekad: date | None = None,
                         indicator: str = "rainfall_3m_anomaly_pct", min_coverage: float = 0.9,
                         actor_id: str | None = None, series: str | None = None) -> ProductRun:
    if indicator not in RAIN_INDICATORS:
        raise ValueError(f"indicator must be one of {RAIN_INDICATORS}")
    series = rain_series(s, iso3, indicator, series)
    dekad = dekad or (latest_period(s, iso3, indicator, dataset=series) if series else None)
    obs, units, expected = rainfall_summary_inputs(s, iso3, dekad, indicator, series) if dekad else ([], [], {})
    baseline = RAIN_SERIES[series]["baseline"] if series else "the long-term average"
    res = rainfall_anomaly_summary(units, expected, min_coverage=min_coverage, baseline=baseline)
    if dekad is None:
        res["gaps"].append({"requirement": "any rainfall anomaly observation for the country", "status": "missing"})
    params = {"iso3": iso3, "dekad": dekad.isoformat() if dekad else None, "indicator": indicator,
              "min_coverage": min_coverage, "series": series}
    if res["outputs"] is not None and dekad:
        res["outputs"]["dekad"] = dekad.isoformat()
        res["outputs"]["series"] = series
    return persist_run(s, "rainfall_anomaly_summary", params, res, [("unit_anomaly", o) for o in obs], actor_id)
