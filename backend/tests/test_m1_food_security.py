"""M1: FAOSTAT food security and healthy-diet adapters, and the four M1 products over persisted observations."""
import io
import zipfile
from datetime import date

import pandas as pd
from sqlalchemy import select

from app.adapters.faostat_fs import FaostatFoodSecurity, FaostatHealthyDiet
from app.analytics import food_security as F
from app.db import session_scope
from app.models import Observation, ProductRun
from app.pipeline.runner import run_ingestion
from app.services import food_security as fs
from tests.test_api import make_user, token
from tests.test_cadre_harmonise import base_rows, workbook
from tests.test_m6_baseline_climate import fixture
from app.adapters.cadre_harmonise import FsnwgCadreHarmonise

API = "/api/v1"


def _zip(name: str, df: pd.DataFrame) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(name, df.to_csv(index=False).encode("latin-1"))
    return buf.getvalue()


def fs_file() -> bytes:
    cols = ["Area Code", "Area Code (M49)", "Area", "Item Code", "Item", "Element Code", "Element", "Unit",
            "Y20212023", "Y20212023F", "Y20212023N", "Y20222024", "Y20222024F", "Y20222024N", "Y2023", "Y2023F"]

    def r(m49, item, elem, unit, a, af, b, bf):
        return dict(zip(cols, [1, f"'{m49}", "x", item, "item", elem, "Value", unit, a, af, "", b, bf, "", "", ""]))
    return _zip("Food_Security_Data_E_Africa.csv", pd.DataFrame([
        r(566, "210041", "6121", "%", "19.3", "E", "20.8", "E"),
        r(480, "210041", "6121", "%", "<2.5", "E", "<2.5", "E"),  # Mauritius: below the reporting threshold
        r(566, "210011", "6132", "million No", "42.0", "E", "45.2", "E"),
        r(566, "210091", "6121", "%", "73.9", "E", "74.8", "E"),
        r(566, "210091", "61211", "%", "70.1", "", "71.0", ""),
        r(566, "210091", "61212", "%", "77.0", "", "78.1", ""),
        r(566, "210401", "6121", "%", "", "Q", "24.3", "E"),  # suppressed in one window
        r(566, "21025", "6121", "%", "31.0", "E", "30.5", "E"),  # FS copy of JME stunting: not loaded
        r(826, "210041", "6121", "%", "5.0", "E", "5.0", "E"),  # not a member State
    ], columns=cols))


def cahd_file() -> bytes:
    cols = ["Area Code", "Area Code (M49)", "Area", "Item Code", "Item", "Element Code", "Element", "Year Code",
            "Year", "Release Code", "Release", "Unit", "Value", "Flag"]

    def r(item, unit, y, rel, v, flag="E"):
        return dict(zip(cols, [1, "'566", "Nigeria", item, "i", "6226", "Value", y, y, rel,
                               {"7S2026": "July 2026 (SOFI report)", "7S2025": "July 2025 (SOFI report)"}[rel], unit, v,
                               flag]))
    return _zip("Cost_Affordability_Healthy_Diet_(CoAHD)_E_All_Data_(Normalized).csv", pd.DataFrame([
        r("70040", "Int$ (PPP) per person per day", 2024, "7S2026", "4.42"),
        r("7005", "%", 2024, "7S2026", "81.6"),
        r("7006", "million No", 2024, "7S2026", "185.0"),
        r("7005", "%", 2023, "7S2025", "90.0"),  # an older release in the same file: ignored
        r("70041", "LCU/cap/d", 2024, "7S2026", "3000"),  # local-currency cost: not loaded
    ], columns=cols))


def _one(s, ind, iso3="NGA", start=None):
    q = select(Observation).where(Observation.indicator_id == ind, Observation.iso3 == iso3)
    if start:
        q = q.where(Observation.period_start == start)
    return s.scalars(q).all()


