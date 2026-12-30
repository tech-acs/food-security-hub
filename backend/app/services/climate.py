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
from app.services import outlook_skill
from app.services.products import persist_run
from app.services.status import freshness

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


# ------------------------------------------------------------------ NMME seasonal outlook (M5)
NMME_DATASET = "noaa-nmme-seasonal"
C3S_DATASET = "c3s-seas5-seasonal"
OUTLOOKS = {  # dataset: (indicators, seasons in an issue, source, how the chances were made)
    NMME_DATASET: ({"seasonal_rain_below_normal_prob": "rain", "seasonal_temp_above_normal_prob": "temp"}, 5,
                   "NOAA Climate Prediction Center, North American Multi-Model Ensemble (NMME), calibrated probabilities",
                   "Unit values: mean of NOAA's 1 degree probabilities, weighted by area."),
    C3S_DATASET: ({"seasonal_rain_below_normal_prob_c3s": "rain", "seasonal_temp_above_normal_prob_c3s": "temp"}, 3,
                  "ECMWF SEAS5 via the Copernicus Climate Change Service, computed by the Hub",
                  "Unit values: share of the forecast's members in each third of the model's 1993-2016 past forecasts, weighted by area."),
}
OUTLOOK_FAVOURED = 40.0  # %: from here NOAA's own maps colour a category
ONE_THIRD = 100 / 3


def outlook_category(p: dict | None) -> str | None:
    """below | normal | above: that third reaches 40% and, for the outer thirds, the opposite one is under a third (near
    normal: both outer ones are). Otherwise `none`: no clear signal."""
    if p is None:
        return None
    if p["below"] >= OUTLOOK_FAVOURED and p["above"] < ONE_THIRD:
        return "below"
    if p["above"] >= OUTLOOK_FAVOURED and p["below"] < ONE_THIRD:
        return "above"
    if p["normal"] >= OUTLOOK_FAVOURED and max(p["below"], p["above"]) < ONE_THIRD:
        return "normal"
    return "none"


def seasonal_outlook(s: Session, iso3: str, second: bool = False) -> dict:
    """The newest NOAA issue (`second`: ECMWF's) for a country: the category of each admin-1 unit for each season, and the share of the
    country's area in each. Areas are counted, not probabilities averaged: the chance for a whole country is not the
    mean of the chances of its units."""
    dataset = C3S_DATASET if second else NMME_DATASET
    indicators, n_seasons, source, made = OUTLOOKS[dataset]
    where = (Observation.dataset_id == dataset, Observation.iso3 == iso3, Observation.restricted.is_(False))
    last = s.scalar(select(func.max(Observation.period_start)).where(*where))
    if last is None:
        return {"available": False, "reason": "No seasonal outlook acquired for this country"}
    issue = _add_months(last, -n_seasons)
    rows = s.execute(select(Observation.id, Observation.indicator_id, Observation.geography_label, Observation.period_start,
                            Observation.period_end, Observation.publication_date, Observation.forecast, Observation.attrs,
                            Observation.quality_flags).where(*where, Observation.period_start > issue)).all()
    rows = [r for r in rows if (r.forecast or {}).get("issue") == issue.isoformat()]
    units, seasons = {}, {}
    for r in rows:
        var, n, a = indicators[r.indicator_id], r.forecast["season"], r.attrs or {}
        p = r.forecast.get("probabilities_pct")
        dry = "dry_season" in (r.quality_flags or [])
        cat = "dry" if dry and p else outlook_category(p)
        seasons[n] = (r.period_start, r.period_end)
        u = units.setdefault(a.get("unit_code") or r.geography_label,
                             {"unit": r.geography_label, "code": a.get("unit_code"), "w": a.get("n_pixels") or 0, "rain": {}, "temp": {}})
        u[var][n] = {"category": cat, "p": p, "normal_mm": a.get("normal_mm"), "observation_id": r.id}
    out = []
    for n in sorted(seasons):
        block = {"season": n, "start": seasons[n][0], "end": seasons[n][1], "skill": None if second else outlook_skill.season_skill(iso3, n, seasons[n][0])}
        for var in ("rain", "temp"):
            area: dict[str, float] = {}
            for u in units.values():
                if n in u[var]:
                    c = u[var][n]["category"] or "missing"
                    area[c] = area.get(c, 0) + u["w"]
            total = sum(area.values())
            block[var] = {"area_pct": {c: round(100 * w / total, 1) for c, w in area.items()} if total else {},
                          "units": {c: sum(1 for u in units.values() if n in u[var] and (u[var][n]["category"] or "missing") == c)
                                    for c in area}}
        out.append(block)
    return {
        "available": True, "issue": issue, "published": max((r.publication_date for r in rows if r.publication_date), default=None),
        "freshness": freshness(issue, 50, 80), "dataset": dataset, "favoured_from_pct": OUTLOOK_FAVOURED, "dry_below_mm": 30, "seasons": out,
        "skill_test": None if second else outlook_skill.about(),
        "units": [{**{k: v for k, v in u.items() if k != "w"}, "cells": u["w"]} for u in sorted(units.values(), key=lambda u: u["unit"] or "")],
        "source": source,
        "method": f"{made} A category is favoured when its probability is 40% "
                  "or more and the opposite one is under a third. Country: share of the area of the units in each category.",
    }


