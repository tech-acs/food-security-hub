"""Raster-based exposure products (M5 agricultural stress, M6 population exposure) and forecast-skill gating.

All functions are deterministic and operate on bounded in-memory arrays (one tile or one administrative unit at a
time); callers are responsible for chunking larger rasters. Every result returns `eligible`, `checks`, `gaps`
and `outputs`, like the other analytics modules.

Release conditions encoded here:
- Agricultural stress exposure reports masks, season, threshold and the valid-area fraction, and is ineligible
  when the valid in-season agricultural area is below the configured minimum fraction.
- Population exposure aggregates a dated population COUNT surface (never densities) within a documented hazard
  footprint, using fractional cell overlap (count preserving). Results are labelled modelled exposure and are
  never an official assessment denominator.
- Environmental stress alone never establishes crop loss, yield or an official food-insecurity phase.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # numpy is imported where it is used: the API process has no need of it
    import numpy as np

EARTH_RADIUS_KM = 6371.0088


def _check(name: str, ok: bool, detail: str) -> dict:
    return {"check": name, "passed": bool(ok), "detail": detail}


def cell_areas_km2(lat_centers: np.ndarray, res_deg: float, n_cols: int) -> np.ndarray:
    """Area of regular lat/lon cells (km2), exact on the sphere: R^2 * dlon * (sin(lat_top) - sin(lat_bottom))."""
    import numpy as np
    lat = np.asarray(lat_centers, dtype="float64")
    top, bottom = np.radians(lat + res_deg / 2), np.radians(lat - res_deg / 2)
    rows = EARTH_RADIUS_KM ** 2 * np.radians(res_deg) * np.abs(np.sin(top) - np.sin(bottom))
    return np.repeat(rows[:, None], n_cols, axis=1)


@dataclass
class StressLayer:
    """One dekad/season of a stress index on a regular grid, with its own NoData."""

    values: np.ndarray  # e.g. VHI (0-100) or a rainfall anomaly ratio
    nodata: float | None
    index_name: str  # e.g. "VHI"
    stressed_when: str  # "below" or "above"
    threshold: float
    period_start: date
    period_end: date
    source: str


def agricultural_stress_exposure(layer: StressLayer, agri_mask: np.ndarray, in_season: np.ndarray,
                                 cell_area: np.ndarray, *, season: str, mask_name: str,
                                 min_valid_fraction: float = 0.8) -> dict:
    """100 x affected valid in-season agricultural area / total valid in-season agricultural area.

    `agri_mask` (bool) is the crop or pasture mask; `in_season` (bool) marks cells inside the season window;
    `cell_area` gives each cell's true area so the percentage is area weighted.
    """
    import numpy as np
    v = np.asarray(layer.values, dtype="float64")
    shapes = {a.shape for a in (v, agri_mask, in_season, cell_area)}
    checks, gaps = [_check("grids_aligned", len(shapes) == 1, f"array shapes {sorted(shapes)}")], []
    if len(shapes) != 1:
        gaps.append({"requirement": "stress, mask, season and area grids on one grid", "status": "incompatible"})
        return {"eligible": False, "checks": checks, "gaps": gaps, "outputs": None}
    valid = np.isfinite(v) if layer.nodata is None else (np.isfinite(v) & (v != layer.nodata))
    candidate = agri_mask.astype(bool) & in_season.astype(bool)
    total_area = float(cell_area[candidate].sum())
    checks.append(_check("agricultural_area_present", total_area > 0, f"in-season agricultural area {total_area:.1f} km2"))
    if total_area <= 0:
        gaps.append({"requirement": "in-season agricultural area within the geography", "status": "not_applicable"})
        return {"eligible": False, "checks": checks, "gaps": gaps, "outputs": None}
    valid_cand = candidate & valid
    valid_area = float(cell_area[valid_cand].sum())
    frac = valid_area / total_area
    checks.append(_check("valid_area_fraction", frac >= min_valid_fraction,
                         f"valid in-season agricultural area fraction {frac:.3f} (minimum {min_valid_fraction})"))
    if frac < min_valid_fraction:
        gaps.append({"requirement": f"valid {layer.index_name} pixels over >= {min_valid_fraction:.0%} of in-season "
                                    f"agricultural area", "status": "insufficient_coverage"})
        return {"eligible": False, "checks": checks, "gaps": gaps,
                "outputs": {"valid_area_fraction": round(frac, 4)}}  # coverage is reported, the percentage is not
    stressed = (v < layer.threshold) if layer.stressed_when == "below" else (v > layer.threshold)
    affected_area = float(cell_area[valid_cand & stressed].sum())
    return {"eligible": True, "checks": checks, "gaps": gaps, "outputs": {
        "affected_pct": round(100 * affected_area / valid_area, 2), "affected_area_km2": round(affected_area, 1),
        "valid_area_km2": round(valid_area, 1), "valid_area_fraction": round(frac, 4),
        "index": layer.index_name, "threshold": layer.threshold, "stressed_when": layer.stressed_when,
        "mask": mask_name, "season": season, "period_start": layer.period_start.isoformat(),
        "period_end": layer.period_end.isoformat(), "source": layer.source,
        "formula": "100 x affected valid in-season agricultural area / total valid in-season agricultural area",
        "interpretation": "Environmental stress indicator. It does not establish crop loss, yield or a "
                          "food-insecurity phase.",
    }}


@dataclass
class PopulationSurface:
    counts: np.ndarray  # persons per cell (counts, not densities)
    unit: str  # must be "persons"
    reference_year: int
    source: str
    nodata: float | None = None


def population_exposure(pop: PopulationSurface, footprint_fraction: np.ndarray, *, hazard: str, hazard_year: int,
                        footprint_source: str, max_year_gap: int = 5, min_valid_fraction: float = 0.95) -> dict:
    """Modelled exposure = sum(count x fractional overlap of the cell with the hazard footprint) over valid cells.

    `footprint_fraction` is 0..1 per cell (share of the cell inside the footprint), so aggregation is count
    preserving; resampling a density surface is not allowed here.
    """
    import numpy as np
    checks, gaps = [], []
    unit_ok = pop.unit == "persons"
    checks.append(_check("population_counts", unit_ok, f"population unit '{pop.unit}' (counts required, not densities)"))
    gap_years = abs(hazard_year - pop.reference_year)
    checks.append(_check("population_date", gap_years <= max_year_gap,
                         f"population reference year {pop.reference_year} vs hazard year {hazard_year} (max gap {max_year_gap})"))
    f = np.asarray(footprint_fraction, dtype="float64")
    shape_ok = f.shape == pop.counts.shape and bool(np.all((f[np.isfinite(f)] >= 0) & (f[np.isfinite(f)] <= 1)))
    checks.append(_check("footprint_aligned", shape_ok, "footprint is an overlap fraction 0..1 on the population grid"))
    if not (unit_ok and gap_years <= max_year_gap and shape_ok):
        for c in checks:
            if not c["passed"]:
                gaps.append({"requirement": c["detail"], "status": "incompatible"})
        return {"eligible": False, "checks": checks, "gaps": gaps, "outputs": None}
    c = np.asarray(pop.counts, dtype="float64")
    valid = np.isfinite(c) & (c >= 0)
    if pop.nodata is not None:
        valid &= c != pop.nodata
    in_fp = np.isfinite(f) & (f > 0)
    frac = float(valid[in_fp].mean()) if in_fp.any() else 0.0
    checks.append(_check("valid_population_cells", frac >= min_valid_fraction,
                         f"valid population cells within the footprint {frac:.3f} (minimum {min_valid_fraction})"))
    if not in_fp.any() or frac < min_valid_fraction:
        gaps.append({"requirement": f"valid population cells over >= {min_valid_fraction:.0%} of the footprint",
                     "status": "insufficient_coverage"})
        return {"eligible": False, "checks": checks, "gaps": gaps, "outputs": {"valid_cell_fraction": round(frac, 4)}}
    exposed = float(np.nansum(np.where(valid & in_fp, c * f, 0.0)))
    return {"eligible": True, "checks": checks, "gaps": gaps, "outputs": {
        "exposed_persons_modelled": round(exposed), "valid_cell_fraction": round(frac, 4),
        "population_source": pop.source, "population_reference_year": pop.reference_year, "hazard": hazard,
        "hazard_year": hazard_year, "footprint_source": footprint_source,
        "overlap_method": "fractional cell overlap (count preserving)",
        "label": "Modelled exposure. Not an official assessment population and not a count of affected people.",
    }}


# ------------------------------------------------------------------ forecast skill gating
@dataclass
class SkillEvaluation:
    """Hindcast evaluation for a Hub-generated or locally calibrated numerical forecast product."""

    model: str
    version: str
    season: str
    lead_months: int
    hindcast_years: tuple[int, int]
    metric: str  # e.g. "ROC area (below-normal tercile)"
    value: float
    leakage_checked: bool  # calibration and evaluation periods separated


def forecast_trigger_policy(kind: str, skill: SkillEvaluation | None, *, min_skill: float = 0.6,
                            forecast_init: date | None = None) -> dict:
    """Decide how a forecast may be used by watch rules.

    kind = "local_numerical": Hub-generated/locally calibrated numbers. Automated decision triggers require an
           evaluated, leakage-checked hindcast with skill >= min_skill for the same season and lead.
    kind = "attributed_outlook": published expert outlooks (IPC/CH projections, FEWS NET scenarios, RCOF
           consensus). They are shown as contextual evidence with their own assumptions and validity, and never
           trigger automatically; numerical hindcast requirements do not apply to them.
    """
    if kind == "attributed_outlook":
        return {"display": "contextual", "automated_trigger_allowed": False,
                "reason": "Attributed outlook: shown with its original assumptions and validity period; analyst review only."}
    if kind != "local_numerical":
        raise ValueError(kind)
    if skill is None:
        return {"display": "experimental", "automated_trigger_allowed": False,
                "reason": "No evaluated local hindcast skill: automated decision triggers are disabled."}
    problems = []
    if not skill.leakage_checked:
        problems.append("calibration/evaluation separation not confirmed (future-data leakage risk)")
    if forecast_init and skill.hindcast_years[1] >= forecast_init.year:
        problems.append("hindcast period overlaps the forecast initialization year")
    if skill.value < min_skill:
        problems.append(f"{skill.metric} {skill.value:.2f} below the minimum {min_skill:.2f}")
    if problems:
        return {"display": "experimental", "automated_trigger_allowed": False, "reason": "; ".join(problems)}
    return {"display": "evaluated", "automated_trigger_allowed": True,
            "reason": f"{skill.metric} {skill.value:.2f} for {skill.season}, lead {skill.lead_months} month(s), "
                      f"hindcast {skill.hindcast_years[0]}-{skill.hindcast_years[1]} ({skill.model} {skill.version})."}
