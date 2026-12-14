"""Public landing endpoints: map layers pick one comparable national value per country (never a partial analysis
when a full one exists, never a sub-national PIP level), the latest briefs and their Atom feeds."""
import io
import json
from xml.etree import ElementTree as ET

import pandas as pd

from app.adapters.cadre_harmonise import FsnwgCadreHarmonise
from app.adapters.worldbank import AspireSocialProtection, PipPoverty
from app.pipeline.runner import run_ingestion
from tests.test_cadre_harmonise import base_rows, workbook
from tests.test_ilostat_aspire import wb_page
from tests.test_m5_review_publication import approve_all, setup
from tests.test_m6_baseline_climate import fixture

API = "/api/v1"
ATOM = "{http://www.w3.org/2005/Atom}"


def pip_csv() -> bytes:
    def row(year, level, welfare, hc):
        return {"country_code": "ETH", "reporting_year": year, "reporting_level": level, "welfare_type": welfare,
                "poverty_line": 3.0, "headcount": hc, "gini": 0.35, "estimation_type": "survey",
                "survey_acronym": "HCES", "survey_year": year, "survey_comparability": 1, "reporting_pop": 1}
    buf = io.StringIO()
    pd.DataFrame([row(2015, "national", "consumption", 0.30), row(2021, "national", "consumption", 0.25),
                  row(2021, "urban", "consumption", 0.10)]).to_csv(buf, index=False)
    return buf.getvalue().encode()


def load_layers():
    for ds, adapter in (
        ("fsnwg-cadre-harmonise", fixture(FsnwgCadreHarmonise, workbook(base_rows()), ".xlsx")),
        ("wb-pip-poverty", fixture(PipPoverty, pip_csv())),
        ("wb-aspire", fixture(AspireSocialProtection, json.dumps([
            {"code": "per_sa_allsa.cov_pop_tot", "url": "t",
             "json": wb_page("per_sa_allsa.cov_pop_tot", [("ETH", 2016, 12.0), ("ETH", 2018, 18.5)])}]).encode(),
            ".json")),
    ):
        r = run_ingestion(ds, "AFRICA", adapter=adapter)
        assert r["status"] == "succeeded", (ds, r)


def test_map_layers_pick_one_comparable_value_per_country(client):
    load_layers()
    out = client.get(f"{API}/landing/map").json()
    layers = {layer["id"]: layer for layer in out["layers"]}
    assert set(layers) == {"stunting", "poverty", "phase3", "social_assistance"}
    # Nigeria: the Jan-May 2026 current analysis covers one area of two, so the full Sep-Dec 2025 one is shown
    nga = layers["phase3"]["countries"]["NGA"]
    assert nga["period_start"] == "2025-09-01" and nga["value"] == 15.0 and nga["persons"] == 300
    assert nga["evidence_type"] == "consensus_classification"
    assert layers["phase3"]["countries"]["CAF"]["value"] == 50.0  # IPC phases 3-5 over the population analysed
    # PIP: the national level of the latest year, never the urban row
    eth = layers["poverty"]["countries"]["ETH"]
    assert eth["value"] == 25.0 and eth["period_start"] == "2021-01-01"
    assert layers["social_assistance"]["countries"]["ETH"]["value"] == 18.5
    assert layers["phase3"]["breaks"] == [5, 10, 20, 30] and layers["social_assistance"]["direction"] == "higher_better"
    assert layers["stunting"]["countries"] == {}  # no JME loaded: no value, not a zero


def test_latest_briefs_and_atom_feeds(client):
    empty = ET.fromstring(client.get(f"{API}/feeds/briefs.xml").content)
    assert empty.tag == f"{ATOM}feed" and empty.findall(f"{ATOM}entry") == []
    assert client.get(f"{API}/feeds/briefs.xml?iso3=XXX").status_code == 404
    assert client.get(f"{API}/landing/briefs").json() == []

    h, bid = setup(client)
    assert client.post(f"{API}/briefs/{bid}/submit", json={}, headers=h["analyst"]).status_code == 200
    approve_all(client, h, bid)
    assert client.post(f"{API}/briefs/{bid}/publish", json={}, headers=h["publisher"]).status_code == 201

    (b,) = client.get(f"{API}/landing/briefs").json()
    assert b["title"] == "ETH wheat supply" and b["countries"] == ["ETH"] and b["summary"]
    r = client.get(f"{API}/feeds/briefs.xml?iso3=eth")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/atom+xml")
    (entry,) = ET.fromstring(r.content).findall(f"{ATOM}entry")
    assert entry.find(f"{ATOM}title").text == "ETH wheat supply"
    assert entry.find(f"{ATOM}link").get("href").endswith(f"/briefs/{bid}?version=1")
    assert ET.fromstring(client.get(f"{API}/feeds/briefs.xml?iso3=KEN").content).findall(f"{ATOM}entry") == []


def test_price_strip_is_empty_without_prices(client):
    out = client.get(f"{API}/landing/prices").json()
    assert out["items"] == [] and out["summary"]["median_change_pct"] is None and out["method"]