def outlook_agreement(first: dict, second: dict) -> list[dict]:
    """For each season both forecasts give: the share of the area, outside the dry season, where they favour the same outer third of
    rainfall, and where they favour opposite ones."""
    if not (first.get("available") and second.get("available")):
        return []
    other = {u["code"]: u["rain"] for u in second["units"]}
    number = {b["start"]: b["season"] for b in second["seasons"]}
    out = []
    for b in first["seasons"]:
        m = number.get(b["start"])
        area = dict.fromkeys(("both_below", "both_above", "opposite", "other"), 0.0)
        for u in first["units"]:
            x = (u["rain"].get(b["season"]) or {}).get("category")
            y = (other.get(u["code"], {}).get(m) or {}).get("category")
            if x in (None, "dry") or y in (None, "dry"):
                continue
            key = f"both_{x}" if x == y and x in ("below", "above") else "opposite" if {x, y} == {"below", "above"} else "other"
            area[key] += u["cells"]
        total = sum(area.values())
        if m and total:
            out.append({"start": b["start"], "end": b["end"], **{k: round(100 * v / total, 1) for k, v in area.items() if k != "other"}})
    return out


# ------------------------------------------------------------------ ERA5-Land temperature and soil moisture (M5)
ERA5_DATASET = "era5-land-admin1"
ERA5_INDICATORS = {"temperature_2m_monthly_c": "t2m", "temperature_2m_anomaly_c": "t2m_anom",
                   "soil_moisture_l1_m3m3": "sm", "soil_moisture_l1_anomaly_pct": "sm_pct"}
ERA5_SERIES_MONTHS = 24
Z_BAND = 1.0  # a unit counts as drier / wetter (or cooler / warmer) than usual at 1 standard deviation or more
SM_PCT_MIN_SHARE = 0.5  # national soil moisture % only when at least half the units with a value are counted in it


