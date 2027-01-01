"""M1 food security and nutrition products over persisted observations. Pure functions: inputs in, result out.

Four products, each keeping apart what measures different things:
- acute_fi_situation: the latest current and projected Cadre Harmonisé / IPC figures for a country, as people in
  Phase 3+ among the population of the areas analysed (never a national prevalence when coverage is partial).
- assessment_timeline: every analysis period on record, current and projected, in order, with gaps in years and,
  per period, whether it is comparable with the previous period of the same situation (same areas and coverage).
- nutrition_diet_profile: the latest value of each nutrition, food-access and diet-cost indicator, each with its
  own year, source and evidence type; survey and modelled series stay on separate lines.
- source_comparison: acute (CH/IPC), experience-based (FIES), chronic (undernourishment) and economic access
  (healthy-diet affordability) measures side by side by year. Different constructs: shown, never reconciled.
"""
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date

from app.analytics import validity as V

def norm_name(s) -> str:
    """A name for identity checks: casefolded, accents and everything but letters and digits removed."""
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
                  .casefold())


SHARE_DECIMALS = 4  # shares are kept precise; pages round them for display (a Phase 5 share of 0.0047% is not 0%)


def _check(name: str, ok: bool, detail: str) -> dict:
    return {"check": name, "passed": bool(ok), "detail": detail}


Population = Mapping[int, float] | float | None  # national population by year, or one number used as given


def population_for(population: Population, period_start: date, period_end: date) -> tuple[float | None, int | None]:
    """(national population, its year) to compare an analysis with: the year in which the middle of the reference
    period falls, else the nearest year held, the earlier one on a tie. One bare number is used as given, year None."""
    if not isinstance(population, Mapping):
        return population, None
    if not population:
        return None, None
    middle = (period_start + (period_end - period_start) / 2).year
    year = min(population, key=lambda y: (abs(y - middle), y))
    return population[year], year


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
    phases: dict[str, float] = field(default_factory=dict)  # "1".."5" -> people (household phases)
    areas_by_phase: dict[str, int] = field(default_factory=dict)  # official area classifications, "1".."5"
    areas_analysed: int | None = None
    area_keys: frozenset[str] | None = None  # identity of each area analysed (P-code, else admin 1 / name)

    @property
    def share_pct(self) -> float | None:
        if self.phase3plus is None or not self.analysed:
            return None
        return round(100 * self.phase3plus / self.analysed, SHARE_DECIMALS)

    def out(self, national_population: Population = None, today: date | None = None) -> dict:
        d = {"situation": self.situation, "period_start": self.period_start.isoformat(),
             "period_end": self.period_end.isoformat(), "phase3plus": self.phase3plus,
             "population_analysed": self.analysed, "share_phase3plus_pct": self.share_pct,
             "classification_system": self.system, "analysis_cycle": self.cycle, "flags": list(self.flags)}
        population, year = population_for(national_population, self.period_start, self.period_end)
        if population and self.analysed:
            d["analysed_share_of_national_pct"] = round(100 * self.analysed / population, 1)
            d["national_population_year"] = year
        d.update(phase_breakdown(self.phases, self.analysed, self.areas_by_phase, self.areas_analysed))
        return V.annotate(d, today) if today else d


PHASE_NAMES = {"1": "Minimal", "2": "Stressed", "3": "Crisis", "4": "Emergency", "5": "Catastrophe"}
AREA_PHASE5 = "Famine"  # an area classified Phase 5; a household in Phase 5 is in Catastrophe


def phase_breakdown(phases: dict[str, float], analysed: float | None, areas_by_phase: dict[str, int],
                    areas_analysed: int | None) -> dict:
    """People and shares by household phase (1-5, 3+, 4+) and the count of areas by official area phase.

    Household Phase 5 (Catastrophe) is a count of people; an area classified Phase 5 is Famine. The two are kept
    apart: people in Catastrophe do not make an area a Famine area, and a Famine area count is not a population."""
    if not phases:
        return {}
    people = {k: phases.get(k) for k in PHASE_NAMES}
    known = all(v is not None for v in people.values())
    p3 = sum(people[k] or 0 for k in ("3", "4", "5"))
    p4 = sum(people[k] or 0 for k in ("4", "5"))
    people |= {"3+": p3, "4+": p4}
    share = {k: (round(100 * v / analysed, SHARE_DECIMALS) if analysed and v is not None else None) for k, v in people.items()}
    out = {"phases": people, "phase_share_pct": share, "phase4plus": p4, "phases_complete": known}
    if areas_by_phase:
        out["areas_by_phase"] = {k: int(areas_by_phase.get(k, 0)) for k in PHASE_NAMES}
        classified = [int(k) for k, n in areas_by_phase.items() if n]
        out["highest_area_phase"] = max(classified) if classified else None
        out["famine_areas"] = int(areas_by_phase.get("5", 0))
    if areas_analysed is not None:
        out["areas_analysed"] = areas_analysed
    return out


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
    validation: str | None = None  # the observation's validation status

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


