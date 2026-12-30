"""Derived status dimensions. Freshness depends on 'today', so it is computed at read time."""
from datetime import date


def freshness(period_end: date | None, stale_after_days: int | None, expire_after_days: int | None,
              today: date | None = None) -> str:
    """current | stale | expired | unknown | future_dated.

    `future_dated`: the reference period ends after today. For a measured (non-forecast) series that means the
    period basis is not confirmed (for example a year-end stock dated before the year has ended), so it is never
    reported as current.
    """
    if period_end is None or stale_after_days is None:
        return "unknown"
    age = ((today or date.today()) - period_end).days
    if age < 0:
        return "future_dated"
    if expire_after_days is not None and age > expire_after_days:
        return "expired"
    if age > stale_after_days:
        return "stale"
    return "current"


FORECAST_REACH_MONTHS = 7  # the last season of a seasonal outlook ends seven months after its issue month


def indicator_freshness(ind, last_period_end: date | None) -> str:
    """Freshness of an indicator from the end of its newest period. An outlook is as fresh as its issue, not as the
    season it is about, which lies ahead by design."""
    if ind.evidence_type == "forecast" and last_period_end is not None:
        k = last_period_end.year * 12 + last_period_end.month - 1 - FORECAST_REACH_MONTHS
        last_period_end = date(k // 12, k % 12 + 1, 1)
    return freshness(last_period_end, ind.stale_after_days, ind.expire_after_days)


def record_freshness(o, ind) -> str:
    issue = (o.forecast or {}).get("issue")
    return freshness(date.fromisoformat(issue) if issue else o.period_end, ind.stale_after_days, ind.expire_after_days)
