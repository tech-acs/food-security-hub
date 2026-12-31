"""One validity policy for every M1 component: the map, comparisons, the executive summary, findings, products and
exports all read it from here (and pages from the overview's `validity_policy`), so no two parts of the Hub can
call the same figure current and stale.

Acute food insecurity (CH/IPC) is applicable for its published reference period, nothing else: an analysis whose
period has ended is historical however recent its publication, and a projection whose period has ended is an
expired projection, never a forecast. How long ago the period ended (evidence age) is reported beside it, but it
does not decide applicability. Three attributes are kept apart for every assessment:
- assessment type: current analysis or projection;
- temporal validity: active (today within the period), upcoming (the period has not started), historical (a current
  analysis whose period has ended) or expired projection (a projection whose period has ended);
- geographic coverage: full (the source does not flag it partial and it covers at least FULL_COVERAGE_MIN_PCT of
  the national population of its own year, see app.analytics.food_security.population_for), partial (flagged partial by the source, or under that share) or unknown (no national
  population to compare with).
Comparisons across countries (rankings, medians) use broad-coverage assessments (code "full") only, unless a page offers and the
reader turns on the inclusion of partial ones; a median never includes them.
Between two periods of a country, another coverage class alone is not a change of coverage: the share must also have
moved by more than a tolerance (app.analytics.food_security.COMPARABLE_COVERAGE_CHANGE_PP).

Other M1 measures (survey, modelled and FAO series) keep their indicator's own freshness: stale after
`stale_after_days` and expired after `expire_after_days` from the end of the period, as the indicator registry
states (see app.services.status.freshness).
"""
from datetime import date

# 1.1.0: "in force" means the period is running; upcoming is separate
# 1.2.0: coverage is judged against the national population of the analysis's own year, not the latest on record;
# two periods differ in coverage only when the class differs and the share moved by more than 5 percentage points
POLICY_VERSION = "m1-validity/1.2.0"
FULL_COVERAGE_MIN_PCT = 80.0

ASSESSMENT_TYPES = {"current": "current_analysis", "projected": "projection"}
VALIDITY = ("active", "upcoming", "historical", "expired_projection")
COVERAGE = ("full", "partial", "unknown")
PARTIAL_FLAG = "partial_area_coverage"


def _d(x) -> date:
    return x if isinstance(x, date) else date.fromisoformat(str(x)[:10])


def acute_validity(situation: str, start, end, today: date) -> str:
    start, end = _d(start), _d(end)
    if today < start:
        return "upcoming"
    if today <= end:
        return "active"
    return "expired_projection" if situation == "projected" else "historical"


def acute_coverage(flags, analysed_share_of_national_pct: float | None) -> str:
    if PARTIAL_FLAG in (flags or []):
        return "partial"
    if analysed_share_of_national_pct is None:
        return "unknown"
    return "full" if analysed_share_of_national_pct >= FULL_COVERAGE_MIN_PCT else "partial"


def evidence_age_days(end, today: date) -> int:
    """Days since the reference period ended (0 while it runs or has not started)."""
    return max(0, (today - _d(end)).days)


def annotate(a: dict, today: date) -> dict:
    """An assessment as products output it (Analysis.out), with its type, validity, coverage and evidence age."""
    a["assessment_type"] = ASSESSMENT_TYPES.get(a["situation"], a["situation"])
    a["validity"] = acute_validity(a["situation"], a["period_start"], a["period_end"], today)
    a["coverage"] = acute_coverage(a.get("flags"), a.get("analysed_share_of_national_pct"))
    a["evidence_age_days"] = evidence_age_days(a["period_end"], today)
    return a


def in_force(a: dict) -> bool:
    """Its reference period is running. An upcoming assessment is not in force: it is never carried into the months
    before its period starts, nor an ended one into the months after."""
    return a.get("validity") == "active"


def ended(a: dict) -> bool:
    return a.get("validity") in ("historical", "expired_projection")


POLICY = {
    "version": POLICY_VERSION,
    "acute": {
        "applicability": "reference_period",
        "assessment_types": list(ASSESSMENT_TYPES.values()),
        "validity": list(VALIDITY),
        "coverage": list(COVERAGE),
        "full_coverage_min_pct": FULL_COVERAGE_MIN_PCT,
        "national_population": "of the year in which the middle of the reference period falls; else the nearest year "
                               "held, the earlier one on a tie",
        "coverage_change": "between two periods: the class differs and the share of the national population moved by "
                           "more than 5 percentage points; the class alone when either period has no share",
        "partial_flag": PARTIAL_FLAG,
        "benchmark": "broad coverage only by default; partial on request; medians never include partial or unknown",
        "evidence_age": "days since the reference period ended; reported, never used to decide applicability",
    },
    "measures": {
        "applicability": "indicator_freshness",
        "rule": "stale after the indicator's stale_after_days, expired after its expire_after_days, counted from "
                "the end of the period",
    },
}