def test_faostat_fs_and_cahd_adapters(db):
    r = run_ingestion("faostat-bulk-fs", "AFRICA", adapter=fixture(FaostatFoodSecurity, fs_file(), ".zip"))
    assert r["status"] == "succeeded" and r["stats"]["inserted"] == 10, r
    r2 = run_ingestion("faostat-bulk-cahd", "AFRICA", adapter=fixture(FaostatHealthyDiet, cahd_file(), ".zip"))
    assert r2["status"] == "succeeded" and r2["stats"]["inserted"] == 3, r2
    with session_scope() as s:
        pou = _one(s, "undernourishment_prevalence", start=date(2022, 1, 1))[0]
        assert pou.value == 20.8 and pou.period_end == date(2024, 12, 31) and pou.evidence_type == "modelled_estimate"
        assert pou.attrs["window"] == "3-year average 2022-2024" and "fao_estimated" in pou.quality_flags
        mus = _one(s, "undernourishment_prevalence", "MUS")[0]
        assert mus.value == 2.5 and "below_threshold" in mus.quality_flags
        assert _one(s, "undernourished_people", start=date(2022, 1, 1))[0].value == 45.2e6
        fies = _one(s, "fies_moderate_severe_prevalence", start=date(2021, 1, 1))[0]
        assert fies.uncertainty["lower_bound"] == 70.1 and fies.uncertainty["upper_bound"] == 77.0
        sev = _one(s, "fies_severe_prevalence", start=date(2021, 1, 1))[0]
        assert sev.value is None and sev.availability == "missing" and "suppressed" in sev.missing_reason
        assert not _one(s, "stunting_prevalence") and not _one(s, "undernourishment_prevalence", "GBR")
        cost = _one(s, "healthy_diet_cost_ppp")[0]
        assert cost.value == 4.42 and cost.attrs["fao_release"] == "July 2026 (SOFI report)"
        assert [o.value for o in _one(s, "healthy_diet_unaffordable_pct")] == [81.6]
        assert _one(s, "healthy_diet_unaffordable_people")[0].value == 185e6


# ------------------------------------------------------------------ products: pure functions
def A(situation, start, end, p3, pop, cycle="c", flags=()):
    return F.Analysis(situation, start, end, p3, pop, "Cadre Harmonisé", cycle, list(flags), [f"{start}{situation}"])


def test_acute_situation_prefers_full_coverage_and_labels_projection():
    an = [A("current", date(2025, 9, 1), date(2025, 12, 31), 100, 1000, "Nov 2025"),
          A("projected", date(2026, 6, 1), date(2026, 8, 31), 150, 1000, "Nov 2025"),
          A("current", date(2026, 1, 1), date(2026, 5, 31), 300, 400, "Mar 2026", ["partial_area_coverage"]),
          A("projected", date(2026, 6, 1), date(2026, 8, 31), 500, 400, "Mar 2026", ["partial_area_coverage"])]
    r = F.acute_fi_situation(an, today=date(2026, 12, 15), national_population=2000, national_population_year=2025)
    o = r["outputs"]
    assert r["eligible"] and o["current"]["share_phase3plus_pct"] == 10.0 and o["current"]["period_end"] == "2025-12-31"
    assert o["projected"]["phase3plus"] == 150 and o["same_cycle"] and o["change_phase3plus"] == 50
    assert o["current"]["analysed_share_of_national_pct"] == 50.0
    assert [p["period_start"] for p in o["later_partial_analyses"]] == ["2026-01-01"]
    stale = F.acute_fi_situation(an[:2], today=date(2028, 1, 1))
    assert stale["eligible"] and stale["outputs"]["stale"] and not next(c for c in stale["checks"] if c["check"] == "recency")["passed"]
    assert not F.acute_fi_situation([], today=date(2026, 1, 1))["eligible"]


def test_timeline_lists_periods_and_missing_years():
    an = [A("current", date(2019, 3, 1), date(2019, 5, 31), 1, 10), A("current", date(2022, 3, 1), date(2022, 5, 31), 1, 10),
          A("projected", date(2022, 6, 1), date(2022, 8, 31), 2, 10)]
    o = F.assessment_timeline(an)["outputs"]
    assert len(o["periods"]) == 3 and o["years_without_current_analysis"] == [2020, 2021]


def P(ind, v, y0, y1=None, ds="d", flags=()):
    return F.Point(ind, v, date(y0, 1, 1), date(y1 or y0, 12, 31), ds, "x", "%", f"{ind}{y0}", None, list(flags))