def acute_fi_situation(analyses: list[Analysis], *, today: date, national_population: Population = None,
                       national_population_year: int | None = None) -> dict:
    """The latest broadly covered current analysis and the projection after it, each with its assessment type,
    validity and coverage (app.analytics.validity), and the assessment in force today, if any. Applicability is
    decided by the reference period alone: a period that has ended is history, however recent the publication.
    `national_population` maps years to populations; `national_population_year` is only the year of a bare number."""
    checks, gaps = [], []
    current = sorted([a for a in analyses if a.situation == "current" and a.analysed], key=lambda a: a.period_start)
    checks.append(_check("current_analysis", bool(current),
                         f"{len(current)} current analyses on record" if current else "no current analysis on record"))
    if not current:
        gaps.append({"requirement": "a current Cadre Harmonisé or IPC analysis for the country", "status": "missing"})
        return {"eligible": False, "checks": checks, "gaps": gaps, "outputs": None, "language_rule": ACUTE_LANGUAGE}
    # The latest analysis covering the country's usual area; a later partial analysis (a few areas re-analysed)
    # is listed beside it, never presented as the country's situation.
    full = [a for a in current if V.PARTIAL_FLAG not in a.flags]
    # one whose period has not started is given as `upcoming`, not as the latest evidence
    usable = full or current
    cur = next((a for a in reversed(usable) if a.period_start <= today), usable[-1])
    checks.append(_check("area_coverage", V.PARTIAL_FLAG not in cur.flags,
                         "latest current analysis covers the usual analysed area" if full else
                         "only partial-area analyses on record"))
    partial_later = [a for a in current if a.period_start > cur.period_start and a not in full]
    proj = sorted([a for a in analyses if a.situation == "projected" and a.analysed and a.period_end > cur.period_end
                   and V.PARTIAL_FLAG not in a.flags], key=lambda a: (a.period_start, a.cycle))

    def out(a: Analysis) -> dict:
        return a.out(national_population, today)

    # In force today: an analysis of the usual area whose period is running (a current analysis before a
    # projection); else the next one to start.
    usual = [a for a in analyses if a.analysed and V.PARTIAL_FLAG not in a.flags]
    running = sorted([a for a in usual if V.acute_validity(a.situation, a.period_start, a.period_end, today)
                      == "active"], key=lambda a: (a.situation != "current", -a.period_start.toordinal()))
    ahead = sorted([a for a in usual if V.acute_validity(a.situation, a.period_start, a.period_end, today)
                    == "upcoming"], key=lambda a: a.period_start)
    valid = out(running[0]) if running else None
    # the projection read beside the current analysis: the one in force, else the next to start; an expired one only when
    # no later projection is on record
    nxt = (running[0] if running and running[0] in proj else
           next((a for a in proj if a.period_end >= today), proj[0] if proj else None))
    if nxt is None:
        gaps.append({"requirement": "a projection for a period after the latest current analysis",
                     "status": "not published"})
    # running today but for part of the usual area only: said beside "none in force", never as the country's situation
    part_now = None if valid else next((a for a in sorted(analyses, key=lambda a: (a.situation != "current", -a.period_start.toordinal()))
                                        if a.analysed and V.PARTIAL_FLAG in a.flags and a.phase3plus is not None
                                        and a.period_start <= today <= a.period_end), None)
    checks.append(_check("validity", valid is not None,
                         f"in force today: {valid['assessment_type']} {valid['period_start']} to "
                         f"{valid['period_end']}" if valid else
                         f"no active assessment loaded in M1 on {today}: the latest current period ended {cur.period_end}"
                         + (f", the next projection's period ({nxt.period_start} to {nxt.period_end}) "
                            f"{'has ended' if nxt.period_end < today else 'has not started'}" if nxt else "")))
    c_out = out(cur)
    cur_population, cur_year = population_for(national_population, cur.period_start, cur.period_end)
    outputs = {
        "current": c_out, "projected": out(nxt) if nxt else None,
        "change_phase3plus": (nxt.phase3plus - cur.phase3plus) if nxt and nxt.phase3plus is not None
        and cur.phase3plus is not None else None,
        "same_cycle": bool(nxt and nxt.cycle == cur.cycle),
        "later_partial_analyses": [out(a) for a in partial_later],
        "status": "valid" if valid else "none_valid", "valid_now": valid,
        "partial_now": out(part_now) if part_now else None,
        "upcoming": out(ahead[0]) if ahead else None,
        "as_of": today.isoformat(), "validity_policy": V.POLICY_VERSION,
        # the population the latest current analysis is compared with; every analysis carries its own year
        "national_population": cur_population,
        "national_population_year": cur_year if cur_year is not None else national_population_year,
        "coverage_note": ("The analysis covers part of the country (flag partial_area_coverage)."
                          if V.PARTIAL_FLAG in cur.flags else
                          "Read with the population analysed; areas outside the analysis are not counted."),
        "interpretation": ACUTE_LANGUAGE,
    }
    return {"eligible": True, "checks": checks, "gaps": gaps, "outputs": outputs, "language_rule": ACUTE_LANGUAGE}