def _add_months(d: date, n: int) -> date:
    k = d.year * 12 + d.month - 1 + n
    return date(k // 12, k % 12 + 1, 1)


def _national(units: list[dict]) -> dict:
    """Cell-weighted national means of one month. Soil moisture % of average as a ratio of weighted sums (100 x
    sum w.v / sum w.normal) over the units whose normal is not near-dry (no `low_baseline` flag): a percentage of a
    desert soil's trace of water means little. When those units leave fewer than half of the units with a value
    (SM_PCT_MIN_SHARE), there is no national %: it would describe a minority of the country."""
    def wmean(key):
        pts = [(u[key], u["w"]) for u in units if u.get(key) is not None and u["w"]]
        tw = sum(w for _, w in pts)
        return round(sum(v * w for v, w in pts) / tw, 3) if tw else None
    sm_pts = [(u["sm"], u["sm_normal"], u["w"]) for u in units
              if u.get("sm") is not None and u.get("sm_normal") and u["w"] and not u["low_baseline"]]
    sm_units = sum(1 for u in units if u.get("sm") is not None and u["w"])
    den = sum(n * w for _, n, w in sm_pts)
    enough = bool(sm_pts) and len(sm_pts) >= SM_PCT_MIN_SHARE * sm_units
    return {"t2m_c": wmean("t2m"), "t2m_anom_c": wmean("t2m_anom"), "sm_m3m3": wmean("sm"),
            "sm_pct": round(100 * sum(v * w for v, _, w in sm_pts) / den, 1) if den and enough else None,
            "sm_pct_units": len(sm_pts), "sm_units": sm_units, "sm_pct_min_share": SM_PCT_MIN_SHARE}


def era5_summary(s: Session, iso3: str) -> dict:
    """Latest month of ERA5-Land per admin-1 unit, its national cell-weighted means and the national series of the
    last 24 months. Restricted rows are never read."""
    newest = s.scalar(select(func.max(Observation.period_start)).where(
        Observation.dataset_id == ERA5_DATASET, Observation.iso3 == iso3,
        Observation.indicator_id == "temperature_2m_monthly_c", Observation.availability == "available"))
    if newest is None:
        return {"available": False, "reason": "No ERA5-Land observations acquired for this country"}
    start = _add_months(newest, 1 - ERA5_SERIES_MONTHS)
    rows = s.execute(select(Observation.indicator_id, Observation.geography_label, Observation.period_start,
                            Observation.value, Observation.quality_flags, Observation.attrs).where(
        Observation.dataset_id == ERA5_DATASET, Observation.iso3 == iso3,
        Observation.indicator_id.in_(list(ERA5_INDICATORS)), Observation.period_start.between(start, newest),
        Observation.restricted.is_(False))).all()
    by: dict[date, dict[str, dict]] = {}
    for ind, label, month, value, flags, attrs in rows:
        attrs, flags = attrs or {}, flags or []
        code = attrs.get("unit_code") or label
        u = by.setdefault(month, {}).setdefault(code, {"unit": label, "code": code, "w": 0, "prelim": False,
                                                       "low_baseline": False, "shared": False})
        key = ERA5_INDICATORS[ind]
        u[key] = value
        u["prelim"] |= "prelim" in flags
        u["shared"] |= "shared_cells" in flags
        if ind in ("temperature_2m_monthly_c", "soil_moisture_l1_m3m3") and attrs.get("n_pixels"):
            u["w"] = max(u["w"], attrs["n_pixels"])
        if ind == "temperature_2m_anomaly_c":
            u["t2m_z"] = attrs.get("standardized_anomaly")
        if ind == "soil_moisture_l1_anomaly_pct":
            u["sm_z"] = attrs.get("standardized_anomaly")
            u["sm_normal"] = attrs.get("baseline_mean")
            u["low_baseline"] |= "low_baseline" in flags
    latest = sorted(by[newest].values(), key=lambda u: u["unit"] or "")
    with_sm_z = [u for u in latest if u.get("sm_z") is not None and not u["low_baseline"]]
    with_t_z = [u for u in latest if u.get("t2m_z") is not None]
    nat = _national(latest) | {
        "units": sum(1 for u in latest if u.get("t2m") is not None or u.get("sm") is not None),
        "units_expected": len(latest),
        "units_low_baseline": sum(1 for u in latest if u["low_baseline"]),
        "units_drier": sorted(u["unit"] for u in with_sm_z if u["sm_z"] <= -Z_BAND),
        "units_wetter": sorted(u["unit"] for u in with_sm_z if u["sm_z"] >= Z_BAND),
        "units_warmer": sorted(u["unit"] for u in with_t_z if u["t2m_z"] >= Z_BAND),
        "units_cooler": sorted(u["unit"] for u in with_t_z if u["t2m_z"] <= -Z_BAND),
        "units_t_assessed": len(with_t_z), "units_sm_assessed": len(with_sm_z), "z_band": Z_BAND,
    }
    series = []
    for month in sorted(by):
        units = list(by[month].values())
        n = _national(units)
        series.append({"month": month, "t2m_anom_c": n["t2m_anom_c"], "sm_pct": n["sm_pct"],
                       "prelim": any(u["prelim"] for u in units)})
    keep = ("unit", "code", "t2m", "t2m_anom", "t2m_z", "sm", "sm_pct", "sm_z", "prelim", "low_baseline", "shared")
    return {
        "available": True, "month": newest, "prelim": any(u["prelim"] for u in latest),
        "dataset": ERA5_DATASET, "baseline": "1991-2020",
        "source": "ERA5-Land monthly means (Copernicus C3S / ECMWF, CDS), processed by the Hub per OCHA COD-AB admin 1",
        "national": nat, "units": [{k: u.get(k) for k in keep} for u in latest], "series": series,
        "method": "Unit values: mean of the unit's ERA5-Land 0.1 degree cells. National: means weighted by cell "
                  "count; soil moisture % of average = 100 x weighted mean / weighted 1991-2020 mean, over the units whose normal is not near-dry, and only when they are at least half of the units with a value. Drier, wetter, "
                  "warmer, cooler: standardized anomaly of 1 or more against the unit's 30 yearly values for the "
                  "calendar month; units with a near-dry soil normal (flag low_baseline) are not counted.",
    }
