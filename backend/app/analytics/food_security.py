"""M1 food security and nutrition products over persisted observations. Pure functions: inputs in, result out.

Four products, each keeping apart what measures different things:
- acute_fi_situation: the latest current and projected Cadre Harmonisé / IPC figures for a country, as people in
  Phase 3+ among the population of the areas analysed (never a national prevalence when coverage is partial).
- assessment_timeline: every analysis period on record, current and projected, in order, with gaps in years.
- nutrition_diet_profile: the latest value of each nutrition, food-access and diet-cost indicator, each with its
  own year, source and evidence type; survey and modelled series stay on separate lines.
- source_comparison: acute (CH/IPC), experience-based (FIES), chronic (undernourishment) and economic access
  (healthy-diet affordability) measures side by side by year. Different constructs: shown, never reconciled.
"""
from dataclasses import dataclass, field
from datetime import date


def _check(name: str, ok: bool, detail: str) -> dict:
    return {"check": name, "passed": bool(ok), "detail": detail}


@dataclass
class Analysis:
    """One CH/IPC analysis of a country for one reference period and situation (Hub totals over areas analysed)."""
    situation: str  # current | projected
    period_start: date
    period_end: date
    phase3plus: float | None
    analysed: float | None
    system: str
    cycle: str
    flags: list[str] = field(default_factory=list)
    observation_ids: list[str] = field(default_factory=list)

    @property
    def share_pct(self) -> float | None:
        if self.phase3plus is None or not self.analysed:
            return None
        return round(100 * self.phase3plus / self.analysed, 1)

    def out(self, national_population: float | None = None) -> dict:
        d = {"situation": self.situation, "period_start": self.period_start.isoformat(),
             "period_end": self.period_end.isoformat(), "phase3plus": self.phase3plus,
             "population_analysed": self.analysed, "share_phase3plus_pct": self.share_pct,
             "classification_system": self.system, "analysis_cycle": self.cycle, "flags": list(self.flags)}
        if national_population and self.analysed:
            d["analysed_share_of_national_pct"] = round(100 * self.analysed / national_population, 1)
        return d


@dataclass
class Point:
    """The value of one indicator for one period (an observation), as the profile and comparison read it."""
    indicator: str
    value: float | None
    period_start: date
    period_end: date
    dataset: str
    evidence_type: str
    unit: str | None
    observation_id: str
    uncertainty: dict | None = None
    flags: list[str] = field(default_factory=list)

    @property
    def label(self) -> str:
        a, b = self.period_start.year, self.period_end.year
        return str(a) if a == b else f"{a}-{b}"

    def out(self) -> dict:
        return {"indicator": self.indicator, "value": self.value, "period": self.label,
                "period_start": self.period_start.isoformat(), "period_end": self.period_end.isoformat(),
                "dataset": self.dataset, "evidence_type": self.evidence_type, "unit": self.unit,
                "uncertainty": self.uncertainty, "flags": list(self.flags), "observation_id": self.observation_id}


ACUTE_LANGUAGE = ("People in Phase 3 or above among the population of the areas analysed. Where the analysis covers "
                  "only part of the country this is not a national prevalence; projections are labelled as such.")