def assessment_timeline(analyses: list[Analysis], today: date | None = None,
                        national_population: Population = None) -> dict:
    rows = sorted([a for a in analyses if a.analysed], key=lambda a: (a.period_start, a.situation != "current"))
    checks = [_check("analyses_on_record", bool(rows), f"{len(rows)} analysis periods")]
    if not rows:
        return {"eligible": False, "checks": checks,
                "gaps": [{"requirement": "any Cadre Harmonisé or IPC analysis for the country", "status": "missing"}],
                "outputs": None}
    years = sorted({a.period_start.year for a in rows if a.situation == "current"})
    missing_years = [y for y in range(years[0], years[-1] + 1) if y not in years] if years else []
    periods = [a.out(national_population, today) for a in rows]
    last: dict[str, tuple[Analysis, dict]] = {}
    for a, d in zip(rows, periods):
        prev = last.get(a.situation)
        d["comparability"] = comparability(a, d, *(prev or (None, None)))
        last[a.situation] = (a, d)
    return {"eligible": True, "checks": checks, "gaps": [], "outputs": {
        "periods": periods, "first": rows[0].period_start.isoformat(),
        "last": rows[-1].period_end.isoformat(), "systems": sorted({a.system for a in rows}),
        "years_with_current_analysis": years, "years_without_current_analysis": missing_years,
        "interpretation": "Each period is the most recent cycle's figure for it; earlier cycles' figures are kept "
                          "as revisions in the evidence history.",
        "comparability_rule": COMPARABILITY_RULE,
    }}


# Two assessments are compared (a change in Phase 3+ read as a change in the situation) only when they cover the
# same areas: the same set of area P-codes (names where an area has none), a population analysed that changed by
# no more than this share (population growth and revised estimates move it a little every year; a larger change
# means a different area or a different population base), and a coverage that did not change (below).
COMPARABLE_POPULATION_CHANGE_PCT = 10.0
# CH analyses of a large country add or drop a few of their hundreds of areas each cycle (Nigeria: about 550 areas,
# a few changing each time), so identical sets would make almost no period comparable; at least this share of the
# areas of both periods together must be common to both
COMPARABLE_AREA_OVERLAP_PCT = 95.0
# A country that steadily covers about 80% of its population crosses the line between full and partial from one
# period to the next though its coverage hardly moved: another class counts as a change of coverage only when the
# share of the national population analysed also moved by more than this many percentage points
COMPARABLE_COVERAGE_CHANGE_PP = 5.0
COMPARABILITY_RULE = (f"comparable with the previous period of the same situation when at least "
                      f"{COMPARABLE_AREA_OVERLAP_PCT:g}% of the areas of the two periods together are common to both, "
                      f"the population analysed changed by at most {COMPARABLE_POPULATION_CHANGE_PCT:g}% and the "
                      f"coverage class (M1 validity policy) is the same, or differs while the share of the national "
                      f"population analysed moved by at most {COMPARABLE_COVERAGE_CHANGE_PP:g} percentage points")


