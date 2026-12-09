"""Derived status dimensions. Freshness depends on 'today', so it is computed at read time."""
from datetime import date


def freshness(period_end: date | None, stale_after_days: int | None, expire_after_days: int | None,
              today: date | None = None) -> str:
    if period_end is None or stale_after_days is None:
        return "unknown"
    age = ((today or date.today()) - period_end).days
    if expire_after_days is not None and age > expire_after_days:
        return "expired"
    if age > stale_after_days:
        return "stale"
    return "current"