def acute_fi_situation(analyses: list[Analysis], *, today: date, national_population: float | None = None,
                       national_population_year: int | None = None, max_age_days: int = 548) -> dict:
    checks, gaps = [], []
    current = sorted([a for a in analyses if a.situation == "current" and a.analysed], key=lambda a: a.period_start)
    checks.append(_check("current_analysis", bool(current),
                         f"{len(current)} current analyses on record" if current else "no current analysis on record"))
    if not current:
        gaps.append({"requirement": "a current Cadre Harmonisé or IPC analysis for the country", "status": "missing"})
        return {"eligible": False, "checks": checks, "gaps": gaps, "outputs": None, "language_rule": ACUTE_LANGUAGE}
    # The latest analysis covering the country's usual area; a later partial analysis (a few areas re-analysed)
    # is listed beside it, never presented as the country's situation.
    full = [a for a in current if "partial_area_coverage" not in a.flags]
    cur = full[-1] if full else current[-1]
    checks.append(_check("area_coverage", "partial_area_coverage" not in cur.flags,
                         "latest current analysis covers the usual analysed area" if full else
                         "only partial-area analyses on record"))
    partial_later = [a for a in current if a.period_start > cur.period_start and a not in full]
    age = (today - cur.period_end).days
    checks.append(_check("recency", age <= max_age_days,
                         f"latest current period ended {cur.period_end} ({max(age, 0)} days ago; limit {max_age_days})"))
    proj = sorted([a for a in analyses if a.situation == "projected" and a.analysed and a.period_end > cur.period_end
                   and "partial_area_coverage" not in a.flags], key=lambda a: (a.period_start, a.cycle))
    nxt = proj[0] if proj else None
    if nxt is None:
        gaps.append({"requirement": "a projection for a period after the latest current analysis",
                     "status": "not published"})
    outputs = {
        "current": cur.out(national_population), "projected": nxt.out(national_population) if nxt else None,
        "change_phase3plus": (nxt.phase3plus - cur.phase3plus) if nxt and nxt.phase3plus is not None
        and cur.phase3plus is not None else None,
        "same_cycle": bool(nxt and nxt.cycle == cur.cycle),
        "later_partial_analyses": [a.out(national_population) for a in partial_later],
        "stale": age > max_age_days, "national_population": national_population,
        "national_population_year": national_population_year,
        "coverage_note": ("The analysis covers part of the country (flag partial_area_coverage)."
                          if "partial_area_coverage" in cur.flags else
                          "Read with the population analysed; areas outside the analysis are not counted."),
        "interpretation": ACUTE_LANGUAGE,
    }
    return {"eligible": True, "checks": checks, "gaps": gaps, "outputs": outputs, "language_rule": ACUTE_LANGUAGE}


def assessment_timeline(analyses: list[Analysis]) -> dict:
    rows = sorted([a for a in analyses if a.analysed], key=lambda a: (a.period_start, a.situation != "current"))
    checks = [_check("analyses_on_record", bool(rows), f"{len(rows)} analysis periods")]
    if not rows:
        return {"eligible": False, "checks": checks,
                "gaps": [{"requirement": "any Cadre Harmonisé or IPC analysis for the country", "status": "missing"}],
                "outputs": None}
    years = sorted({a.period_start.year for a in rows if a.situation == "current"})
    missing_years = [y for y in range(years[0], years[-1] + 1) if y not in years] if years else []
    return {"eligible": True, "checks": checks, "gaps": [], "outputs": {
        "periods": [a.out() for a in rows], "first": rows[0].period_start.isoformat(),
        "last": rows[-1].period_end.isoformat(), "systems": sorted({a.system for a in rows}),
        "years_with_current_analysis": years, "years_without_current_analysis": missing_years,
        "interpretation": "Each period is the most recent cycle's figure for it; earlier cycles' figures are kept "
                          "as revisions in the evidence history.",
    }}


PROFILE = [  # (domain, indicator, label): survey and modelled series are separate lines, never merged
    ("nutrition", "stunting_prevalence", "Stunting, under 5 (survey)"),
    ("nutrition", "stunting_prevalence_modelled", "Stunting, under 5 (JME model)"),
    ("nutrition", "wasting_prevalence", "Wasting, under 5 (survey)"),
    ("nutrition", "overweight_prevalence", "Overweight, under 5 (survey)"),
    ("nutrition", "overweight_prevalence_modelled", "Overweight, under 5 (JME model)"),
    ("food_access", "undernourishment_prevalence", "Prevalence of undernourishment"),
    ("food_access", "fies_moderate_severe_prevalence", "Moderate or severe food insecurity (FIES)"),
    ("food_access", "fies_severe_prevalence", "Severe food insecurity (FIES)"),
    ("diet_cost", "healthy_diet_cost_ppp", "Cost of a healthy diet"),
    ("diet_cost", "healthy_diet_unaffordable_pct", "Unable to afford a healthy diet"),
]


