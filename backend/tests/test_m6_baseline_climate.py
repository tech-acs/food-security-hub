"""M6: baseline adapters (fixtures), climate products, raster eligibility, forecast gating and watch rules."""
import json
from datetime import UTC, date, datetime

import numpy as np
from sqlalchemy import select

from app.adapters.base import Acquired
from app.adapters.climate import FaoAsisAsi, WfpHdxRainfall, dekad_end
from app.adapters.http import AcquisitionError
from app.adapters.unicef_unhcr import UnhcrPopulation, UnicefJme
from app.adapters.worldbank import WdiPopulation
from app.analytics.climate import UnitValue, rainfall_anomaly_summary
from app.analytics.exposure import (
    PopulationSurface, SkillEvaluation, StressLayer, agricultural_stress_exposure, cell_areas_km2,
    forecast_trigger_policy, population_exposure,
)
from app.db import session_scope
from app.models import Observation, ObservationRevision, ProductRun, WatchAlert
from app.pipeline.runner import run_ingestion
from app.services import watch
from app.services.climate import run_rainfall_summary
from tests.test_api import make_user, token
from tests.test_ingestion import HEADER, ingest, row

API = "/api/v1"


def fixture(cls, content: bytes, suffix=".csv"):
    class F(cls):
        def acquire(self, scope):
            return Acquired(content, "test://fixture", "text/csv", "fixture", datetime(2026, 12, 1, tzinfo=UTC),
                            "test", {"dataset_source": "TEST FIXTURE"}, suffix)
    return F()


# ------------------------------------------------------------------ raster products (criterion 9)
def _layer(values, nodata=-1.0):
    return StressLayer(values=np.array(values, dtype=float), nodata=nodata, index_name="VHI", stressed_when="below",
                       threshold=35.0, period_start=date(2026, 11, 1), period_end=date(2026, 11, 10), source="test")


def test_ag_stress_exposure_is_area_weighted_and_fails_on_low_valid_coverage():
    lat = np.array([0.0, 60.0])
    area = cell_areas_km2(lat, 1.0, 2)
    assert area[0, 0] > 1.9 * area[1, 0]  # cells near 60N are about half the size of equatorial cells
    agri, season = np.ones((2, 2), bool), np.ones((2, 2), bool)
    ok = agricultural_stress_exposure(_layer([[20, 50], [20, 50]]), agri, season, area, season="S1", mask_name="crop")
    assert ok["eligible"] and ok["outputs"]["affected_pct"] == 50.0  # same split in each row
    weighted = agricultural_stress_exposure(_layer([[20, 20], [50, 50]]), agri, season, area, season="S1", mask_name="crop")
    assert weighted["outputs"]["affected_pct"] > 60  # the larger equatorial cells are the stressed ones
    sparse = agricultural_stress_exposure(_layer([[20, -1], [-1, -1]]), agri, season, area, season="S1", mask_name="crop")
    assert not sparse["eligible"] and sparse["gaps"][0]["status"] == "insufficient_coverage"
    assert "affected_pct" not in sparse["outputs"] and sparse["outputs"]["valid_area_fraction"] < 0.8
    off_season = agricultural_stress_exposure(_layer([[20, 50], [20, 50]]), agri, np.zeros((2, 2), bool), area,
                                              season="S1", mask_name="crop")
    assert not off_season["eligible"]


def test_population_exposure_is_count_preserving_and_refuses_densities():
    pop = PopulationSurface(np.array([[100.0, 200.0], [300.0, 400.0]]), "persons", 2025, "test")
    fp = np.array([[1.0, 0.5], [0.0, 0.25]])
    r = population_exposure(pop, fp, hazard="flood", hazard_year=2026, footprint_source="test")
    assert r["eligible"] and r["outputs"]["exposed_persons_modelled"] == 100 + 100 + 100
    assert "Modelled exposure" in r["outputs"]["label"]
    dens = population_exposure(PopulationSurface(pop.counts, "persons/km2", 2025, "test"), fp, hazard="flood",
                               hazard_year=2026, footprint_source="test")
    assert not dens["eligible"]
    old = population_exposure(PopulationSurface(pop.counts, "persons", 2010, "test"), fp, hazard="flood",
                              hazard_year=2026, footprint_source="test")
    assert not old["eligible"]


