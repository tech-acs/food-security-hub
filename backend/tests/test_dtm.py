"""IOM DTM baseline: country mapping, latest round per operation, UN boundaries, restricted display, the licence
setting flipping it, the public read paths, and the missing-key error. The keyed API is never called."""
import json

import pytest
from sqlalchemy import select, update

from app.adapters import iom_dtm
from app.adapters.http import AcquisitionError, Fetched
from app.adapters.iom_dtm import IomDtmBaseline, iso3_of
from app.config import get_settings
from app.db import session_scope
from app.models import ApiKey, Observation, QuarantineItem
from app.pipeline.runner import run_ingestion
from app.security import token_hash
from tests.test_api import make_user, token

DS = "iom-dtm-baseline"
OP = "Ethiopia Mobility Tracking"


def a0(iso3, op, rnd, day, v, reason="Conflict", atype="BA", name=None, males=None, females=None):
    return {"id": 1, "operation": op, "admin0Name": name or iso3, "admin0Pcode": iso3, "numPresentIdpInd": v,
            "reportingDate": f"{day}T00:00:00", "yearReportingDate": int(day[:4]), "monthReportingDate": int(day[5:7]),
            "roundNumber": rnd, "displacementReason": reason, "numberMales": males, "numberFemales": females,
            "idpOriginAdmin1Name": "Not available", "idpOriginAdmin1Pcode": "Not available", "assessmentType": atype}


def a1(iso3, op, rnd, day, v, name, pcode, **kw):
    return a0(iso3, op, rnd, day, v, **kw) | {"admin1Name": name, "admin1Pcode": pcode}


ADMIN0 = {
    "ETH": [a0("ETH", OP, 30, "2024-06-30", 100), a0("ETH", OP, 30, "2024-06-30", 50, reason="Natural disaster"),
            a0("ETH", OP, 31, "2024-12-31", 200, males=90, females=110),
            a0("ETH", OP, 31, "2024-12-31", 30, reason="Natural disaster", males=10, females=20),
            a0("ETH", "Tigray Response", 5, "2024-11-30", 80),
            a0("ETH", "Ethiopia Site Assessment", 3, "2025-01-31", 999, atype="SA")],
    "SDN": [a0("SDN", "Armed Clashes in Sudan", 10, "2026-10-31", 1000)],
    "MAR": [a0("ESH", "Western Sahara displacement", 1, "2025-03-31", 40, name="Western Sahara"),
            a0("MAR", "Morocco earthquake", 2, "2023-10-31", None)],
}
ADMIN1 = {
    "ETH": [a1("ETH", OP, 30, "2024-06-30", 90, "Tigray", "ET01"),
            a1("ETH", OP, 31, "2024-12-31", 120, "Tigray", "ET01"),
            a1("ETH", OP, 31, "2024-12-31", 110, "Afar", "ET02")],
    "SDN": [a1("SDN", "Armed Clashes in Sudan", 10, "2026-10-31", 600, "Khartoum", "SD01"),
            a1("SDN", "Armed Clashes in Sudan", 10, "2026-10-31", 400, "Abyei PCA", "SD19")],
    "MAR": [a1("MAR", "Morocco earthquake", 2, "2023-10-31", 5, "Laayoune-Sakia El Hamra", "MA11"),
            a1("MAR", "Morocco earthquake", 2, "2023-10-31", 7, "Marrakech-Safi", "MA07")],
}
COUNTRY_LIST = [{"admin0Name": n, "admin0Pcode": c} for n, c in (
    ("Ethiopia", "ETH"), ("Sudan", "SDN"), ("Morocco", "MAR"), ("Western Sahara", "ESH"), ("Yemen", "YEM"))]
OPERATIONS = [{"operation": OP, "operationStatus": "Active", "admin0Name": "Ethiopia", "admin0Pcode": "ETH"}]


