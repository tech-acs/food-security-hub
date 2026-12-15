"""National summaries of published subnational climate indicators (M5), with explicit coverage eligibility."""
from dataclasses import dataclass


def _check(name: str, ok: bool, detail: str) -> dict:
    return {"check": name, "passed": bool(ok), "detail": detail}


@dataclass
class UnitValue:
    unit_id: str
    value: float | None  # anomaly, % of the long-term average (100 = normal)
    weight: float | None  # n_pixels of the unit (area weight on the CHIRPS grid)
    observation_id: str
    prelim: bool = False


def rainfall_anomaly_summary(units: list[UnitValue], expected: dict[str, float], *, min_coverage: float = 0.9,
                             deficit_below: float = 75.0, surplus_above: float = 125.0,
                             baseline: str = "1989-2018") -> dict:
    """Pixel-weighted national rainfall anomaly and the area share in deficit/surplus.

    `expected` maps every admin unit of the country (as published by the provider) to its pixel count; coverage
    is the pixel-weighted share of those units with a value for the dekad. Below `min_coverage`, no national figure
    is produced. Weighted mean of ratios is an area-weighted average anomaly; it is not national total rainfall.
    """
    checks, gaps = [], []
    total_w = sum(w for w in expected.values() if w)
    have = [u for u in units if u.value is not None and u.weight and u.unit_id in expected]
    cov_w = sum(u.weight for u in have)
    coverage = cov_w / total_w if total_w else 0.0
    checks.append(_check("unit_coverage", coverage >= min_coverage,
                         f"{len(have)} of {len(expected)} admin units, {coverage:.1%} of pixels (minimum {min_coverage:.0%})"))
    if coverage < min_coverage:
        gaps.append({"requirement": f"anomaly values for >= {min_coverage:.0%} of the country's pixels",
                     "status": "insufficient_coverage"})
        return {"eligible": False, "checks": checks, "gaps": gaps, "outputs": {"coverage": round(coverage, 4)}}
    mean = sum(u.value * u.weight for u in have) / cov_w
    deficit = sum(u.weight for u in have if u.value < deficit_below) / cov_w
    surplus = sum(u.weight for u in have if u.value > surplus_above) / cov_w
    prelim = any(u.prelim for u in have)
    return {"eligible": True, "checks": checks, "gaps": gaps, "outputs": {
        "weighted_anomaly_pct": round(mean, 1), "area_share_deficit_pct": round(100 * deficit, 1),
        "area_share_surplus_pct": round(100 * surplus, 1), "deficit_below_pct": deficit_below,
        "surplus_above_pct": surplus_above, "units": len(have), "units_expected": len(expected),
        "coverage": round(coverage, 4), "contains_prelim": prelim,
        "units_in_deficit": sorted(u.unit_id for u in have if u.value < deficit_below),
        "formula": "sum(anomaly x n_pixels) / sum(n_pixels) over admin units with values; deficit share = "
                   "pixel share of units below the deficit threshold",
        "baseline": baseline,
        "interpretation": f"Rainfall anomaly relative to the {baseline} average (100 = normal). A deficit does not "
                          "by itself establish crop loss or food insecurity.",
    }}