def test_profile_keeps_survey_and_modelled_apart():
    latest = {"stunting_prevalence": P("stunting_prevalence", 36.8, 2019),
              "stunting_prevalence_modelled": P("stunting_prevalence_modelled", 35.5, 2024),
              "fies_moderate_severe_prevalence": P("fies_moderate_severe_prevalence", 60.1, 2023, 2025)}
    r = F.nutrition_diet_profile(latest, {"stunting_prevalence_modelled": P("stunting_prevalence_modelled", 37.0, 2019)})
    rows = {x["indicator"]: x for x in r["outputs"]["rows"]}
    assert r["eligible"] and rows["stunting_prevalence"]["latest"]["period"] == "2019"
    assert rows["stunting_prevalence_modelled"]["latest"]["value"] == 35.5 and rows["stunting_prevalence_modelled"]["change"] == -1.5
    assert rows["fies_moderate_severe_prevalence"]["latest"]["period"] == "2023-2025"
    assert not F.nutrition_diet_profile({"stunting_prevalence": latest["stunting_prevalence"]})["eligible"]


def test_comparison_places_windows_on_their_middle_year_and_drops_partial_analyses():
    series = {"acute_fi_phase3plus_share": [P("acute_fi_phase3plus_share", 8.0, 2023), P("acute_fi_phase3plus_share", 40.0, 2024, flags=["partial_area_coverage"])],
              "fies_moderate_severe_prevalence": [P("fies_moderate_severe_prevalence", 74.8, 2022, 2024)],
              "undernourishment_prevalence": [P("undernourishment_prevalence", 20.8, 2022, 2024)]}
    r = F.source_comparison(series, years=[2021, 2022, 2023, 2024])
    t = {row["measure"]: row["cells"] for row in r["outputs"]["table"]}
    assert r["eligible"] and set(t["fies_moderate_severe_prevalence"]) == {"2023"}
    assert set(t["acute_fi_phase3plus_share"]) == {"2023"}  # the partial 2024 analysis is left out
    assert "never averaged" in r["language_rule"]
    # the table ends on the last year it can fill: not the partial 2024 analysis, not the end of a 2022-2024 window
    assert F.comparison_last_year(series, 2026) == 2023
    assert F.comparison_last_year({}, 2026) == 2026


# ------------------------------------------------------------------ products over the database and the API
def test_m1_products_over_observations_and_api(client, db):
    assert run_ingestion("fsnwg-cadre-harmonise", "AFRICA",
                         adapter=fixture(FsnwgCadreHarmonise, workbook(base_rows()), ".xlsx"))["status"] == "succeeded"
    assert run_ingestion("faostat-bulk-fs", "AFRICA", adapter=fixture(FaostatFoodSecurity, fs_file(), ".zip"))["status"] == "succeeded"
    with session_scope() as s:
        res = fs.country_summary(s, "NGA", today=date(2026, 12, 15))
    sit = res["acute_fi_situation"]["outputs"]
    assert res["acute_fi_situation"]["eligible"] and sit["current"]["period_end"] == "2025-12-31"
    assert sit["current"]["phase3plus"] == 300 and sit["current"]["population_analysed"] == 2000
    assert sit["projected"]["period_start"] == "2026-06-01" and sit["later_partial_analyses"]
    assert res["assessment_timeline"]["eligible"] and res["source_comparison"]["eligible"]
    assert not res["nutrition_diet_profile"]["eligible"]  # no nutrition series loaded
    body = client.get(f"{API}/food-security/NGA/summary").json()
    assert body["acute_fi_situation"]["outputs"]["current"]["share_phase3plus_pct"] == 15.0
    assert client.get(f"{API}/food-security/XXX/summary").status_code == 404
    assert client.post(f"{API}/products/acute_fi_situation/run", json={"iso3": "NGA"}).status_code == 401
    make_user("analyst")
    h = token(client, "analyst")
    run = client.post(f"{API}/products/source_comparison/run", json={"iso3": "NGA"}, headers=h).json()
    assert run["status"] == "accepted" and run["product_id"] == "source_comparison"
    with session_scope() as s:
        pr = s.get(ProductRun, run["id"])
        assert pr.module_id == "M1" and pr.params["iso3"] == "NGA"
    products = {p["id"]: p for p in client.get(f"{API}/products").json()}
    assert all(products[p]["module_id"] == "M1" for p in fs.M1_PRODUCTS)