def test_forecast_gating_blocks_unsupported_local_skill_but_keeps_attributed_outlooks():
    no_skill = forecast_trigger_policy("local_numerical", None)
    assert no_skill["automated_trigger_allowed"] is False and no_skill["display"] == "experimental"
    outlook = forecast_trigger_policy("attributed_outlook", None)
    assert outlook["display"] == "contextual" and outlook["automated_trigger_allowed"] is False
    good = SkillEvaluation("hub-calib", "1.0", "MAM", 1, (1993, 2016), "ROC area", 0.72, True)
    assert forecast_trigger_policy("local_numerical", good, forecast_init=date(2026, 2, 1))["automated_trigger_allowed"]
    leaky = SkillEvaluation("hub-calib", "1.0", "MAM", 1, (1993, 2026), "ROC area", 0.9, True)
    assert not forecast_trigger_policy("local_numerical", leaky, forecast_init=date(2026, 2, 1))["automated_trigger_allowed"]
    weak = SkillEvaluation("hub-calib", "1.0", "MAM", 1, (1993, 2016), "ROC area", 0.55, True)
    assert not forecast_trigger_policy("local_numerical", weak)["automated_trigger_allowed"]
    rules = {r["id"]: r for r in watch.rules_out()}
    # the rule runs only for seasons where the outlook passed the test on past years, and never triggers by itself
    assert rules["W-FCST-01"]["automated_trigger_allowed"] is False and rules["W-FCST-01"]["active"]
    assert all(r["trigger_mode"] == "analyst_review" for r in rules.values())


def test_rainfall_summary_weighting_and_coverage():
    exp = {"A": 100.0, "B": 300.0, "C": 600.0}
    units = [UnitValue("A", 60, 100, "o1"), UnitValue("B", 70, 300, "o2"), UnitValue("C", 110, 600, "o3")]
    r = rainfall_anomaly_summary(units, exp)
    assert r["eligible"] and r["outputs"]["weighted_anomaly_pct"] == 93.0 and r["outputs"]["area_share_deficit_pct"] == 40.0
    partial = rainfall_anomaly_summary(units[:2], exp)
    assert not partial["eligible"] and partial["outputs"]["coverage"] == 0.4


def test_dekad_lengths():
    assert (dekad_end(date(2026, 2, 21)) - date(2026, 2, 21)).days + 1 == 8
    assert (dekad_end(date(2026, 1, 21)) - date(2026, 1, 21)).days + 1 == 11
    assert dekad_end(date(2026, 3, 11)) == date(2026, 3, 20)


# ------------------------------------------------------------------ adapters over the shared pipeline
RAIN_HEAD = "date,adm_level,adm_id,PCODE,n_pixels,rfh,rfh_avg,r1h,r1h_avg,r3h,r3h_avg,rfq,r1q,r3q,version\n"


def rain_rows(day, values, version="final"):
    px = {"ET01": 100, "ET02": 300, "ET03": 600}
    return "".join(f"{day},1,{i},{pc},{px[pc]},10,12,30,40,90,120,83,75,{v},{version}\n"
                   for i, (pc, v) in enumerate(values.items(), start=1))


def rain_file(prelim_value=60.0, prelim_version="prelim"):
    return (RAIN_HEAD + rain_rows("2026-11-11", {"ET01": 80, "ET02": 90, "ET03": 100})
            + rain_rows("2026-11-21", {"ET01": prelim_value, "ET02": 70, "ET03": 110}, prelim_version)
            + "2026-12-01,1,1,ET01,100,5,6,30,40,90,120,83,75,50,forecast\n"
            + "2026-11-21,2,9,ET0101,10,5,6,30,40,90,120,83,75,50,final\n").encode()


