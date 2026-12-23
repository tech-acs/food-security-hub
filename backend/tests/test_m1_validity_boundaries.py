"""M1 validity policy at the edges of a reference period: the day before, the first day, the last day and the day
after, for a current analysis and for a projection (Nigeria's June-August 2026 projection expired on 1 September)."""
from datetime import date

from app.analytics.validity import acute_validity, annotate, in_force

START, END = "2026-06-01", "2026-08-31"


def test_current_analysis_applies_from_its_first_to_its_last_day():
    assert acute_validity("current", START, END, date(2026, 5, 31)) == "upcoming"
    assert acute_validity("current", START, END, date(2026, 6, 1)) == "active"
    assert acute_validity("current", START, END, date(2026, 8, 31)) == "active"
    assert acute_validity("current", START, END, date(2026, 9, 1)) == "historical"


def test_projection_expires_the_day_after_its_period():
    assert acute_validity("projected", START, END, date(2026, 5, 31)) == "upcoming"
    assert acute_validity("projected", START, END, date(2026, 6, 1)) == "active"
    assert acute_validity("projected", START, END, date(2026, 8, 31)) == "active"
    assert acute_validity("projected", START, END, date(2026, 9, 1)) == "expired_projection"


def test_evidence_age_is_reported_but_does_not_decide_applicability():
    a = annotate({"situation": "projected", "period_start": START, "period_end": END, "flags": [],
                  "analysed_share_of_national_pct": 95.0}, date(2026, 12, 23))
    assert a["validity"] == "expired_projection" and not in_force(a)
    assert a["evidence_age_days"] == 114 and a["coverage"] == "full"
    # the day after the period, age 1 and already expired: no grace period from a data-age cutoff
    b = annotate({"situation": "current", "period_start": START, "period_end": END}, date(2026, 9, 1))
    assert b["validity"] == "historical" and b["evidence_age_days"] == 1 and not in_force(b)
