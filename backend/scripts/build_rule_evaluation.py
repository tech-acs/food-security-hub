"""Test the rainfall and crop-stress alert rules against national cereal harvests (FAOSTAT).

Rules of the test, fixed on 2026-12-30 before any result:
- Reference event: the country's cereal yield (production / harvested area over the FAOSTAT cereals the Hub holds) is at
  least 10% under the median of the five years before it. An objective record, not a list of food crises: a crisis caused
  by conflict or prices is not in it, and a bad harvest is not always a crisis.
- Alert: the rule would have fired in at least one dekad of that calendar year.
- Rules tested: W-RAIN-01 and W-ASI-01 as they ran until 2026-12-30, and stricter versions of each. The first run showed
  that both fired in over 95% of country-years, so a grid of versions was added before it was looked at:
  rain, dry-season units left out: at least 30, 40, 50, 60 or 70% of the area in deficit, for at least 1, 3 or 6 dekads of the year;
  ASI: at least 5, 10, 20, 30, 40 or 50% of the regions at 25% stressed cropland or more, for at least 1, 3 or 6 dekads.
  The version with the best Peirce score on the first half of the years is chosen, and judged on the second half only. It
  replaces the running rule if the 90% range of its score on that second half is above 0.
- Scores: hit rate (events with an alert), false-alarm ratio (alerts without an event), false-alarm rate (event-free years with
  an alert), and the Peirce score = hit rate - false-alarm rate: 0 is what guessing gives, 1 is perfect. The 90% range
  comes from resampling whole years, since droughts hit many countries at once.
- A rule is called `informative` when that range is above 0.

    python scripts/build_rule_evaluation.py     # needs the cache of scripts/build_outlook_skill.py and the local database
"""
import json
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import select  # noqa: E402

from app.adapters import chirps3  # noqa: E402
from app.db import session_scope  # noqa: E402
from app.models import Observation  # noqa: E402
from app.services.watch import RULES  # noqa: E402
from scripts.build_outlook_skill import dekad_file  # noqa: E402

CEREALS = {"15": "wheat", "27": "rice", "44": "barley", "56": "maize", "79": "millet", "83": "sorghum", "6": "teff"}
SHORTFALL, REFERENCE_YEARS, BOOTSTRAPS = -10.0, 5, 5000


def harvests() -> dict[tuple[str, int], float]:
    """Yield anomaly (%) per country and year against the median of the five years before."""
    tons, area = defaultdict(float), defaultdict(float)
    with session_scope() as s:
        rows = s.execute(select(Observation.iso3, Observation.period_start, Observation.commodity_id, Observation.indicator_id, Observation.value)
                         .where(Observation.dataset_id == "faostat-bulk-qcl", Observation.value.is_not(None),
                                Observation.indicator_id.in_(("production_quantity", "area_harvested")),
                                Observation.commodity_id.in_([f"fao:{k}" for k in CEREALS]))).all()
    seen = defaultdict(dict)
    for iso, d, item, ind, v in rows:
        seen[(iso, d.year, item)][ind] = v
    for (iso, y, _), v in seen.items():
        if v.get("area_harvested") and v.get("production_quantity") is not None:
            tons[iso, y] += v["production_quantity"]
            area[iso, y] += v["area_harvested"]
    yields = {k: tons[k] / area[k] for k in area}
    out = {}
    for (iso, y), v in yields.items():
        before = [yields[iso, y - k] for k in range(1, REFERENCE_YEARS + 1) if (iso, y - k) in yields]
        if len(before) == REFERENCE_YEARS:
            out[iso, y] = 100 * (v / float(np.median(before)) - 1)
    return out


def rain_shares(years) -> dict[tuple[str, int], np.ndarray]:
    """Per country and year: (dekad, [any season, dry-season units left out]) percent of the area in deficit."""
    th = RULES["W-RAIN-01"]["thresholds"]
    units, lta = chirps3.load_units()["units"], chirps3.load_lta()["lta"]
    idx, w = np.array([u["idx"] for u in units]), np.array([u["cells"] for u in units], float)
    iso = np.array([u["iso3"] for u in units])
    base = np.array([[np.nan if v is None else v for v in lta.get(str(i), [None] * 36)] for i in idx]).T
    out: dict = {}
    for y in years:
        ds = chirps3.dekads(date(y - 1, 10, 11), date(y, 12, 31))
        if not all(dekad_file(d).exists() for d in ds):
            continue
        rain = np.stack([np.load(dekad_file(d))[idx] for d in ds])
        norm = np.stack([base[chirps3.dekad_index(d)] for d in ds])
        normal = np.stack([norm[k - 8:k + 1].sum(0) for k in range(8, len(ds))])
        total = np.stack([rain[k - 8:k + 1].sum(0) for k in range(8, len(ds))])
        with np.errstate(invalid="ignore", divide="ignore"):
            low = 100 * total / normal < th["deficit_below_pct"]
        counted = np.isfinite(normal) & (normal > 0)
        wet = normal >= chirps3.LOW_BASELINE_MM["3m"]
        for c in np.unique(iso):
            u = iso == c
            held = np.maximum((w * counted)[:, u].sum(1), 1)
            out[str(c), y] = 100 * np.stack([(w * (low & counted))[:, u].sum(1) / held, (w * (low & counted & wet))[:, u].sum(1) / held], 1)
    return out