def ingest_rain(content):
    return run_ingestion("wfp-hdx-rainfall", "ETH", adapter=fixture(WfpHdxRainfall, content))


def test_rainfall_adapter_prelim_to_final_is_a_revision_and_marks_products_stale(db):
    r = ingest_rain(rain_file())
    assert r["status"] == "succeeded" and r["stats"]["inserted"] == 18 and r["stats"]["warnings"] == 1  # forecast excluded
    with session_scope() as s:
        o = s.scalar(select(Observation).where(Observation.indicator_id == "rainfall_3m_anomaly_pct",
                                               Observation.geography_label == "ET01",
                                               Observation.period_start == date(2026, 11, 21)))
        assert o.value == 60.0 and "prelim" in o.quality_flags and o.geography_level == "admin1"
        assert o.period_end == date(2026, 11, 30) and o.attrs["n_pixels"] == 100
        run = run_rainfall_summary(s, iso3="ETH", series="wfp-hdx-rainfall")  # retired: asked for by name
        assert run.status == "accepted" and run.outputs["area_share_deficit_pct"] == 40.0 and run.outputs["contains_prelim"]
        run_id = run.id
    r2 = ingest_rain(rain_file(prelim_value=65.0, prelim_version="final"))
    assert r2["status"] == "succeeded" and r2["stats"]["revised"] >= 1, r2
    with session_scope() as s:
        assert s.scalar(select(ObservationRevision.id).limit(1)) is not None
        assert s.get(ProductRun, run_id).status == "stale"
    assert ingest_rain(rain_file(prelim_value=65.0, prelim_version="final"))["status"] == "no_change"


def test_asis_header_only_file_is_unavailable_and_rows_are_attributed(db):
    class Empty(FaoAsisAsi):
        def acquire(self, scope):
            raise AcquisitionError("FAO ASIS publishes no ASI rows for DJI", "Record as missing.", unavailable=True)
    assert run_ingestion("fao-asis-asi", "DJI", adapter=Empty())["status"] == "unavailable"
    csv = ("Indicator,Country,ADM1_CODE,Province,Land_Type,Date,Data,Year,Month,Dekad,Unit,Source\n"
           "ASI, Ethiopia, 1237, Tigray, Crop Area, 2026-11-21, 28.981, 2026, 11, 3, % of area with Mean VHI below 35 , FAO-ASIS\n"
           "ASI, Ethiopia, 47678, Oromia, Crop Area, 2026-11-21, 7.82, 2026, 11, 3, % of area with Mean VHI below 35 , FAO-ASIS\n"
           "ASI, Ethiopia, 47678, Oromia, Crop Area, 2026-11-11, 140, 2026, 11, 2, % of area with Mean VHI below 35 , FAO-ASIS\n")
    bad = run_ingestion("fao-asis-asi", "ETH", adapter=fixture(FaoAsisAsi, csv.encode()))
    assert bad["status"] == "quarantined"  # 1 of 3 rows out of range (ASI 140%) exceeds the row-error ratio
    clean = "".join(csv.splitlines(keepends=True)[:3])
    r = run_ingestion("fao-asis-asi", "ETH", adapter=fixture(FaoAsisAsi, clean.encode()))
    assert r["status"] == "succeeded" and r["stats"]["inserted"] == 2
    with session_scope() as s:
        o = s.scalar(select(Observation).where(Observation.geography_label == "Tigray"))
        assert o.evidence_type == "modelled_estimate" and "not crop loss" in o.attrs["interpretation"]


