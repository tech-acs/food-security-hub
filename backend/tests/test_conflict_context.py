"""M1 conflict context (UCDP): 12-month windows, change, areas, series, findings, and no display of an old load."""
from datetime import date

import pytest

from app.analytics.food_security import key_findings
from app.services.conflict import add_months, summarize


def month_row(events, deaths, *, low=None, high=None, civ=0, candidate=False, top=(), excluded=None, by_type=None):
    return {"events": events, "deaths": deaths, "low": deaths if low is None else low,
            "high": deaths if high is None else high, "civilians": civ, "candidate": candidate,
            "admin1_top": list(top), "excluded": excluded, "release": "26.0.11" if candidate else "26.1",
            "by_type": by_type or {"state_based": {"events": events, "deaths": deaths},
                                   "non_state": {"events": 0, "deaths": 0}, "one_sided": {"events": 0, "deaths": 0}},
            "ids": [f"e{events}", f"d{deaths}"]}


def months(last: date, n: int, row) -> dict:
    return {add_months(last, -i): row(i) for i in range(n)}


def test_windows_change_series_and_areas():
    last = date(2026, 11, 1)
    tig = {"code": "ET01", "name": "Tigray", "events": 1, "deaths": 5}
    amh = {"code": "ET03", "name": "Amhara", "events": 2, "deaths": 3}
    data = months(last, 40, lambda i: month_row(
        2 if i < 12 else 1, 10 if i < 12 else 5, low=8 if i < 12 else 4, high=14 if i < 12 else 6, civ=1,
        candidate=i < 2, top=[tig, amh] if i < 12 else [amh],
        excluded={"Western Sahara": 1} if i == 3 else None))
    out = summarize(data)
    assert out["available"] and out["month"] == last and out["candidate"]
    l12, p12 = out["last12"], out["prev12"]
    assert l12["start"] == date(2025, 12, 1) and l12["end"] == last
    assert (l12["events"], l12["deaths"], l12["deaths_low"], l12["deaths_high"]) == (24, 120, 96, 168)
    assert l12["deaths_civilians"] == 12 and l12["months_candidate"] == 2
    assert l12["by_type"]["state_based"] == {"events": 24, "deaths": 120}
    assert p12["end"] == date(2025, 11, 1) and (p12["events"], p12["deaths"]) == (12, 60)
    assert out["change_deaths_pct"] == 100.0
    assert [a["name"] for a in out["areas"]] == ["Tigray", "Amhara"]  # last 12 months only, by deaths
    assert out["areas"][0] == {"code": "ET01", "name": "Tigray", "events": 12, "deaths": 60}
    assert out["excluded_no_country_area"] == {"Western Sahara": 1}
    assert len(out["series"]) == 36 and out["series"][-1]["month"] == last
    assert out["series"][-1]["candidate"] and not out["series"][-3]["candidate"]
    assert "CC BY 4.0" in out["licence"] and "Sundberg" in out["citation"]


def test_a_missing_month_leaves_its_window_without_a_total():
    last = date(2026, 11, 1)
    data = months(last, 24, lambda i: month_row(1, 1))
    del data[date(2025, 6, 1)]  # in the previous window
    out = summarize(data)
    assert out["last12"]["deaths"] == 12 and out["prev12"] is None and out["change_deaths_pct"] is None
    assert next(p for p in out["series"] if p["month"] == date(2025, 6, 1))["deaths"] is None


def test_zero_is_a_value_and_no_rows_is_unavailable():
    out = summarize(months(date(2026, 11, 1), 24, lambda i: month_row(0, 0)))
    assert out["last12"]["deaths"] == 0 and out["prev12"]["deaths"] == 0 and out["change_deaths_pct"] is None
    assert out["areas"] == []
    assert summarize({}) == {"available": False, "reason": "No UCDP observations acquired for this country"}


def _findings(conflict):
    return key_findings(latest={}, earlier={}, acute=None, medians={}, today=date(2026, 12, 17), conflict=conflict)


def test_conflict_is_a_finding_never_a_concern():
    data = months(date(2026, 11, 1), 24, lambda i: month_row(3 if i < 12 else 1, 30 if i < 12 else 3,
                                                               candidate=i < 2))
    f = _findings(summarize(data))
    items = {i["code"]: i for i in f["items"]}
    c = items["conflict_12m"]
    assert c["kind"] == "finding" and c["params"]["deaths"] == 360 and c["params"]["prev_deaths"] == 36
    assert c["params"]["change_pct"] == 900.0 and c["observation_ids"]
    assert items["conflict_candidate"]["kind"] == "limitation" and items["conflict_candidate"]["params"]["n"] == 2
    assert not any(i["kind"] == "concern" and i["code"].startswith("conflict") for i in f["items"])
    assert "never a concern" in f["rules"]

    none = {i["code"] for i in _findings(summarize(months(date(2026, 11, 1), 24, lambda i: month_row(0, 0))))["items"]}
    assert "conflict_none" in none and "conflict_12m" not in none
    for absent in (None, {"available": False, "reloading": True}):
        assert not any(i["code"].startswith("conflict") for i in _findings(absent)["items"])


@pytest.mark.usefixtures("db")
def test_summary_hides_rows_from_an_earlier_method_version(client):
    from app.db import session_scope
    from app.models import Observation
    from app.services.conflict import conflict_context

    def add(s, month, ind, value, method):
        s.add(Observation(
            record_key=f"t-{ind}-{month}", source_record_id=f"t/{month}/{ind}", dataset_id="ucdp-ged",
            original_provider="UCDP", indicator_id=ind, evidence_type="observation", iso3="ETH",
            geography_level="country", geography_label="ETH", original_value=value, original_unit="events",
            value=value, unit="events", period_start=month, period_end=month, availability="available",
            validation_status="provisional", quality_flags=[], method_version=method,
            attrs={"ucdp_version": "26.1", "deaths_low": value, "deaths_high": value, "deaths_civilians": 0}))

    with session_scope() as s:
        for i in range(24):
            m = add_months(date(2025, 12, 1), -i)
            add(s, m, "conflict_events", 1, "ucdp-ged/1.1.0")
            add(s, m, "conflict_fatalities", 2, "ucdp-ged/1.0.0" if i == 5 else "ucdp-ged/1.1.0")
    with session_scope() as s:
        out = conflict_context(s, "ETH")
    assert out["available"] is False and out["reloading"]
    body = client.get("/api/v1/food-security/ETH/summary").json()
    assert body["conflict"]["available"] is False
    assert not any(i["code"].startswith("conflict") for i in body["findings"]["items"])