class FakeDtm:
    """The v3 displacement API as IOM's client documents it: envelope {isSuccess, result, errorMessages}."""

    def __init__(self, admin0=ADMIN0, admin1=ADMIN1, status=None):
        self.admin0, self.admin1, self.status, self.calls = admin0, admin1, status, []

    def __call__(self, url, params=None, headers=None, use_cache=True, **_):
        self.calls.append((url, dict(params or {}), dict(headers or {})))
        if self.status:
            raise AcquisitionError(f"HTTP {self.status}", status=self.status)
        ep = url.rsplit("/", 1)[-1]
        iso3 = (params or {}).get("Admin0Pcode")
        result = {"country-list": COUNTRY_LIST, "operation-list": OPERATIONS,
                  "admin0": self.admin0.get(iso3), "admin1": self.admin1.get(iso3)}[ep]
        body = ({"isSuccess": True, "result": result, "errorMessages": []} if result is not None else
                {"isSuccess": False, "result": None, "errorMessages": ["No data found"]})
        return Fetched(url, json.dumps(body).encode(), 200, {})


@pytest.fixture()
def api(monkeypatch):
    cfg = get_settings()
    monkeypatch.setattr(cfg, "dtm_api_key", "test-key")
    monkeypatch.setattr(cfg, "dtm_public_display", False)
    monkeypatch.setattr(cfg, "dtm_licence_reference", "")

    def install(**kw):
        fake = FakeDtm(**kw)
        monkeypatch.setattr(iom_dtm, "fetch", fake)
        return fake
    return install


def load():
    return run_ingestion(DS, "AFRICA", adapter=IomDtmBaseline())


def rows(**where):
    with session_scope() as s:
        q = select(Observation).where(Observation.dataset_id == DS)
        for k, v in where.items():
            q = q.where(getattr(Observation, k) == v)
        return [{"id": o.id, "iso3": o.iso3, "level": o.geography_level, "label": o.geography_label,
                 "value": o.value, "period": o.period_start.isoformat(), "attrs": o.attrs,
                 "flags": list(o.quality_flags or []), "restricted": o.restricted, "availability": o.availability,
                 "missing_reason": o.missing_reason} for o in s.scalars(q)]


def test_country_mapping():
    assert iso3_of({"admin0Pcode": "eth"}) == ("ETH", "ETH")
    assert iso3_of({"admin0Name": "Côte d'Ivoire"}) == ("CIV", "Côte d'Ivoire")
    assert iso3_of({"admin0Name": "Democratic Republic of the Congo"})[0] == "COD"
    assert iso3_of({"admin0Pcode": "ESH", "admin0Name": "Western Sahara"}) == (None, "Western Sahara")
    assert iso3_of({"admin0Name": "Western Sahara"}) == (None, "Western Sahara")  # never Morocco
    assert iso3_of({"admin0Pcode": "YEM", "admin0Name": "Yemen"}) == (None, "YEM")