def test_jme_keeps_survey_and_modelled_separate_and_unhcr_dash_is_missing(db):
    head = "REF_AREA,INDICATOR,SEX,AGE,TIME_PERIOD,OBS_VALUE,LOWER_BOUND,UPPER_BOUND,DATA_SOURCE,OBS_STATUS,SERIES_FOOTNOTE\n"
    survey = head + "ETH,NT_ANT_HAZ_NE2,_T,Y0T4,2019,36.7784,34.2629,39.368,Ethiopia Mini DHS 2019,RA,JME March 2025\n" \
                    "ETH,NT_ANT_HAZ_NE2,M,Y0T4,2019,40.1,,,Ethiopia Mini DHS 2019,RA,\n"
    modelled = head + "ETH,NT_ANT_HAZ_NE2_MOD,_T,Y0T4,2024,35.5319,31.147,40.174,JME modelled,,\n"
    content = json.dumps([{"url": "u1", "csv": survey}, {"url": "u2", "csv": modelled}]).encode()
    assert run_ingestion("unicef-jme-nutrition", "AFRICA", adapter=fixture(UnicefJme, content, ".json"))["status"] == "succeeded"
    with session_scope() as s:
        rows = {o.indicator_id: o for o in s.scalars(select(Observation).where(Observation.dataset_id == "unicef-jme-nutrition"))}
        assert set(rows) == {"stunting_prevalence", "stunting_prevalence_modelled"}  # male row dropped (totals only)
        assert rows["stunting_prevalence"].evidence_type == "survey_estimate"
        assert rows["stunting_prevalence"].uncertainty["lower_bound"] == 34.2629
        assert rows["stunting_prevalence_modelled"].evidence_type == "modelled_estimate"
    doc = json.dumps([{"page": 1, "maxPages": 1, "items": [
        {"year": 2024, "coa_iso": "ETH", "refugees": 1008826, "asylum_seekers": "63055", "idps": "-", "stateless": 0},
        {"year": 2024, "coa_iso": "FRA", "refugees": 1, "asylum_seekers": 0, "idps": 0, "stateless": 0}]}]).encode()
    assert run_ingestion("unhcr-population", "AFRICA", adapter=fixture(UnhcrPopulation, doc, ".json"))["status"] == "succeeded"
    with session_scope() as s:
        un = {o.indicator_id: o for o in s.scalars(select(Observation).where(Observation.dataset_id == "unhcr-population"))}
        assert un["refugees_hosted"].value == 1008826 and un["asylum_seekers_hosted"].value == 63055
        assert un["idps_unhcr"].value is None and un["idps_unhcr"].missing_reason
        assert un["stateless_persons"].value == 0 and un["stateless_persons"].availability == "available"  # legitimate zero
        assert {o.iso3 for o in un.values()} == {"ETH"}


def test_wdi_population_and_profiles_show_new_indicators(client):
    doc = json.dumps([{"page": 1, "pages": 1, "lastupdated": "2026-11-11"},
                      [{"countryiso3code": "ETH", "date": "2025", "value": 135472051, "obs_status": ""},
                       {"countryiso3code": "ETH", "date": "2024", "value": None, "obs_status": ""}]]).encode()
    assert run_ingestion("wb-wdi-population", "AFRICA", adapter=fixture(WdiPopulation, doc, ".json"))["status"] == "succeeded"
    prof = client.get(f"{API}/countries/ETH/profile").json()
    by = {x["indicator_id"]: x for x in prof["indicators"]}
    assert by["population_total"]["availability"] == "available"
    for ind in ("stunting_prevalence", "rainfall_3m_anomaly_pct", "agricultural_stress_index", "refugees_hosted"):
        assert by[ind]["availability"] == "missing" and by[ind]["missing_reason"]
    gab = {x["indicator_id"]: x for x in client.get(f"{API}/countries/GAB/profile").json()["indicators"]}
    assert gab["population_total"]["availability"] == "missing"