def _coverage(d: dict) -> str:
    return d.get("coverage") or V.acute_coverage(d.get("flags"), d.get("analysed_share_of_national_pct"))


def _coverage_changed(d: dict, prev_d: dict) -> bool:
    """Another coverage class and, when both periods have a share, one that moved by more than the tolerance."""
    if _coverage(d) == _coverage(prev_d):
        return False
    share, before = d.get("analysed_share_of_national_pct"), prev_d.get("analysed_share_of_national_pct")
    if share is None or before is None:
        return True
    return round(abs(share - before), 1) > COMPARABLE_COVERAGE_CHANGE_PP  # shares have one decimal


def comparability(a: Analysis, d: dict, prev: Analysis | None, prev_d: dict | None) -> dict:
    """Whether a period can be compared with the previous period of the same situation, and why not."""
    if prev is None:
        return {"previous": None, "areas_common": None, "areas_added": None, "areas_dropped": None,
                "areas_overlap_pct": None, "same_areas": None, "population_change_pct": None, "comparable": False,
                "reasons": ["first_period"]}
    reasons = []
    if a.area_keys is None or prev.area_keys is None:
        common = added = dropped = same = overlap = None
        reasons.append("areas_unknown")
    else:
        common = len(a.area_keys & prev.area_keys)
        added, dropped = len(a.area_keys - prev.area_keys), len(prev.area_keys - a.area_keys)
        union = common + added + dropped
        overlap = round(100 * common / union, 1) if union else 100.0
        same = overlap >= COMPARABLE_AREA_OVERLAP_PCT
        if not same and added:
            reasons.append("areas_added")
        if not same and dropped:
            reasons.append("areas_dropped")
    change = round(100 * (a.analysed - prev.analysed) / prev.analysed, 1) if a.analysed and prev.analysed else None
    if change is None or abs(change) > COMPARABLE_POPULATION_CHANGE_PCT:
        reasons.append("population_changed")
    if _coverage_changed(d, prev_d):
        reasons.append("coverage_changed")
    return {"previous": f"{prev.period_start.isoformat()}/{prev.period_end.isoformat()}", "areas_common": common,
            "areas_added": added, "areas_dropped": dropped, "areas_overlap_pct": overlap, "same_areas": same,
            "population_change_pct": change,
            "comparable": not reasons, "reasons": reasons}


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


# ------------------------------------------------------------------ cross-country view and key findings
# Measures a map or a cross-country comparison may show, one at a time. `breaks` are the lower bounds of map
# classes 2-5 (class 1 is below the first). Published classes where they exist: WHO-UNICEF prevalence thresholds
# (de Onis et al. 2019) for child nutrition, FAO Hunger Map classes for undernourishment (its two lowest merged).
# `worse` says which direction is a deterioration (None: no direction, e.g. a cost in PPP dollars).
MEASURES = [
    {"id": "acute_fi_phase3plus_share", "domain": "acute", "unit": "% of population analysed",
     "breaks": [5, 10, 20, 30], "basis": "hub", "worse": "up"},
    {"id": "acute_fi_phase3plus", "domain": "acute", "unit": "persons",
     "breaks": [100_000, 500_000, 1_000_000, 5_000_000], "basis": "hub", "worse": "up"},
    {"id": "undernourishment_prevalence", "domain": "food_access", "unit": "%",
     "breaks": [5, 15, 25, 35], "basis": "fao_hunger_map", "worse": "up"},
    {"id": "fies_moderate_severe_prevalence", "domain": "food_access", "unit": "%",
     "breaks": [20, 40, 60, 80], "basis": "hub", "worse": "up"},
    {"id": "fies_severe_prevalence", "domain": "food_access", "unit": "%",
     "breaks": [10, 20, 30, 40], "basis": "hub", "worse": "up"},
    {"id": "stunting_prevalence_modelled", "domain": "nutrition", "unit": "%",
     "breaks": [2.5, 10, 20, 30], "basis": "who_unicef", "worse": "up"},
    {"id": "stunting_prevalence", "domain": "nutrition", "unit": "%",
     "breaks": [2.5, 10, 20, 30], "basis": "who_unicef", "worse": "up"},
    {"id": "wasting_prevalence", "domain": "nutrition", "unit": "%",
     "breaks": [2.5, 5, 10, 15], "basis": "who_unicef", "worse": "up"},
    {"id": "overweight_prevalence_modelled", "domain": "nutrition", "unit": "%",
     "breaks": [2.5, 5, 10, 15], "basis": "who_unicef", "worse": "up"},
    {"id": "overweight_prevalence", "domain": "nutrition", "unit": "%",
     "breaks": [2.5, 5, 10, 15], "basis": "who_unicef", "worse": "up"},
    {"id": "healthy_diet_cost_ppp", "domain": "diet_cost", "unit": "PPP$ per person per day",
     "breaks": [3, 3.5, 4, 4.5], "basis": "hub", "worse": None},
    {"id": "healthy_diet_unaffordable_pct", "domain": "diet_cost", "unit": "%",
     "breaks": [20, 40, 60, 80], "basis": "hub", "worse": "up"},
]
MEASURE_IDS = [m["id"] for m in MEASURES]

