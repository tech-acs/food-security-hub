"""Conflict context for Modules 1 and 6: lethal organized violence recorded by UCDP (dataset `ucdp-ged`), per country.

Context only. UCDP records events of lethal organized violence (state-based, non-state and one-sided) with at least
one death; it does not measure food insecurity and the Hub draws no causal link between the two. A month without
events is a recorded zero (the adapter stores every month for every member State), not a gap.

Windows: the last 12 months stored for the country, and the 12 months before them. A window with a month missing
has no total. Areas: every admin-1 unit with an event over the last 12 months, by deaths. Months stored before adapter
1.2.0 hold their ten units with most deaths only: while the window has one of them, `areas_complete` is false and the
totals are lower bounds.
"""
from collections import defaultdict
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.adapters.ucdp import CITATION_CANDIDATE, CITATION_GED, DOCS, LICENCE, TYPES, UcdpGed
from app.models import Observation

DATASET = "ucdp-ged"
INDICATORS = ("conflict_events", "conflict_fatalities")
WINDOW_MONTHS = 12
SERIES_MONTHS = 36
# Loads whose figures are shown. 1.0.0 stored zeros for 51 member States; 1.1.0 differs from 1.2.0 in the areas only,
# so its months stay on the page while the scheduler reloads them.
SHOWN_VERSIONS = ("ucdp-ged/1.1.0", UcdpGed.method_version)

METHOD = ("UCDP events of lethal organized violence per country and month (date_end in the month); deaths are "
          "UCDP's best estimates, with the low and high estimates summed alongside. The last 12 months stored are "
          "compared with the 12 months before. Months from UCDP Candidate are preliminary (flag candidate). Events in "
          "Western Sahara and in undetermined areas (Halaib triangle, Bir Tawil, Ilemi area) are counted in no "
          "country. Context only: not a measure of food insecurity, and no causal link is drawn.")