def nutrition_diet_profile(latest: dict[str, Point | None], earlier: dict[str, Point | None] | None = None) -> dict:
    """`latest[indicator]` is the newest available point; `earlier[indicator]`, when given, the point about five
    years before it in the same series (for a change, never across series)."""
    earlier = earlier or {}
    rows, domains = [], {}
    for domain, ind, label in PROFILE:
        p = latest.get(ind)
        e = earlier.get(ind)
        row = {"domain": domain, "indicator": ind, "label": label, "latest": p.out() if p else None,
               "earlier": e.out() if e and p and e.value is not None else None}
        if p and e and p.value is not None and e.value is not None:
            row["change"] = round(p.value - e.value, 1)
        rows.append(row)
        if p and p.value is not None:
            domains[domain] = domains.get(domain, 0) + 1
    checks = [_check(f"{d}_available", d in domains, f"{domains.get(d, 0)} indicators with a value")
              for d in ("nutrition", "food_access", "diet_cost")]
    eligible = "nutrition" in domains and ("food_access" in domains or "diet_cost" in domains)
    gaps = [] if eligible else [{"requirement": "a nutrition value and a food-access or diet-cost value",
                                 "status": "insufficient_inputs"}]
    return {"eligible": eligible, "checks": checks, "gaps": gaps, "outputs": {
        "rows": rows, "domains_available": sorted(domains),
        "interpretation": "Each line is its own series with its own year and source. Survey and modelled "
                          "nutrition estimates are not combined; FAO 3-year averages are labelled with their window.",
    } if eligible else {"rows": rows}}


COMPARISON = [  # (measure id, label, construct)
    ("acute_fi_phase3plus_share", "Phase 3+ (CH/IPC), share of population analysed",
     "acute food insecurity, point in time, areas analysed (consensus classification)"),
    ("fies_moderate_severe_prevalence", "Moderate or severe food insecurity (FIES)",
     "experienced food insecurity over a year, national, 3-year average"),
    ("fies_severe_prevalence", "Severe food insecurity (FIES)",
     "experienced severe food insecurity over a year, national, 3-year average"),
    ("undernourishment_prevalence", "Prevalence of undernourishment",
     "chronic dietary energy deficit, national, modelled 3-year average"),
    ("healthy_diet_unaffordable_pct", "Unable to afford a healthy diet",
     "economic access to a healthy diet, national, annual"),
]
COMPARISON_RULE = ("These measures answer different questions over different populations and periods. They are shown "
                   "together for context only: never averaged, reconciled or ranked against each other. CH/IPC "
                   "analyses of part of the usual area are left out of the comparison.")


def _year_of(p: Point) -> int:
    """The year a point is shown under: a multi-year average on its middle year (2023-2025 -> 2024), so one FAO
    window never fills three columns; a period inside one year on that year."""
    return (p.period_start.year + p.period_end.year) // 2


def _shown(series: dict[str, list[Point]]) -> list[Point]:
    return [p for v in series.values() for p in v if p.value is not None and "partial_area_coverage" not in p.flags]


def comparison_last_year(series: dict[str, list[Point]], default: int) -> int:
    """The last year the table can fill: the latest year a shown point sits on. Partial-coverage analyses and
    the end of a 3-year window do not count, so the table never ends on an empty column."""
    return max([_year_of(p) for p in _shown(series)] or [default])


def source_comparison(series: dict[str, list[Point]], *, years: list[int]) -> dict:
    """`series[measure]` lists the points of each measure (for CH/IPC: current analyses, value = share of the
    population analysed). A year cell holds the measure's point for that year: for CH/IPC, the latest current
    analysis of the year; for FAO 3-year averages, the window centred on it."""
    table, have = [], []
    for mid, label, construct in COMPARISON:
        pts = sorted([p for p in series.get(mid, []) if p.value is not None
                      and "partial_area_coverage" not in p.flags], key=lambda p: p.period_end)
        cells = {}
        for p in pts:  # sorted by period end: a later point of the same year replaces an earlier one
            if years[0] <= _year_of(p) <= years[-1]:
                cells[str(_year_of(p))] = p.out()
        if cells:
            have.append(mid)
        table.append({"measure": mid, "label": label, "construct": construct, "cells": cells})
    checks = [_check("measures_available", len(have) >= 2, f"{len(have)} measures with values in {years[0]}-{years[-1]}")]
    eligible = len(have) >= 2
    return {"eligible": eligible, "checks": checks,
            "gaps": [] if eligible else [{"requirement": "at least two measures with values in the window",
                                          "status": "insufficient_inputs"}],
            "outputs": {"years": years, "table": table, "measures_available": have, "language_rule": COMPARISON_RULE},
            "language_rule": COMPARISON_RULE}
