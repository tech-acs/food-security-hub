"""M1 conflict context (UCDP): 12-month windows, change, areas, series, findings, and no display of an old load."""
from datetime import date

import pytest

from app.analytics.food_security import key_findings
from app.services.conflict import add_months, summarize


def month_row(events, deaths, *, low=None, high=None, civ=0, candidate=False, top=(), excluded=None, by_type=None):
    return {"events": events, "deaths": deaths, "low": deaths if low is None else low,
            "high": deaths if high is None else high, "civilians": civ, "candidate": candidate,
            "admin1": list(top), "admin1_complete": True, "excluded": excluded, "release": "26.0.11" if candidate else "26.1",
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
    assert out["areas_complete"]
    assert out["excluded_no_country_area"] == {"Western Sahara": 1}
    assert len(out["series"]) == 36 and out["series"][-1]["month"] == last
    assert out["series"][-1]["candidate"] and not out["series"][-3]["candidate"]
    assert "CC BY 4.0" in out["licence"] and "Sundberg" in out["citation"]



def test_every_area_is_given_and_an_old_month_makes_the_totals_lower_bounds():
    last = date(2026, 11, 1)
    units = [{"code": f"NG{k:02d}", "name": f"State {k:02d}", "events": 1, "deaths": 30 - k} for k in range(25)]
    data = months(last, 24, lambda i: month_row(25, 450, top=units))
    out = summarize(data)
    assert len(out["areas"]) == 25 and out["areas_complete"]
    assert sum(a["deaths"] for a in out["areas"]) == out["last12"]["deaths"]  # nothing is left out of the sum
    data[add_months(last, -12)]["admin1_complete"] = False  # before the window: no effect
    assert summarize(data)["areas_complete"]
    data[add_months(last, -11)]["admin1_complete"] = False  # the window's first month, from adapter 1.1.0
    assert summarize(data)["areas_complete"] is False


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


def test_summary_hides_rows_from_an_earlier_method_version_then_shows_the_reload(db, client, monkeypatch):
    """Through the real pipeline: rows from method 1.0.0 are not shown; after the reload they are."""
    from app.adapters import ucdp
    from app.adapters.ucdp import UcdpGed
    from app.config import get_settings
    from app.pipeline.runner import run_ingestion
    from tests.test_ucdp import GED_2024, FakeUcdp

    monkeypatch.setattr(get_settings(), "ucdp_token", "test-token")
    monkeypatch.setattr(ucdp, "FIRST_YEAR", 2024)
    monkeypatch.setattr(ucdp, "MIN_COUNTRIES_WITH_EVENTS", {"ged": 1, "candidate": 1})
    monkeypatch.setattr(ucdp, "fetch", FakeUcdp({"26.1": GED_2024}))
    old = UcdpGed(today=date(2026, 12, 16), stored={})
    monkeypatch.setattr(old, "method_version", "ucdp-ged/1.0.0")
    assert run_ingestion("ucdp-ged", "AFRICA", adapter=old)["status"] == "succeeded"
    body = client.get("/api/v1/food-security/ETH/summary").json()
    assert body["conflict"]["available"] is False and body["conflict"]["reloading"]
    assert not any(i["code"].startswith("conflict") for i in body["findings"]["items"])

    assert run_ingestion("ucdp-ged", "AFRICA", adapter=UcdpGed(today=date(2026, 12, 16)))["status"] == "succeeded"
    c = client.get("/api/v1/food-security/ETH/summary").json()["conflict"]
    assert c["available"] and c["month"] == "2025-12-01" and len(c["series"]) == 36
    assert c["prev12"]["deaths"] == 16 and c["prev12"]["events"] == 3  # March 2024 (GED_2024 fixture)
    assert c["last12"]["deaths"] == 0 and c["change_deaths_pct"] == -100.0
    assert c["prev12"]["by_type"]["one_sided"] == {"events": 1, "deaths": 2}


def test_figures_of_1_1_0_stay_while_every_area_is_loaded(db, client, monkeypatch):
    """1.2.0 adds areas to the same counts: nothing disappears from the page during that reload."""
    from sqlalchemy import select

    from app.adapters import ucdp
    from app.adapters.ucdp import UcdpGed
    from app.config import get_settings
    from app.db import session_scope
    from app.models import Observation
    from app.pipeline.runner import run_ingestion
    from tests.test_ucdp import GED_2024, FakeUcdp

    monkeypatch.setattr(get_settings(), "ucdp_token", "test-token")
    monkeypatch.setattr(ucdp, "FIRST_YEAR", 2024)
    monkeypatch.setattr(ucdp, "MIN_COUNTRIES_WITH_EVENTS", {"ged": 1, "candidate": 1})
    monkeypatch.setattr(ucdp, "fetch", FakeUcdp({"26.1": GED_2024}))
    assert run_ingestion("ucdp-ged", "AFRICA", adapter=UcdpGed(today=date(2026, 12, 16)))["status"] == "succeeded"
    with session_scope() as s:  # the rows as adapter 1.1.0 stored them
        for o in s.scalars(select(Observation).where(Observation.dataset_id == "ucdp-ged")):
            a = dict(o.attrs)
            a["admin1_top"] = a.pop("admin1_units")[:10]
            o.attrs, o.method_version = a, "ucdp-ged/1.1.0"
    url = "/api/v1/food-security/ETH/summary"
    c = client.get(url).json()["conflict"]
    assert c["available"] and c["prev12"]["deaths"] == 16 and c["areas_complete"] is False

    assert run_ingestion("ucdp-ged", "AFRICA", adapter=UcdpGed(today=date(2026, 12, 16)))["status"] == "succeeded"
    c = client.get(url).json()["conflict"]
    assert c["available"] and c["prev12"]["deaths"] == 16 and c["areas_complete"]


def test_reload_that_changes_values_is_shown_and_old_labels_are_repaired(db, client, monkeypatch):
    """The production case of 2026-12-18: the 1.0.0 load stored zeros, the 1.1.0 reload revised them to real
    counts. The revised rows take method 1.1.0, so the country is shown; and the migration 0016 repair relabels rows
    the earlier pipeline left on 1.0.0."""
    from sqlalchemy import select

    from app.adapters import ucdp
    from app.adapters.ucdp import UcdpGed
    from app.config import get_settings
    from app.db import session_scope
    from app.models import Observation
    from app.pipeline.runner import REVISED_FLAG, relabel_revised_rows, run_ingestion
    from tests.test_ucdp import GED_2024, FakeUcdp

    monkeypatch.setattr(get_settings(), "ucdp_token", "test-token")
    monkeypatch.setattr(ucdp, "FIRST_YEAR", 2024)
    monkeypatch.setattr(ucdp, "MIN_COUNTRIES_WITH_EVENTS", {"ged": 0, "candidate": 0})
    monkeypatch.setattr(ucdp, "fetch", FakeUcdp({"26.1": []}))  # the faulty first load: zeros everywhere
    old = UcdpGed(today=date(2026, 12, 16), stored={})
    monkeypatch.setattr(old, "method_version", "ucdp-ged/1.0.0")
    assert run_ingestion("ucdp-ged", "AFRICA", adapter=old)["status"] == "succeeded"

    monkeypatch.setattr(ucdp, "fetch", FakeUcdp({"26.1": GED_2024}))
    r = run_ingestion("ucdp-ged", "AFRICA", adapter=UcdpGed(today=date(2026, 12, 16)))
    assert r["status"] == "succeeded" and r["stats"]["revised"] > 0
    c = client.get("/api/v1/food-security/ETH/summary").json()["conflict"]
    assert c["available"] and c["prev12"]["deaths"] == 16

    with session_scope() as s:  # put back the labels the earlier pipeline left
        revised = [o for o in s.scalars(select(Observation).where(Observation.dataset_id == "ucdp-ged"))
                   if REVISED_FLAG in (o.quality_flags or [])]
        assert revised
        for o in revised:
            o.method_version = "ucdp-ged/1.0.0"
    assert client.get("/api/v1/food-security/ETH/summary").json()["conflict"].get("reloading")
    with session_scope() as s:
        assert relabel_revised_rows(s, ["ucdp-ged", "fsnwg-cadre-harmonise"]) == len(revised)
    c = client.get("/api/v1/food-security/ETH/summary").json()["conflict"]
    assert c["available"] and c["prev12"]["deaths"] == 16