# ------------------------------------------------------------------ watch rules and the analyst queue
def test_watch_rules_raise_idempotent_alerts_for_analyst_review(client):
    prices = HEADER + "".join(row(f"{y}-09-15", 5000) for y in (2023, 2024, 2025)) + row("2026-09-15", 8600)
    # three flat markets: the country median anomaly is 0, so market 1 stands out (+72 points)
    prices += "".join(row(f"{y}-09-15", 4000, market_id=m) for m in ("2", "3", "4") for y in (2023, 2024, 2025, 2026))
    prices += row("2015-09-15", 100)  # outside the 5-year baseline window: must not lower the baseline
    assert ingest(prices)["status"] == "succeeded"
    assert ingest_rain(rain_file())["status"] == "succeeded"
    with session_scope() as s:
        stale = watch.evaluate(s, ["W-PRICE-01"], ["ETH"], today=date(2027, 3, 1))
        assert stale["created"] == 0  # the September price is older than the 120-day window
        stats = watch.evaluate(s, ["W-PRICE-01", "W-RAIN-01"], ["ETH", "KEN"], today=date(2026, 12, 9))
        # ETH price anomaly only: the rainfall fixture is the retired CHIRPS v2 series, which no rule reads
        assert stats["created"] == 1
        again = watch.evaluate(s, ["W-PRICE-01", "W-RAIN-01"], ["ETH"], today=date(2026, 12, 9))
        assert again["created"] == 0 and again["updated"] == 1
        alerts = {a.rule_id: a for a in s.scalars(select(WatchAlert))}
        p = alerts["W-PRICE-01"]
        assert p.severity == "warning" and p.values["max_anomaly_pct"] == 72.0 and p.evidence["observation_ids"]
        assert p.values["country_median_anomaly_pct"] == 0.0 and p.values["markets_flagged"] == 1
        assert all(a.trigger_mode == "analyst_review" and not a.automated_trigger_allowed for a in alerts.values())
        assert "W-RAIN-01" not in alerts
        aid = p.id
    assert client.get(f"{API}/watch/alerts").status_code == 401
    assert client.get(f"{API}/watch/rules").status_code == 200
    make_user("analyst")
    h = token(client, "analyst")
    listing = client.get(f"{API}/watch/alerts", headers=h).json()
    assert len(listing["alerts"]) == 1 and listing["counts"]["open"] == 1
    assert client.post(f"{API}/watch/alerts/{aid}/review", json={"status": "escalated", "note": ""}, headers=h).status_code == 422
    r = client.post(f"{API}/watch/alerts/{aid}/review", json={"status": "escalated", "note": "Check with the NSO."}, headers=h)
    assert r.json()["status"] == "escalated" and r.json()["history"][-1]["note"] == "Check with the NSO."
    with session_scope() as s:  # re-evaluation keeps the analyst's decision
        watch.evaluate(s, ["W-PRICE-01"], ["ETH"], today=date(2026, 12, 9))
        assert s.get(WatchAlert, aid).status == "escalated"
    summary = client.get(f"{API}/climate/ETH/summary").json()
    assert summary["rainfall"]["rainfall_3m_anomaly_pct"]["available"] is False  # v2 history is not summarized


def test_asis_windows_1252_file_is_read():
    head = "Indicator,Country,ADM1_CODE,Province,Land_Type,Date,Data,Year,Month,Dekad,Unit,Source\n"
    line = "ASI, Côte d'Ivoire, 1, Vallée du Bandama, Crop Area, 2026-11-21, 12.5, 2026, 11, 3, % of area with Mean VHI below 35 , FAO-ASIS\n"
    pr = FaoAsisAsi().parse((head + line).encode("cp1252"), "CIV")
    assert pr.structural_error is None and pr.rows[0]["province"] == "Vallée du Bandama"


def test_rainfall_shared_pcode_units_stay_distinct():
    content = (RAIN_HEAD + "2026-11-21,1,847,CV20,1,1,2,7,7,22,25,81,96,87,final\n"
                           "2026-11-21,1,851,CV20,7,1,2,7,7,20,26,89,95,79,final\n"
                           "2026-11-21,1,852,CV12,3,1,2,7,7,20,26,89,95,79,final\n").encode()
    a = WfpHdxRainfall()
    pr = a.parse(content, "CPV")
    assert sorted(r["unit"] for r in pr.rows) == ["CV12", "CV20:847", "CV20:851"]
    assert any(i.rule == "shared_pcode" for i in pr.issues)