def test_latest_round_per_operation_boundaries_and_restricted_by_default(db, api):
    fake = api()
    r = load()
    assert r["status"] == "succeeded", r
    # key in the documented header; members only, by ISO3; Yemen and Western Sahara never requested
    url, params, headers = fake.calls[-1]
    assert headers["Ocp-Apim-Subscription-Key"] == "test-key" and url.startswith("https://dtmapi.iom.int/v3/")
    asked = {c[1].get("Admin0Pcode") for c in fake.calls} - {None}
    assert asked == {"ETH", "SDN", "MAR"}

    eth = {(x["level"], x["label"], x["attrs"]["operation"]): x for x in rows(iso3="ETH")}
    assert len(eth) == 4  # two operations at admin 0 (never summed), two admin-1 units; one row per operation
    main = eth[("country", "ETH", OP)]
    assert main["value"] == 230 and main["period"] == "2024-12-31"  # latest round, breakdown rows summed
    assert main["attrs"]["round_number"] == 31 and main["attrs"]["operation_status"] == "Active"
    assert main["attrs"]["by_displacement_reason"] == {"Conflict": 200, "Natural disaster": 30}
    assert main["attrs"]["number_males"] == 100 and main["attrs"]["number_females"] == 130
    assert eth[("country", "ETH", "Tigray Response")]["value"] == 80
    tigray = eth[("admin1", "Tigray", OP)]
    assert tigray["value"] == 120 and tigray["attrs"]["admin1_pcode"] == "ET01"
    assert not any(x["attrs"]["operation"] == "Ethiopia Site Assessment" for x in eth.values())

    # Abyei: admin-1 row dropped, the admin-0 total says it includes an area of undetermined status
    sdn = {(x["level"], x["label"]): x for x in rows(iso3="SDN")}
    assert set(sdn) == {("country", "SDN"), ("admin1", "Khartoum")}
    assert sdn[("country", "SDN")]["attrs"]["includes_area_of_undetermined_status"] == ["Abyei PCA"]
    # Western Sahara never counted in Morocco; a missing figure is missing with a reason, not zero
    mar = {x["level"]: x for x in rows(iso3="MAR")}
    assert len(rows(iso3="MAR")) == 2 and mar["admin1"]["label"] == "Marrakech-Safi"  # Laayoune dropped
    assert mar["country"]["value"] is None and mar["country"]["availability"] == "missing"
    assert mar["country"]["missing_reason"] and mar["country"]["attrs"]["includes_area_of_undetermined_status"]
    with session_scope() as s:
        assert s.scalar(select(Observation).where(Observation.iso3 == "ESH")) is None
        rules = {q.rule for q in s.scalars(select(QuarantineItem).where(QuarantineItem.dataset_id == DS))}
    assert {"excluded_western_sahara", "excluded_undetermined_area", "not_baseline_assessment",
            "country_not_member"} <= rules

    # restricted by default, with the pending-licence flag
    every = rows()
    assert every and all(x["restricted"] for x in every)
    assert all("restricted_licence_pending" in x["flags"] for x in every)

    # a later round with the same reporting date revises the stored value instead of adding a row
    later = dict(ADMIN0, ETH=ADMIN0["ETH"] + [a0("ETH", OP, 32, "2024-12-31", 250)])
    api(admin0=later)
    r2 = load()
    assert r2["status"] == "succeeded" and r2["stats"]["revised"] == 1 and r2["stats"]["inserted"] == 0
    again = [x for x in rows(iso3="ETH", geography_level="country") if x["attrs"]["operation"] == OP]
    assert len(again) == 1 and again[0]["value"] == 250 and again[0]["attrs"]["round_number"] == 32
    assert again[0]["restricted"] and "revised_by_provider" in again[0]["flags"]


def test_restricted_values_never_reach_public_read_paths(client, api):
    api()
    assert load()["status"] == "succeeded"
    oid = rows(iso3="ETH", geography_level="country")[0]["id"]
    make_user("analyst")
    make_user("reviewer", restricted=True)
    with session_scope() as s:
        s.add(ApiKey(key_hash=token_hash("fsh_live_dtm-test-key"), prefix="fsh_live_dtm-tes", label="test"))
    key = {"X-API-Key": "fsh_live_dtm-test-key"}
    for headers in ({}, key, token(client, "analyst")):  # anonymous, public API key, user without access
        assert client.get(f"/api/v1/observations?dataset_id={DS}", headers=headers).json()["total"] == 0
        assert client.get("/api/v1/observations?iso3=ETH&indicator=idps_dtm", headers=headers).json()["items"] == []
        assert client.get(f"/api/v1/observations/{oid}", headers=headers).status_code == 404
        prof = {x["indicator_id"]: x for x in client.get("/api/v1/countries/ETH/profile",
                                                         headers=headers).json()["indicators"]}
        assert prof["idps_dtm"]["availability"] == "missing" and prof["idps_dtm"]["observations"] == 0
        cells = client.get("/api/v1/availability-matrix?module=M6", headers=headers).json()
        cells = cells["cells"] if isinstance(cells, dict) else cells
        assert not [c for c in cells if c["indicator_id"] == "idps_dtm" and c["availability"] == "available"]
    assert client.get("/api/v1/countries").json()  # public directory still answers
    ok = token(client, "reviewer")
    assert client.get(f"/api/v1/observations/{oid}", headers=ok).status_code == 200
    assert client.get(f"/api/v1/observations?dataset_id={DS}", headers=ok).json()["total"] == len(rows())
    prof = {x["indicator_id"]: x for x in client.get("/api/v1/countries/ETH/profile", headers=ok).json()["indicators"]}
    assert prof["idps_dtm"]["availability"] == "available" and prof["idps_dtm"]["observations"] == 4