# WHO-UNICEF prevalence classes (lower bounds of high and very high), for the findings
WHO_CLASSES = {"stunting_prevalence_modelled": (20, 30), "stunting_prevalence": (20, 30),
               "wasting_prevalence": (10, 15), "overweight_prevalence_modelled": (10, 15),
               "overweight_prevalence": (10, 15)}
# Measures followed over time in the findings, with the change that counts as notable
TREND_RULES = {"undernourishment_prevalence": ("pp", 2.0), "fies_moderate_severe_prevalence": ("pp", 2.0),
               "fies_severe_prevalence": ("pp", 2.0), "stunting_prevalence_modelled": ("pp", 2.0),
               "overweight_prevalence_modelled": ("pp", 2.0), "healthy_diet_unaffordable_pct": ("pp", 2.0),
               "healthy_diet_cost_ppp": ("rel", 15.0)}
BENCHMARK_MEASURES = ("undernourishment_prevalence", "fies_moderate_severe_prevalence", "stunting_prevalence_modelled",
                      "healthy_diet_unaffordable_pct")
SURVEY_MEASURES = ("stunting_prevalence", "wasting_prevalence", "overweight_prevalence")
BENCHMARK_PP, PROJECTED_CHANGE_PCT, SURVEY_MAX_AGE_YEARS = 5.0, 10.0, 5
PARTIAL_NATIONAL_PCT = V.FULL_COVERAGE_MIN_PCT
FINDINGS_RULES = (
    "Deterministic rules over the values shown, no model. A CH/IPC figure applies to its reference period only: an "
    "analysis whose period has ended is the latest evidence, not the current situation, and a projection whose "
    "period has ended is an expired projection, never a forecast. Findings: the CH/IPC situation in force, or the "
    "latest broadly covered analysis, with the projection in force once that analysis has ended; a measure above or "
    f"below the comparison group's median by {BENCHMARK_PP:g} points or more; a fall of a prevalence by 2 points or "
    "more against its value about five years earlier, in the same series. Concerns: a projection still in force or "
    f"to come at least {PROJECTED_CHANGE_PCT:g}% above the current Phase 3+ population; a rise of a prevalence by 2 "
    "points or more in the same series; child nutrition in the WHO-UNICEF high or very high class. Limitations: no "
    "CH/IPC assessment in force today; an expired projection; an analysis that covers under "
    f"{PARTIAL_NATIONAL_PCT:g}% of the national population or has later partial updates; a "
    f"survey older than {SURVEY_MAX_AGE_YEARS} years; values FAO reports only as below a threshold; measures with no "
    "value. With no CH/IPC assessment in force, FEWS NET's own current assessment (IPC-compatible, not a CH/IPC "
    "consensus classification) is a finding of its own, and a limitation when its period has ended; its phase and "
    "range are never summed with, compared with or ranked against CH/IPC figures. The cost of a healthy diet is in current PPP dollars: its change is reported, never called a "
    "deterioration. Conflict context (UCDP): events and deaths of lethal organized violence over the last 12 months, "
    "against the 12 months before, as a finding and never a concern, since UCDP does not measure food insecurity; a "
    "limitation when some of those months are UCDP Candidate (preliminary).")


def year_of(p: Point) -> int:
    return _year_of(p)