def add_months(d: date, n: int) -> date:
    m = d.year * 12 + d.month - 1 + n
    return date(m // 12, m % 12 + 1, 1)


def _window(by_month: dict[date, dict], end: date, months: int) -> dict | None:
    """Totals over `months` months ending with `end`, or None when one of them is not stored."""
    keys = [add_months(end, -i) for i in range(months - 1, -1, -1)]
    if any(k not in by_month or by_month[k].get("events") is None or by_month[k].get("deaths") is None
           for k in keys):
        return None
    rows = [by_month[k] for k in keys]
    by_type = {t: {"events": 0, "deaths": 0} for t in TYPES.values()}
    for r in rows:
        for t, v in (r.get("by_type") or {}).items():
            if t in by_type:
                by_type[t]["events"] += v.get("events") or 0
                by_type[t]["deaths"] += v.get("deaths") or 0
    return {"start": keys[0], "end": keys[-1],
            "events": sum(r["events"] for r in rows), "deaths": sum(r["deaths"] for r in rows),
            "deaths_low": sum(r["deaths"] if r.get("low") is None else r["low"] for r in rows),
            "deaths_high": sum(r["deaths"] if r.get("high") is None else r["high"] for r in rows),
            "deaths_civilians": sum(r.get("civilians") or 0 for r in rows), "by_type": by_type,
            "months_candidate": sum(1 for r in rows if r.get("candidate")),
            "events_country_level": sum(r.get("country_level") or 0 for r in rows),
            "events_not_clear": sum(r.get("not_clear") or 0 for r in rows)}


def summarize(by_month: dict[date, dict]) -> dict:
    """Pure part: from {month: {events, deaths, low, high, civilians, by_type, admin1, admin1_complete, candidate,
    ...}} to the conflict block of the M1 summary."""
    if not by_month:
        return {"available": False, "reason": "No UCDP observations acquired for this country"}
    latest = max(by_month)
    last = _window(by_month, latest, WINDOW_MONTHS)
    prev = _window(by_month, add_months(latest, -WINDOW_MONTHS), WINDOW_MONTHS)
    change = None
    if last and prev and prev["deaths"]:
        change = round(100 * (last["deaths"] - prev["deaths"]) / prev["deaths"], 1)
    areas: dict[str, dict] = defaultdict(lambda: {"events": 0, "deaths": 0})
    excluded: dict[str, int] = defaultdict(int)
    complete = True
    for i in range(WINDOW_MONTHS):
        r = by_month.get(add_months(latest, -i)) or {}
        complete = complete and bool(r.get("admin1_complete"))
        for a in r.get("admin1") or []:
            u = areas[a.get("code") or a.get("name")]
            u["name"] = a.get("name")
            u["events"] += a.get("events") or 0
            u["deaths"] += a.get("deaths") or 0
        for area, n in (r.get("excluded") or {}).items():
            excluded[area] += n
    ranked = sorted(({"code": k, **v} for k, v in areas.items() if v["events"] or v["deaths"]),
                    key=lambda a: (-a["deaths"], -a["events"], a["name"] or ""))
    series = []
    for i in range(SERIES_MONTHS - 1, -1, -1):
        m = add_months(latest, -i)
        r = by_month.get(m)
        series.append({"month": m, "events": r.get("events") if r else None,
                       "deaths": r.get("deaths") if r else None, "deaths_low": r.get("low") if r else None,
                       "deaths_high": r.get("high") if r else None, "candidate": bool(r and r.get("candidate"))})
    first = min(by_month)
    latest_row = by_month[latest]
    return {"available": True, "dataset": DATASET, "month": latest, "first_month": first,
            "candidate": bool(latest_row.get("candidate")), "release": latest_row.get("release"),
            "last12": last, "prev12": prev, "change_deaths_pct": change, "areas": ranked,
            "areas_complete": complete,
            "excluded_no_country_area": dict(excluded) or None, "series": series,
            "observation_ids": [i for i in latest_row.get("ids", []) if i],
            "source": "UCDP Georeferenced Event Dataset and UCDP Candidate (Uppsala Conflict Data Program)",
            "citation": CITATION_GED + " " + CITATION_CANDIDATE, "licence": LICENCE, "docs": DOCS,
            "method": METHOD}


def conflict_context(s: Session, iso3: str) -> dict:
    """The country's UCDP months, last 12 against the 12 before, a 36-month series and the areas with most deaths.
    Restricted rows are never read. While any of the country's rows comes from a load that is not shown
    (SHOWN_VERSIONS), nothing is: the first load (ucdp-ged/1.0.0, 2026-12-16) stored zeros for 51 member States, and
    the scheduler replaces it chunk by chunk."""
    base = (Observation.dataset_id == DATASET, Observation.iso3 == iso3, Observation.restricted.is_(False),
            Observation.availability == "available")
    if s.scalar(select(Observation.id).where(*base, Observation.method_version.not_in(SHOWN_VERSIONS))
                .limit(1)) is not None:
        return {"available": False, "reloading": True, "method_version": UcdpGed.method_version,
                "reason": "UCDP data for this country is being reloaded (an earlier load was incomplete)"}
    newest = s.scalar(select(func.max(Observation.period_start)).where(
        *base, Observation.indicator_id == "conflict_events"))
    if newest is None:
        return summarize({})
    start = add_months(newest, -(max(SERIES_MONTHS, 2 * WINDOW_MONTHS) - 1))
    first = s.scalar(select(func.min(Observation.period_start)).where(
        *base, Observation.indicator_id == "conflict_events"))
    rows = s.execute(select(Observation.id, Observation.indicator_id, Observation.period_start, Observation.value,
                            Observation.quality_flags, Observation.attrs).where(
        *base, Observation.indicator_id.in_(INDICATORS), Observation.period_start.between(start, newest))).all()
    by_month: dict[date, dict] = {}
    for oid, ind, month, value, flags, attrs in rows:
        a = attrs or {}
        r = by_month.setdefault(month, {"ids": []})
        r["ids"].append(str(oid))
        r["candidate"] = r.get("candidate", False) or "candidate" in (flags or [])
        r["release"] = a.get("ucdp_version")
        if ind == "conflict_events":
            r["events"] = int(value) if value is not None else None
            r["not_clear"] = a.get("events_not_clear")
            r["country_level"] = a.get("events_country_level_location")
        else:
            r["deaths"] = int(value) if value is not None else None
            r["low"], r["high"] = a.get("deaths_low"), a.get("deaths_high")
            r["civilians"] = a.get("deaths_civilians")
        r["by_type"] = a.get("by_type") or r.get("by_type")
        r["admin1_complete"] = a.get("admin1_units") is not None
        r["admin1"] = a["admin1_units"] if r["admin1_complete"] else a.get("admin1_top")
        r["excluded"] = a.get("excluded_no_country_area") or r.get("excluded")
    out = summarize(by_month)
    if out["available"] and first:
        out["first_month"] = first
    return out
