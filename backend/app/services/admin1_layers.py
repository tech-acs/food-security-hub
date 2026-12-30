"""Admin-1 maps for all 54 member States: vegetation health, rainfall, population and water use (M5).

Every layer is the newest stored period of one indicator, matched to the map by the COD-AB unit code. A period older than the
layer allows is still shown, marked stale or expired. Nothing is combined except one plain count: the people estimated to live in the
units where at least half of the area is under vegetation stress.
"""
import json
from datetime import date
from functools import lru_cache

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Observation
from app.services.status import freshness
from app.services.subnational import ADMIN1_FILE, DISCLAIMER

# id: indicator, dataset, class limits, whether low values are the worrying ones, days until stale and expired
LAYERS = {
    "vhi": ("vegetation_health_index", "noaa-star-vhi", [15, 25, 35, 50], True, 30, 365),
    "stress": ("vegetation_stress_area_pct", "noaa-star-vhi", [10, 25, 50, 75], False, 30, 365),
    "rain3m": ("rainfall_3m_anomaly_pct", "chirps-v3-admin1", [50, 75, 90, 110], True, 30, 365),
    "water": ("evapotranspiration_pct_of_average", "fao-wapor-aeti", [80, 90, 95, 105], True, 800, 1825),
    "density": ("population_gridded_admin1", "worldpop-admin1", [10, 50, 150, 500], False, 730, 1825),
}
SOURCE = {
    "noaa-star-vhi": "NOAA/NESDIS STAR vegetation health (VIIRS)", "chirps-v3-admin1": "CHIRPS v3 (UC Santa Barbara), processed by the Hub",
    "fao-wapor-aeti": "FAO WaPOR v3", "worldpop-admin1": "WorldPop Global 2015-2030 R2025A (CC BY 4.0)",
}
STRESSED_AREA_PCT = 50


@lru_cache(maxsize=4)
def _file(name: str) -> dict:
    path = ADMIN1_FILE.with_name(name)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"countries": {}}


def country_units(iso3: str) -> tuple[dict, dict | None]:
    for name in ("admin1_ch.json", "admin1_others.json"):
        meta = _file(name)
        if iso3 in meta["countries"]:
            return meta, meta["countries"][iso3]
    return {}, None


@lru_cache(maxsize=64)
def unit_areas(iso3: str) -> dict[str, float]:
    """Land area of each unit in km2, from its 1 km cells."""
    import numpy as np

    from app.adapters.zone_rasters import fine_grid
    grid, (top, _), codes = fine_grid(iso3)
    lat = np.radians(38 - (top + np.arange(grid.shape[0]) + 0.5) / 120)
    side = 111.195 / 120
    out = np.zeros(len(codes) + 1)
    for row, k in zip(grid, side * side * np.cos(lat), strict=True):
        out += np.bincount(row, minlength=len(codes) + 1) * k
    return {c: float(out[k]) for k, c in enumerate(codes, start=1)}


def admin1_layers(s: Session, iso3: str) -> dict:
    meta, country = country_units(iso3)
    if country is None:
        return {"available": False, "reason": "No admin-1 boundaries for this country"}
    known = {u["pcode"] for u in country["units"]}
    layers, held = [], {}
    for key, (ind, dataset, breaks, low_is_bad, stale, expire) in LAYERS.items():
        where = (Observation.dataset_id == dataset, Observation.iso3 == iso3, Observation.indicator_id == ind,
                 Observation.restricted.is_(False))
        newest = s.scalar(select(func.max(Observation.period_start)).where(*where, Observation.availability == "available"))
        if newest is None:
            continue
        rows = s.execute(select(Observation.value, Observation.period_end, Observation.attrs, Observation.unit)
                         .where(*where, Observation.period_start == newest)).all()
        values = {c: r.value for r in rows if (c := (r.attrs or {}).get("unit_code")) in known and r.value is not None}
        held[key] = values
        end = max(r.period_end for r in rows)
        fresh = freshness(min(end, date.today()) if key == "density" else end, stale, expire)  # an estimate for this year is current
        block = {"id": key, "indicator": ind, "dataset": dataset, "period_start": newest, "period_end": end, "freshness": fresh,
                 "breaks": breaks, "low_is_bad": low_is_bad, "unit": rows[0].unit, "source": SOURCE[dataset], "values": values}
        if key == "density":
            areas = unit_areas(iso3)
            block |= {"people": values, "values": {c: round(v / areas[c], 1) for c, v in values.items() if areas.get(c)}, "unit": "people per km2"}
        layers.append(block)
    out = {"available": bool(layers), "iso3": iso3, "layers": layers,
           "units": [{k: u[k] for k in ("pcode", "name", "d", "cx", "cy")} for u in country["units"]],
           "boundary": {"source": meta["source"], "licence": meta["licence"], "boundary_version": country["boundary_version"], "disclaimer": DISCLAIMER}}
    people, stress = held.get("density"), held.get("stress")
    if people and stress and sum(people.values()):
        hit = [c for c, v in stress.items() if v >= STRESSED_AREA_PCT and c in people]
        n = sum(people[c] for c in hit)
        out["people_under_stress"] = {"units": len(hit), "of_units": len(known), "people": round(n), "pct": round(100 * n / sum(people.values()), 1),
                                      "min_area_pct": STRESSED_AREA_PCT}
    if not layers:
        out["reason"] = "No vegetation, rainfall, population or water-use data per admin 1 for this country"
    return out