def _median(xs: list[float]) -> float | None:
    xs = sorted(xs)
    if not xs:
        return None
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def group_medians(latest_by_country: dict[str, dict[str, Point | None]], members: list[str]) -> dict[str, dict]:
    """Median of the members' latest values per benchmark measure, counting only values within five years of the
    newest year any member has for that measure (an old survey does not stand for the present)."""
    out = {}
    for mid in BENCHMARK_MEASURES:
        pts = [latest_by_country.get(c, {}).get(mid) for c in members]
        pts = [p for p in pts if p is not None and p.value is not None]
        if not pts:
            continue
        newest = max(_year_of(p) for p in pts)
        vals = [p.value for p in pts if _year_of(p) >= newest - 5]
        out[mid] = {"median": round(_median(vals), 1), "n": len(vals), "members": len(members)}
    return out


def none_in_force(acute: dict | None) -> bool:
    """No CH/IPC assessment of the usual area applies today: none is on record, or every reference period has ended or is
    still to come. `acute` is the output of acute_fi_situation (None when it is not eligible)."""
    return not acute or acute.get("status") == "none_valid"


def key_findings(*, latest: dict[str, Point | None], earlier: dict[str, Point | None], acute: dict | None,
                 medians: dict[str, dict], today: date, conflict: dict | None = None,
                 fews_net: dict | None = None) -> dict:
    """Structured findings, concerns and limitations for one country. Each item carries a code and its numbers so a
    page words it in its own language; no free text is generated here. `fews_net` is FEWS NET's latest current
    assessment (services.food_security.fews_net_summary): it speaks only when no CH/IPC assessment is in force."""
    items: list[dict] = []

    def add(kind, code, measure=None, ids=(), **params):
        items.append({"kind": kind, "code": code, "measure": measure, "params": params,
                      "observation_ids": [i for i in ids if i]})

    if acute:
        cur, proj = acute.get("current"), acute.get("projected")
        # an analysis whose period has ended is the latest evidence, not the current situation
        add("finding", "acute_current" if V.in_force(cur) else "acute_latest", "acute_fi_phase3plus",
            people=cur["phase3plus"], share=cur["share_phase3plus_pct"], period_start=cur["period_start"],
            period_end=cur["period_end"], system=cur["classification_system"], validity=cur.get("validity"),
            coverage=cur.get("coverage"))
        if proj and V.ended(proj):
            # a projection whose period has ended forecasts nothing: never a concern, and no rise or fall
            add("limitation", "acute_projection_expired", "acute_fi_phase3plus", projected=proj["phase3plus"],
                period_start=proj["period_start"], period_end=proj["period_end"])
        elif proj and cur.get("phase3plus") and proj.get("phase3plus") is not None:
            pct = round(100 * (proj["phase3plus"] - cur["phase3plus"]) / cur["phase3plus"], 1)
            if pct >= PROJECTED_CHANGE_PCT:
                add("concern", "acute_projected_rise", "acute_fi_phase3plus", current=cur["phase3plus"],
                    projected=proj["phase3plus"], pct=pct, period_start=proj["period_start"],
                    period_end=proj["period_end"])
            elif pct <= -PROJECTED_CHANGE_PCT:
                add("finding", "acute_projected_fall", "acute_fi_phase3plus", current=cur["phase3plus"],
                    projected=proj["phase3plus"], pct=pct, period_start=proj["period_start"],
                    period_end=proj["period_end"])
            elif V.in_force(proj) and V.ended(cur):
                # little change, but it is the assessment that applies today: it is said
                add("finding", "acute_projected_similar", "acute_fi_phase3plus", current=cur["phase3plus"],
                    projected=proj["phase3plus"], pct=pct, period_start=proj["period_start"],
                    period_end=proj["period_end"])
        if acute.get("status") == "none_valid":
            add("limitation", "acute_none_valid", "acute_fi_phase3plus", period_end=cur["period_end"],
                upcoming_start=(acute.get("upcoming") or {}).get("period_start"))
        nat = cur.get("analysed_share_of_national_pct")
        if nat is not None and nat < PARTIAL_NATIONAL_PCT:
            add("limitation", "acute_partial_coverage", "acute_fi_phase3plus", analysed_share_of_national_pct=nat)
        if acute.get("later_partial_analyses"):
            add("limitation", "acute_partial_later", "acute_fi_phase3plus", n=len(acute["later_partial_analyses"]))

    if fews_net and none_in_force(acute):
        # FEWS NET's own assessment, in an item of its own: no figure here is set against a CH/IPC one
        rng = fews_net.get("people") or {}
        # without a current phase map the range stands alone: no phase is stated
        add("finding", "fews_net_current" if fews_net["highest_phase"] else "fews_net_range", None, fews_net["observation_ids"], phase=fews_net["highest_phase"],
            period_start=fews_net["period_start"], period_end=fews_net["period_end"], ended=fews_net["ended"],
            month=rng.get("month"), low=rng.get("low"), high=rng.get("high"))
        if fews_net["ended"]:
            add("limitation", "fews_net_ended", None, fews_net["observation_ids"][:1], period_end=fews_net["period_end"])

    # Conflict is context: always a finding, never a concern, since UCDP does not measure food insecurity.
    last = (conflict or {}).get("last12") if (conflict or {}).get("available") else None
    if last:
        prev = conflict.get("prev12")
        ids = conflict.get("observation_ids") or ()
        if not last["events"] and not last["deaths"]:
            add("finding", "conflict_none", None, ids, start=last["start"], end=last["end"])
        else:
            add("finding", "conflict_12m", None, ids, events=last["events"], deaths=last["deaths"],
                deaths_low=last["deaths_low"], deaths_high=last["deaths_high"], start=last["start"],
                end=last["end"], prev_deaths=prev["deaths"] if prev else None,
                change_pct=conflict.get("change_deaths_pct"))
        if last["months_candidate"]:
            add("limitation", "conflict_candidate", None, n=last["months_candidate"])

    for mid, (kind, threshold) in TREND_RULES.items():
        p, e = latest.get(mid), earlier.get(mid)
        if not p or not e or p.value is None or e.value is None:
            continue
        ids = (p.observation_id, e.observation_id)
        common = {"latest": p.value, "latest_period": p.label, "earlier": e.value, "earlier_period": e.label}
        if kind == "rel":
            if e.value and abs(100 * (p.value - e.value) / e.value) >= threshold:
                add("finding", "change", mid, ids, change_pct=round(100 * (p.value - e.value) / e.value, 1), **common)
            continue
        d = round(p.value - e.value, 1)
        if d >= threshold:
            add("concern", "worsening", mid, ids, change_pp=d, **common)
        elif d <= -threshold:
            add("finding", "improving", mid, ids, change_pp=d, **common)

    for mid, (high, very_high) in WHO_CLASSES.items():
        p = latest.get(mid)
        if p and p.value is not None and p.value >= high:
            add("concern", "who_class", mid, (p.observation_id,), value=p.value, period=p.label,
                level="very_high" if p.value >= very_high else "high", threshold=very_high if p.value >= very_high
                else high)

    for mid in BENCHMARK_MEASURES:
        p, m = latest.get(mid), medians.get(mid)
        if not p or p.value is None or not m or m["n"] < 3:
            continue
        d = round(p.value - m["median"], 1)
        if abs(d) >= BENCHMARK_PP:
            add("finding", "above_median" if d > 0 else "below_median", mid, (p.observation_id,), value=p.value,
                period=p.label, median=m["median"], n=m["n"], diff_pp=d)

    for mid in SURVEY_MEASURES:
        p = latest.get(mid)
        if p and p.value is not None and today.year - p.period_end.year > SURVEY_MAX_AGE_YEARS:
            add("limitation", "survey_old", mid, (p.observation_id,), year=p.period_end.year)
    below = [mid for mid, p in latest.items() if p and "below_threshold" in (p.flags or [])]
    if below:
        add("limitation", "below_threshold", None, measures=sorted(below))
    missing = [mid for mid in MEASURE_IDS if mid not in ("acute_fi_phase3plus_share", "acute_fi_phase3plus")
               and not (latest.get(mid) and latest[mid].value is not None)]
    if not acute:
        missing = ["acute_fi_phase3plus"] + missing
    if missing:
        add("limitation", "missing", None, measures=missing)
    order = {"concern": 0, "finding": 1, "limitation": 2}
    items.sort(key=lambda i: order[i["kind"]])
    return {"items": items, "rules": FINDINGS_RULES,
            "counts": {k: sum(1 for i in items if i["kind"] == k) for k in order}}
