"""UCDP GED + Candidate: member-State codes, paging, releases, UN boundary exclusions, candidate -> final, errors."""
import json
from datetime import date
from urllib.parse import parse_qs, urlparse

import pytest
from sqlalchemy import select

from app.adapters import ucdp
from app.adapters.http import AcquisitionError, Fetched
from app.adapters.ucdp import GW, ISO3_OF, UcdpGed
from app.config import get_settings
from app.db import session_scope
from app.models import IngestionRun, Observation, ObservationRevision, QuarantineItem
from app.pipeline.runner import run_ingestion
from app.registry.countries import COUNTRIES


def ev(i, end, lat, lon, cid, best=1, kind=1, where=1, low=None, high=None, civ=0, status="Clear", start=None):
    return {"id": i, "date_start": start or end, "date_end": end, "date_prec": 1, "where_prec": where,
            "latitude": lat, "longitude": lon, "country_id": cid, "type_of_violence": kind, "best": best,
            "low": low if low is not None else best, "high": high if high is not None else best,
            "deaths_civilians": civ, "code_status": status, "relid": f"r{i}"}


class FakeUcdp:
    """The API as documented: version in the path, Country / StartDate / EndDate (on date_end), paging."""

    def __init__(self, releases: dict[str, list[dict]], html: bool = False, list_cap: int | None = None):
        # list_cap: honour only the first codes of a comma-separated Country list (what the first production load
        # of 2026-12-16 looked like: events for 3 member States, zeros stored for the others)
        self.releases, self.html, self.list_cap, self.calls = releases, html, list_cap, []

    def __call__(self, url, params=None, headers=None, use_cache=True, **_):
        self.calls.append((url, dict(params or {}), dict(headers or {})))
        if self.html:
            return Fetched(url, b"<html>Maintenance in progress</html>", 200, {})
        version = urlparse(url).path.rsplit("/", 1)[-1]
        if version not in self.releases:
            raise AcquisitionError("HTTP 404", status=404)
        p = params or {}
        rows = self.releases[version]
        if "Country" in p:
            codes = [int(c) for c in str(p["Country"]).split(",")]
            codes = set(codes[:self.list_cap] if self.list_cap else codes)
            rows = [r for r in rows if r["country_id"] in codes]
        if "StartDate" in p:
            rows = [r for r in rows if p["StartDate"] <= r["date_end"] <= p["EndDate"]]
        size, page = int(p.get("pagesize", 100)), int(p.get("page", 0))
        pages = -(-len(rows) // size)
        body = {"TotalCount": len(rows), "TotalPages": pages, "Result": rows[page * size:(page + 1) * size]}
        return Fetched(url, json.dumps(body).encode(), 200, {})


@pytest.fixture()
def api(monkeypatch):
    monkeypatch.setattr(get_settings(), "ucdp_token", "test-token")
    monkeypatch.setattr(ucdp, "FIRST_YEAR", 2024)
    monkeypatch.setattr(ucdp, "PAGE_SIZE", 2)  # force several pages
    # the fixtures hold a few countries' events; the plausibility check has its own test
    monkeypatch.setattr(ucdp, "MIN_COUNTRIES_WITH_EVENTS", {"ged": 1, "candidate": 1})

    def install(releases, **kw):
        fake = FakeUcdp(releases, **kw)
        monkeypatch.setattr(ucdp, "fetch", fake)
        return fake
    return install


def obs(iso3, month: str, ind="conflict_events"):
    y, m = map(int, month.split("-"))
    with session_scope() as s:
        o = s.scalar(select(Observation).where(Observation.dataset_id == "ucdp-ged", Observation.iso3 == iso3,
                                               Observation.indicator_id == ind,
                                               Observation.period_start == date(y, m, 1)))
        return None if o is None else {"value": o.value, "flags": list(o.quality_flags or []), "attrs": o.attrs,
                                       "status": o.validation_status, "id": o.id}


def test_gw_codes_cover_the_54_member_states_once():
    assert len(GW) == 54 and set(GW) == {c[0] for c in COUNTRIES} and len(ISO3_OF) == 54
    assert GW["MAR"] == 600 and GW["SDN"] == 625 and GW["SSD"] == 626 and GW["ETH"] == 530
    assert "ESH" not in GW


GED_2024 = [
    ev(1, "2024-03-05", 13.5, 39.5, 530, best=10, low=8, high=14, civ=3),           # Tigray (ETH)
    ev(2, "2024-03-20", 9.0, 38.75, 530, best=2, kind=3, civ=2),                     # Addis Ababa, one-sided
    ev(3, "2024-03-09", 9.0, 40.0, 530, best=4, where=6),                            # country-level location
    ev(4, "2024-05-01", 27.15, -13.2, 600, best=3),                                  # Laayoune: Western Sahara
    ev(5, "2024-05-02", 34.0, -6.85, 600, best=1),                                   # Rabat (MAR)
    ev(6, "2024-07-11", 22.22, 36.64, 651, best=2),                                  # Halaib: undetermined
    ev(7, "2024-07-12", 4.7, 35.0, 501, best=5),                                     # Ilemi: undetermined
    ev(8, "2025-12-30", 2.05, 45.32, 520, best=6, kind=2),                           # Mogadishu
    ev(9, "2024-01-01", 48.0, 2.3, 220, best=1),                                     # not a member State
]


def test_first_load_takes_ged_in_chunks_and_applies_un_boundaries(db, api):
    fake = api({"26.1": GED_2024})
    a = UcdpGed(today=date(2026, 12, 16), stored={})
    r = run_ingestion("ucdp-ged", "AFRICA", adapter=a)
    assert r["status"] == "succeeded", r
    # token travels as the header; one request series per member State, never a list of codes
    url, params, headers = fake.calls[-1]
    assert headers["x-ucdp-access-token"] == "test-token" and url.endswith("/gedevents/26.1")
    asked = {c[1]["Country"] for c in fake.calls if "Country" in c[1]}
    assert asked == {str(c) for c in ISO3_OF} and "220" not in asked
    assert params["StartDate"] == "2024-01-01" and params["EndDate"] == "2025-12-31"
    assert r["stats"]["inserted"] == 54 * 24 * 2  # every member State, every month, both indicators

    eth = obs("ETH", "2024-03")
    assert eth["value"] == 3 and obs("ETH", "2024-03", "conflict_fatalities")["value"] == 16
    assert eth["flags"] == [] and eth["attrs"]["release_kind"] == "ged" and eth["attrs"]["ucdp_version"] == "26.1"
    assert eth["attrs"]["deaths_low"] == 14 and eth["attrs"]["deaths_high"] == 20
    assert eth["attrs"]["deaths_civilians"] == 5 and eth["attrs"]["by_type"]["one_sided"] == {"events": 1, "deaths": 2}
    assert eth["attrs"]["events_country_level_location"] == 1
    top = eth["attrs"]["admin1_units"]
    assert [u["events"] for u in top] == [1, 1] and top[0]["deaths"] == 10  # ranked by deaths; country-level out
    assert obs("ETH", "2024-04")["value"] == 0  # a month without events is a recorded zero

    # Western Sahara is never Morocco; undetermined areas belong to no country
    assert obs("MAR", "2024-05")["value"] == 1
    assert obs("MAR", "2024-05")["attrs"]["excluded_no_country_area"] == {"Western Sahara": 1}
    assert obs("EGY", "2024-07")["value"] == 0 and obs("KEN", "2024-07")["value"] == 0
    assert obs("SOM", "2025-12", "conflict_fatalities")["value"] == 6
    with session_scope() as s:
        rules = {q.row_ref: q.payload for q in s.scalars(select(QuarantineItem).where(
            QuarantineItem.rule == "excluded_no_country_area"))}
        assert set(rules) == {"Western Sahara", "Halaib triangle (undetermined)", "Ilemi area (undetermined)"}
        assert rules["Western Sahara"]["coded_to"] == {"MAR": 1}
        assert s.scalar(select(Observation).where(Observation.iso3 == "ESH")) is None


def test_candidate_months_then_yearly_release_revises_in_place(db, api):
    q3 = [ev(20, "2026-02-10", 13.5, 39.5, 530, best=4, status="Check deaths"),
          ev(21, "2026-09-30", 9.0, 38.75, 530, best=1, start="2026-09-29")]
    oct_ = [ev(21, "2026-10-01", 9.0, 38.75, 530, best=2, start="2026-09-29"),  # same event, later release
            ev(22, "2026-10-15", 12.6, 37.5, 530, best=3)]
    fake = api({"26.1": GED_2024, "26.01.26.09": q3, "26.0.10": oct_})
    a = UcdpGed(today=date(2026, 12, 16), stored={2024: "26.1", 2025: "26.1"})
    r = run_ingestion("ucdp-ged", "AFRICA", adapter=a)
    assert r["status"] == "succeeded", r
    versions = [c[0].rsplit("/", 1)[-1] for c in fake.calls]
    assert "26.01.26.12" not in versions  # December is not over: no full-year release asked for
    assert {"26.01.26.09", "26.0.10", "26.0.11"} <= set(versions)  # 26.0.11 is missing: stop there
    assert r["stats"]["inserted"] == 54 * 10 * 2  # January-October 2026
    feb, sep, oct_eth = obs("ETH", "2026-02"), obs("ETH", "2026-09"), obs("ETH", "2026-10")
    assert feb["flags"] == ["candidate"] and feb["attrs"]["release_kind"] == "candidate"
    assert feb["attrs"]["events_not_clear"] == 1
    assert sep["value"] == 0 and oct_eth["value"] == 2  # event 21 counted once, in its latest date_end month
    assert obs("ETH", "2026-11") is None  # not released yet: no row, not a zero

    # The yearly release covering 2026 arrives: February unchanged (metadata refreshed), October revised
    final_2026 = [ev(20, "2026-02-10", 13.5, 39.5, 530, best=4), ev(22, "2026-10-15", 12.6, 37.5, 530, best=3)]
    api({"27.1": GED_2024 + final_2026})
    b = UcdpGed(today=date(2027, 2, 10), stored={2024: "27.1", 2025: "27.1"})
    r2 = run_ingestion("ucdp-ged", "AFRICA", adapter=b)
    assert r2["status"] == "succeeded", r2
    assert r2["stats"]["metadata_refreshed"] > 0 and r2["stats"]["revised"] >= 1
    feb2, oct2 = obs("ETH", "2026-02"), obs("ETH", "2026-10")
    assert feb2["value"] == 1 and feb2["flags"] == [] and feb2["attrs"]["ucdp_version"] == "27.1"
    assert oct2["value"] == 1 and "revised_by_provider" in oct2["flags"] and "candidate" not in oct2["flags"]
    assert obs("ETH", "2026-11")["value"] == 0  # the yearly release covers the whole year
    with session_scope() as s:
        assert s.scalar(select(ObservationRevision).where(ObservationRevision.observation_id == oct2["id"]))


def test_chunks_and_more_to_load(api):
    api({"26.1": []})
    assert UcdpGed(today=date(2026, 12, 16), stored={}).more_to_load()
    assert not UcdpGed(today=date(2026, 12, 16), stored={2024: "26.1", 2025: "26.1"}).more_to_load()
    assert UcdpGed(today=date(2026, 12, 16), stored={2024: "25.1", 2025: "26.1"}).missing_years("26.1", 2025) == [2024]


def test_missing_token_and_maintenance_page_fail_with_a_next_step(db, api, monkeypatch):
    api({"26.1": []}, html=True)
    r = run_ingestion("ucdp-ged", "AFRICA", adapter=UcdpGed(today=date(2026, 12, 16), stored={}))
    assert r["status"] == "failed" and "maintenance" in r["error"] and "apidocs" in r["next_step"]
    monkeypatch.setattr(get_settings(), "ucdp_token", "")
    r = run_ingestion("ucdp-ged", "AFRICA", adapter=UcdpGed(today=date(2026, 12, 16), stored={}))
    assert r["status"] == "failed" and "FSH_UCDP_TOKEN" in r["error"] + r["next_step"]
    with session_scope() as s:
        assert s.scalar(select(IngestionRun.status).where(IngestionRun.id == r["run_id"])) == "failed"


def test_per_country_requests_survive_an_api_that_honours_only_the_start_of_a_code_list(db, api):
    """The first production load listed the 54 codes in one request and got three countries' events."""
    api({"26.1": GED_2024}, list_cap=7)
    r = run_ingestion("ucdp-ged", "AFRICA", adapter=UcdpGed(today=date(2026, 12, 16), stored={}))
    assert r["status"] == "succeeded", r
    assert obs("ETH", "2024-03")["value"] == 3 and obs("SOM", "2025-12", "conflict_fatalities")["value"] == 6


def test_a_bundle_with_events_in_too_few_member_states_is_refused(db, api, monkeypatch):
    monkeypatch.setattr(ucdp, "MIN_COUNTRIES_WITH_EVENTS", {"ged": 15, "candidate": 8})
    api({"26.1": GED_2024})  # events in 4 member States
    r = run_ingestion("ucdp-ged", "AFRICA", adapter=UcdpGed(today=date(2026, 12, 16), stored={}))
    assert r["status"] == "failed" and "implausible" in r["error"] and "retry later" in r["next_step"]
    assert obs("ETH", "2024-03") is None  # nothing stored, not even zeros
    many = [ev(100 + i, "2024-06-01", 0.0, 0.0, code) for i, code in enumerate(sorted(ISO3_OF)[:15])]
    api({"26.1": many})
    r = run_ingestion("ucdp-ged", "AFRICA", adapter=UcdpGed(today=date(2026, 12, 16), stored={}))
    assert r["status"] == "succeeded", r


def test_years_stored_by_an_earlier_method_version_are_reloaded(db, api, monkeypatch):
    api({"26.1": GED_2024})
    old = UcdpGed(today=date(2026, 12, 16), stored={})
    monkeypatch.setattr(old, "method_version", "ucdp-ged/1.0.0")
    assert run_ingestion("ucdp-ged", "AFRICA", adapter=old)["status"] == "succeeded"
    fresh = UcdpGed(today=date(2026, 12, 16))  # reads the stored state from the database
    assert fresh.stored_years() == {} and fresh.missing_years("26.1", 2025) == [2024, 2025]
    assert run_ingestion("ucdp-ged", "AFRICA", adapter=fresh)["status"] == "succeeded"
    assert UcdpGed(today=date(2026, 12, 16)).stored_years() == {2024: "26.1", 2025: "26.1"}
    with session_scope() as s:
        assert set(s.scalars(select(Observation.method_version).where(
            Observation.dataset_id == "ucdp-ged"))) == {"ucdp-ged/1.2.0"}  # updated in place, none left behind


def test_acquire_asks_each_member_state_and_refuses_an_implausible_bundle(api, monkeypatch):
    """Without a database: the bundle holds every event although the API honours only the start of a code list,
    and a bundle with events in too few member States is refused."""
    fake = api({"26.1": GED_2024}, list_cap=7)
    got = json.loads(UcdpGed(today=date(2026, 12, 16), stored={}).acquire("AFRICA").content)
    assert {e[got["fields"].index("country_id")] for e in got["events"]} == {530, 600, 651, 501, 520}  # 220 is out
    assert len([c for c in fake.calls if c[1].get("page") == 0 and "Country" in c[1]]) == 54
    assert got["releases"][0]["events"] == 8
    monkeypatch.setattr(ucdp, "MIN_COUNTRIES_WITH_EVENTS", {"ged": 15, "candidate": 8})
    with pytest.raises(AcquisitionError, match="5 of the 54 member States"):
        UcdpGed(today=date(2026, 12, 16), stored={}).acquire("AFRICA")


def test_a_country_refused_mid_release_fails_the_run(api, monkeypatch):
    fake = api({"26.1": GED_2024})
    real = fake.__call__

    def flaky(url, params=None, **kw):
        if (params or {}).get("Country") == "475":
            raise AcquisitionError("HTTP 500", status=500)
        return real(url, params=params, **kw)
    monkeypatch.setattr(ucdp, "fetch", flaky)
    with pytest.raises(AcquisitionError, match="refused country 475"):
        UcdpGed(today=date(2026, 12, 16), stored={}).acquire("AFRICA")
