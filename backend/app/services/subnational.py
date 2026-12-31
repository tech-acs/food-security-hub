"""M1 subnational (admin-1) view of a country's CH / IPC analyses: boundaries, crosswalk and admin-1 sums
(app.analytics.subnational), with the validity of each analysis by the M1 validity policy."""
import json
import time
from datetime import date
from functools import lru_cache
from pathlib import Path

from sqlalchemy.orm import Session

from app.analytics import subnational as S
from app.analytics import validity as V
from app.services import food_security as fs

ADMIN1_FILE = Path(__file__).resolve().parents[1] / "registry" / "data" / "admin1" / "admin1_ch.json"
REFORM_FILE = ADMIN1_FILE.with_name("reform_crosswalk.json")
DISCLAIMER = ("The boundaries and names shown and the designations used on this map do not imply official "
              "endorsement or acceptance by the United Nations.")
NOTE = ("Admin-1 figures are computed by the Hub from the published areas' figures (sum of people by phase over "
        "the areas assigned to each unit); they are not official admin-1 classifications. The highest area phase "
        "is context only. Special population groups (displaced people, refugees, returnees, camps) are kept apart "
        "and never added to a unit, and are not combined with IOM DTM figures. Areas below admin 1 are not drawn: "
        "the Hub holds no boundary set with the CH area codes.")
_CACHE: dict = {}
CACHE_TTL_S = 600


@lru_cache(maxsize=1)
def boundaries() -> dict:
    """The admin-1 map (scripts/build_admin1_map.py), read once per process: it only changes with a deploy."""
    if not ADMIN1_FILE.exists():
        return {"countries": {}}
    return json.loads(ADMIN1_FILE.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def reform_crosswalk() -> dict:
    """Admin-2 placements for countries whose admin-1 units were redrawn (scripts/build_reform_crosswalk.py)."""
    if not REFORM_FILE.exists():
        return {"countries": {}}
    return json.loads(REFORM_FILE.read_text(encoding="utf-8"))


def _boundary(meta: dict, country: dict | None) -> dict:
    return {"source": meta.get("source"), "licence": meta.get("licence"),
            "boundary_version": (country or {}).get("boundary_version") or meta.get("boundary_version"),
            "projection": meta.get("projection"), "clipped_to": meta.get("clipped_to"),
            "disclaimer": DISCLAIMER}


def subnational(s: Session, iso3: str, today: date | None = None) -> dict:
    """Every CH / IPC analysis of a country summed by COD-AB admin-1 unit, with the boundaries to draw them.
    Cached per process for ten minutes and data fingerprint (a new load recalculates it)."""
    today = today or date.today()
    key = (iso3, today, fs._fingerprint(s, list(fs.ACUTE) + ["population_total"]))
    hit = _CACHE.get(key)
    if hit and time.monotonic() - hit[0] < CACHE_TTL_S:
        return hit[1]
    out = _compute(s, iso3, today)
    if len(_CACHE) > 64:
        _CACHE.clear()
    _CACHE[key] = (time.monotonic(), out)
    return out


def _compute(s: Session, iso3: str, today: date) -> dict:
    meta = boundaries()
    country = meta.get("countries", {}).get(iso3)
    base = {"iso3": iso3, "method_version": S.METHOD_VERSION, "validity_policy": V.POLICY_VERSION,
            "boundary": _boundary(meta, country), "units": [], "crosswalk": None, "analyses": [], "note": NOTE}
    p3 = fs._available(s, iso3, "acute_fi_phase3plus")
    with_areas = [o for o in p3 if (o.attrs or {}).get("areas")]
    if not with_areas:
        return base | {"reason": "no_areas: no CH / IPC analysis with published areas for this country"}
    if not country:
        return base | {"reason": "no_boundaries: the Hub holds no admin-1 boundary set for this country"}
    cod_units = {u["pcode"]: [u["name"], *u.get("alt_names", [])] for u in country["units"]}
    reform = reform_crosswalk().get("countries", {}).get(iso3)
    an, _ = fs._analyses_from(p3, fs._available(s, iso3, "acute_fi_population_analysed"))
    population = fs.population_by_year(fs._available(s, iso3, "population_total"))
    nat = {y: o.value for y, o in population.items()}
    by_id = {o.id: o for o in with_areas}
    rows = sorted([(a, by_id[a.observation_ids[0]]) for a in an if a.analysed and a.observation_ids[0] in by_id],
                  key=lambda r: (r[0].period_start, r[0].situation != "current"))
    first = [S.aggregate(iso3, o.attrs["areas"], cod_units, reform=reform) for _, o in rows]
    usual = S.usual_populations([r["units"] for r in first])
    analyses = []
    for a, o in rows:
        agg = S.aggregate(iso3, o.attrs["areas"], cod_units, usual, reform)
        d = V.annotate(a.out(nat, today), today)
        analyses.append({
            "situation": a.situation, "period_start": d["period_start"], "period_end": d["period_end"],
            "analysis_cycle": a.cycle, "classification_system": a.system, "assessment_type": d["assessment_type"],
            "validity": d["validity"], "in_force": V.in_force(d), "coverage": d["coverage"],
            "evidence_age_days": d["evidence_age_days"], "flags": list(a.flags), "observation_id": o.id,
            "population_analysed": a.analysed, "units": agg["units"], "unmatched_areas": agg["unmatched_areas"],
            "unmatched_population": agg["unmatched_population"],
            "boundary_changed_admin1": agg["boundary_changed_admin1"], "split_areas": agg["split_areas"],
            "special_groups": agg["special_groups"],
            "basis": "computed by the Hub from the areas' figures; not an official admin-1 classification",
        })
    report = S.crosswalk_report(iso3, [o.attrs["areas"] for _, o in rows], cod_units, reform)
    return base | {
        "units": [{k: u[k] for k in ("pcode", "name", "d", "cx", "cy")} for u in country["units"]],
        "crosswalk": {k: report[k] for k in ("matched", "matched_units", "methods", "unmatched", "overrides",
                                             "boundary_rule", "reform")},
        "analyses": analyses,
        "rules": {"partial_admin1_share": S.PARTIAL_ADMIN1_SHARE,
                  "partial_admin1": "no whole-admin-1 row and a population analysed under this share of the "
                                    "unit's median over the country's analyses",
                  "special_groups": "areas whose name or code designates displaced people, refugees, returnees, "
                                    "camps, sites or host communities; kept out of every admin-1 sum"},
    }