def test_shared_upstream_panel_hides_restricted_values(client, api):
    """Leak fixed: the detail panel of a public observation listed the values of every observation sharing its
    upstream key, restricted ones included."""
    from tests.test_ingestion import BASE, ingest
    api()
    assert load()["status"] == "succeeded"
    ingest(BASE)
    dtm = rows(iso3="ETH", geography_level="country")[0]
    with session_scope() as s:
        public_id = s.scalar(select(Observation.id).where(Observation.dataset_id != DS,
                                                          Observation.restricted.is_(False)))
        upstream = s.get(Observation, dtm["id"]).upstream_key
        s.execute(update(Observation).where(Observation.id == public_id).values(upstream_key=upstream))
    panel = client.get(f"/api/v1/observations/{public_id}").json()
    assert dtm["id"] not in {x["id"] for x in panel.get("shared_upstream", [])}
    make_user("reviewer", restricted=True)
    panel = client.get(f"/api/v1/observations/{public_id}", headers=token(client, "reviewer")).json()
    assert dtm["id"] in {x["id"] for x in panel["shared_upstream"]}


def test_recording_the_licence_flips_existing_rows(client, api, monkeypatch):
    api()
    assert load()["status"] == "succeeded"
    n = len(rows())
    cfg = get_settings()
    # the flag alone is not enough: without a licence reference values stay restricted, with a warning
    monkeypatch.setattr(cfg, "dtm_public_display", True)
    r = load()
    assert r["status"] == "succeeded" and r["stats"]["inserted"] == 0, r
    with session_scope() as s:
        assert s.scalar(select(QuarantineItem).where(QuarantineItem.rule == "licence_reference_missing"))
    assert all(x["restricted"] for x in rows())
    assert load()["status"] == "no_change"  # same data, same decision: nothing to do

    monkeypatch.setattr(cfg, "dtm_licence_reference", "IOM DTM data-sharing licence, ref TEST-1")
    r = load()
    assert r["status"] == "succeeded", r
    assert r["stats"]["inserted"] == 0 and r["stats"]["revised"] == 0 and r["stats"]["metadata_refreshed"] == n
    flipped = rows()
    assert len(flipped) == n and not any(x["restricted"] for x in flipped)
    assert all("restricted_licence_pending" not in x["flags"] for x in flipped)
    assert all("TEST-1" in x["attrs"]["licence"] and x["attrs"]["display"] == "public" for x in flipped)
    assert all("International Organization for Migration (IOM)" in x["attrs"]["attribution"] for x in flipped)
    assert client.get(f"/api/v1/observations?dataset_id={DS}").json()["total"] == n

    # withdrawing the setting restricts them again, also on a row whose value is revised in the same run
    monkeypatch.setattr(cfg, "dtm_public_display", False)
    api(admin0=dict(ADMIN0, SDN=[a0("SDN", "Armed Clashes in Sudan", 10, "2026-10-31", 1100)]))
    r = load()
    assert r["status"] == "succeeded" and r["stats"]["revised"] == 1
    assert all(x["restricted"] for x in rows())
    assert client.get(f"/api/v1/observations?dataset_id={DS}").json()["total"] == 0


def test_missing_or_rejected_key_fails_with_a_next_step(db, api, monkeypatch):
    fake = api()
    monkeypatch.setattr(get_settings(), "dtm_api_key", "")
    r = load()
    assert r["status"] == "failed" and "FSH_DTM_API_KEY" in r["error"] and "dtm-apim-portal" in r["next_step"]
    assert fake.calls == []  # nothing is sent without a key
    monkeypatch.setattr(get_settings(), "dtm_api_key", "revoked")
    api(status=401)
    r = load()
    assert r["status"] == "failed" and "FSH_DTM_API_KEY" in r["next_step"]
    assert load_scope_error()


def load_scope_error():
    with pytest.raises(AcquisitionError, match="AFRICA"):
        IomDtmBaseline().acquire("ETH")
    return True