def asi_shares() -> dict[tuple[str, int], np.ndarray]:
    """Per country and year: per dekad, the percent of regions whose ASI reaches the watch threshold."""
    th = RULES["W-ASI-01"]["thresholds"]
    by = defaultdict(list)
    with session_scope() as s:
        for iso, d, v in s.execute(select(Observation.iso3, Observation.period_start, Observation.value).where(
                Observation.indicator_id == "agricultural_stress_index", Observation.value.is_not(None))):
            by[iso, d].append(v >= th["watch_pct"])
    out = defaultdict(list)
    for (iso, d), v in by.items():
        out[iso, d.year].append(100 * sum(v) / len(v))
    return {k: np.array(v) for k, v in out.items()}


def lasting(shares, pct: float, dekads: int) -> dict[tuple[str, int], bool]:
    return {k: bool((v >= pct).sum() >= dekads) for k, v in shares.items()}


def choose(shares, events, grid) -> dict:
    """The version with the best score on the first half of the years, and what it does on the second."""
    years = sorted({y for _, y in set(shares) & set(events)})
    first = set(years[:len(years) // 2])
    part = [{k: v for k, v in events.items() if (k[1] in first) is early} for early in (True, False)]
    best = max(grid, key=lambda g: evaluate(lasting(shares, *g), part[0], ranges=False)["peirce"])
    confirm = evaluate(lasting(shares, *best), part[1])
    return {"pct": best[0], "dekads": best[1], "chosen_on": evaluate(lasting(shares, *best), part[0]), "confirmed_on": confirm,
            "accepted": confirm["informative"]}


def table(pairs) -> np.ndarray:
    a, e = np.array([p[0] for p in pairs], bool), np.array([p[1] for p in pairs], bool)
    return np.array([(a & e).sum(), (a & ~e).sum(), (~a & e).sum(), (~a & ~e).sum()])


def peirce(t):
    hit, false, miss, quiet = t
    return hit / (hit + miss) - false / (false + quiet) if hit + miss and false + quiet else np.nan


def evaluate(alerts, events, ranges: bool = True) -> dict:
    keys = sorted(set(alerts) & set(events))
    by_year = defaultdict(list)
    for k in keys:
        by_year[k[1]].append((alerts[k], events[k] <= SHORTFALL))
    years = sorted(by_year)
    tables = np.array([table(by_year[y]) for y in years])
    hit, false, miss, quiet = (int(x) for x in tables.sum(0))
    rng = np.random.default_rng(7)
    boot = [peirce(tables[rng.integers(0, len(years), len(years))].sum(0)) for _ in range(BOOTSTRAPS if ranges else 1)]
    lo, hi = np.nanquantile(boot, [0.05, 0.95])
    return {"years": [years[0], years[-1]], "countries": len({k[0] for k in keys}), "country_years": len(keys), "events": hit + miss,
            "alerts": hit + false, "hits": hit, "hit_rate_pct": round(100 * hit / (hit + miss), 1),
            "false_alarm_ratio_pct": round(100 * false / max(hit + false, 1), 1), "false_alarm_rate_pct": round(100 * false / (false + quiet), 1),
            "event_rate_pct": round(100 * (hit + miss) / len(keys), 1), "peirce": round(float(peirce(tables.sum(0))), 3),
            "peirce_90": [round(float(lo), 3), round(float(hi), 3)], "informative": bool(lo > 0)}


def main() -> None:
    events = harvests()
    ys = sorted({y for _, y in events})
    rain, asi = rain_shares(ys), asi_shares()
    res = {"W-RAIN-01": {"before": evaluate(lasting({k: v[:, 0] for k, v in rain.items()}, 30, 1), events),
                         "chosen": choose({k: v[:, 1] for k, v in rain.items()}, events,
                                          [(p, n) for p in (30, 40, 50, 60, 70) for n in (1, 3, 6)])},
           "W-ASI-01": {"before": evaluate(lasting(asi, 0.001, 1), events),
                        "chosen": choose(asi, events, [(p, n) for p in (5, 10, 20, 30, 40, 50) for n in (1, 3, 6)])}}
    out = Path(chirps3.__file__).resolve().parents[1] / "registry" / "data" / "rule_evaluation.json"
    out.write_text(json.dumps({"method": "rule-evaluation/1.0.0", "built": date.today().isoformat(), "shortfall_pct": SHORTFALL,
                               "reference": "FAOSTAT national cereal yield against the median of the five years before",
                               "rules": res}, indent=1), encoding="utf-8")
    for k, v in res.items():
        print(k, *(f"\n  {n}: {json.dumps(x)}" for n, x in v.items()))


if __name__ == "__main__":
    main()
