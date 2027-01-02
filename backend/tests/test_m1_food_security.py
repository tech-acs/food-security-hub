"""M1: FAOSTAT food security and healthy-diet adapters, and the four M1 products over persisted observations."""
import io
import json
import zipfile
from datetime import date

import pandas as pd
from sqlalchemy import select

from app.adapters.faostat_fs import FaostatFoodSecurity, FaostatHealthyDiet
from app.adapters.worldbank import WdiPopulation
from app.analytics import food_security as F
from app.db import session_scope
from app.models import Observation, ProductRun, ProductRunInput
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

    def r(m49, item, elem, unit, a, af, b, bf, y="", yf=""):
        return dict(zip(cols, [1, f"'{m49}", "x", item, "item", elem, "Value", unit, a, af, "", b, bf, "", y, yf]))

    def sexes(item, unit, f, m):  # women and men, latest window only, value with its interval
        v, lo, hi = ("6121", "61211", "61212") if unit == "%" else ("6132", "61321", "61322")
        return [r(566, f"{item}{g}", e, unit, "", "", x, "E") for g, t in (("F", f), ("M", m)) for e, x in zip((v, lo, hi), t)]
    return _zip("Food_Security_Data_E_Africa.csv", pd.DataFrame([
        r(566, "210041", "6121", "%", "19.3", "E", "20.8", "E"),
        r(480, "210041", "6121", "%", "<2.5", "E", "<2.5", "E"),  # Mauritius: below the reporting threshold
        r(566, "210011", "6132", "million No", "42.0", "E", "45.2", "E"),
        r(566, "210091", "6121", "%", "73.9", "E", "74.8", "E"),
        r(566, "210091", "61211", "%", "70.1", "", "71.0", ""),
        r(566, "210091", "61212", "%", "77.0", "", "78.1", ""),
        r(566, "210401", "6121", "%", "", "Q", "24.3", "E"),  # suppressed in one window
        r(566, "210081", "6132", "million No", "165.0", "E", "171.5", "E"),
        r(566, "210081", "61321", "million No", "158.0", "E", "164.0", "E"),
        r(566, "210081", "61322", "million No", "172.0", "E", "179.0", "E"),
        *sexes("210091", "%", ("75.0", "71.0", "79.0"), ("74.0", "70.0", "78.0")),
        *sexes("210081", "million No", ("47.0", "44.5", "49.5"), ("46.4", "43.9", "48.9")),
        r(566, "21042", "6121", "%", "", "", "", "", "12.9", "X"),  # obesity: one value per calendar year
        r(566, "210420", "6132", "million No", "", "", "", "", "14.6", "X"),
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
    assert r["status"] == "succeeded" and r["stats"]["inserted"] == 18, r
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
        number = _one(s, "fies_moderate_severe_people", start=date(2022, 1, 1))[0]
        assert number.value == 171.5e6 and number.uncertainty["lower_bound"] == 164e6
        # women and men have their own indicator, each its own row and lineage key; the national series is untouched
        sex = {o.attrs["group"]: o for o in _one(s, "fies_moderate_severe_prevalence_by_sex")}
        assert {g: o.value for g, o in sex.items()} == {"F": 75.0, "M": 74.0} and sex["F"].upstream_key != sex["M"].upstream_key
        assert len(_one(s, "fies_moderate_severe_prevalence")) == 2
        obese = _one(s, "adult_obesity_prevalence")[0]
        assert obese.value == 12.9 and (obese.period_start, obese.period_end) == (date(2023, 1, 1), date(2023, 12, 31))
        assert obese.evidence_type == "modelled_estimate" and "WHO" in obese.original_provider
        assert "external_organization_figure" in obese.quality_flags and _one(s, "obese_adults")[0].value == 14.6e6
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
    # 15 December 2026: both reference periods have ended, so neither is the current situation
    assert o["current"]["assessment_type"] == "current_analysis" and o["current"]["validity"] == "historical"
    assert o["projected"]["assessment_type"] == "projection" and o["projected"]["validity"] == "expired_projection"
    assert o["current"]["coverage"] == "partial"  # 1,000 of 2,000 people: half the country
    assert o["current"]["evidence_age_days"] == 349
    assert o["status"] == "none_valid" and o["valid_now"] is None and o["upcoming"] is None
    assert not next(c for c in r["checks"] if c["check"] == "validity")["passed"]
    assert o["later_partial_analyses"][0]["coverage"] == "partial"
    # in July 2026 the projection of the usual area is in force; the partial re-analysis's projection never is
    live = F.acute_fi_situation(an, today=date(2026, 7, 1), national_population=1100)["outputs"]
    assert live["status"] == "valid" and live["valid_now"]["assessment_type"] == "projection"
    assert live["valid_now"]["phase3plus"] == 150 and live["valid_now"]["validity"] == "active"
    assert live["current"]["coverage"] == "full" and live["projected"]["validity"] == "active"
    # between the two: nothing in force, the projection is upcoming; no national population: coverage unknown
    ahead = F.acute_fi_situation(an[:2], today=date(2026, 1, 15))["outputs"]
    assert ahead["status"] == "none_valid" and ahead["upcoming"]["period_start"] == "2026-06-01"
    assert ahead["current"]["coverage"] == "unknown" and ahead["current"]["evidence_age_days"] == 15
    during = F.acute_fi_situation(an[:2], today=date(2025, 10, 1))["outputs"]
    assert during["valid_now"]["assessment_type"] == "current_analysis" and during["current"]["validity"] == "active"
    assert during["current"]["evidence_age_days"] == 0
    assert not F.acute_fi_situation([], today=date(2026, 1, 1))["eligible"]


def test_population_of_the_analysis_own_year():
    pop = {2019: 90.0, 2021: 100.0, 2025: 120.0}
    f = F.population_for
    assert f(pop, date(2021, 5, 1), date(2021, 6, 30)) == (100.0, 2021)
    # a period spanning two years: the year its middle falls in
    assert f(pop | {2020: 95.0}, date(2020, 7, 1), date(2021, 1, 31)) == (95.0, 2020)
    assert f(pop | {2020: 95.0}, date(2020, 11, 1), date(2021, 4, 30)) == (100.0, 2021)
    # no value for the year: the nearest, the earlier on a tie; before and after the years held, the first and last
    assert f(pop, date(2024, 1, 1), date(2024, 12, 31)) == (120.0, 2025)
    assert f(pop, date(2020, 3, 1), date(2020, 5, 31)) == (90.0, 2019)
    assert f(pop, date(2023, 3, 1), date(2023, 5, 31)) == (100.0, 2021)
    assert f(pop, date(2027, 6, 1), date(2027, 8, 31)) == (120.0, 2025)
    assert f(pop, date(2014, 1, 1), date(2014, 5, 31)) == (90.0, 2019)
    assert f(110.0, date(2021, 5, 1), date(2021, 6, 30)) == (110.0, None)
    assert f(None, date(2021, 5, 1), date(2021, 6, 30)) == (None, None)
    assert f({}, date(2021, 5, 1), date(2021, 6, 30)) == (None, None)


def test_coverage_is_judged_against_the_analysis_own_year():
    today, pop = date(2026, 12, 31), {2021: 100.0, 2025: 112.0}
    old, new = A("current", date(2021, 5, 1), date(2021, 6, 30), 20, 84), A("current", date(2025, 5, 1), date(2025, 6, 30), 20, 94)
    own = old.out(pop, today)
    assert (own["analysed_share_of_national_pct"], own["national_population_year"], own["coverage"]) == (84.0, 2021, "full")
    latest = old.out(112.0, today)
    assert (latest["analysed_share_of_national_pct"], latest["national_population_year"], latest["coverage"]) == (75.0, None, "partial")
    none = old.out({}, today)
    assert none["coverage"] == "unknown" and "national_population_year" not in none
    # the population at the top of the output is the one the latest current analysis is compared with
    o = F.acute_fi_situation([old, A("projected", date(2025, 7, 1), date(2025, 9, 30), 25, 95)], today=today,
                             national_population=pop)["outputs"]
    assert (o["national_population"], o["national_population_year"]) == (100.0, 2021)
    assert o["projected"]["national_population_year"] == 2025
    # the same real coverage four years apart is the same class, so the pair stays comparable on that count
    for a in (old, new):
        a.area_keys = frozenset({"x"})
    p = F.assessment_timeline([old, new], today, pop)["outputs"]["periods"]
    assert [d["national_population_year"] for d in p] == [2021, 2025] and [d["coverage"] for d in p] == ["full", "full"]
    assert "coverage_changed" not in p[1]["comparability"]["reasons"]
    assert "coverage_changed" in F.assessment_timeline([old, new], today, 112.0)["outputs"]["periods"][1]["comparability"]["reasons"]


def _coverage_reason(before, after, population=1000.0, flags=((), ())):
    """Whether two periods analysing these shares (%) of the population differ in coverage, and their classes."""
    a = [A("current", date(y, 1, 1), date(y, 5, 31), 1, share * 10, flags=list(f))
         for y, share, f in zip((2024, 2025), (before, after), flags)]
    p = F.assessment_timeline(a, date(2026, 12, 31), population)["outputs"]["periods"]
    return "coverage_changed" in p[1]["comparability"]["reasons"], [d["coverage"] for d in p]


def test_crossing_the_coverage_line_is_a_change_only_beyond_the_tolerance():
    from app.analytics import validity as V
    from app.analytics.registry import PRODUCTS
    assert F.COMPARABLE_COVERAGE_CHANGE_PP == 5.0 and V.FULL_COVERAGE_MIN_PCT == 80.0
    assert _coverage_reason(80.4, 79.6) == (False, ["full", "partial"])
    assert _coverage_reason(60, 85) == (True, ["partial", "full"])
    # exactly the tolerance is not a change, in either direction and whatever the floating point makes of it
    for low in (75.0, 75.1, 76.3, 77.4, 78.2, 79.9):
        assert _coverage_reason(low, round(low + 5, 1)) == (False, ["partial", "full"]), low
        assert _coverage_reason(round(low + 5, 1), low) == (False, ["full", "partial"]), low
        assert _coverage_reason(low, round(low + 5.1, 1)) == (True, ["partial", "full"]), low
    # the same class is never a change of coverage, however far the share moved
    assert _coverage_reason(82, 99) == (False, ["full", "full"])
    # the policy and the product state the same tolerance
    tolerance = f"{F.COMPARABLE_COVERAGE_CHANGE_PP:g} percentage points"
    assert tolerance in V.POLICY["acute"]["coverage_change"] and tolerance in F.COMPARABILITY_RULE
    assert tolerance in PRODUCTS["assessment_timeline"]["method"] and V.POLICY_VERSION == "m1-validity/1.2.0"


def test_without_a_share_another_coverage_class_is_a_change():
    partial = {"coverage": "partial", "analysed_share_of_national_pct": 79.0}
    unknown = {"coverage": "unknown"}
    a, b = A("current", date(2024, 1, 1), date(2024, 5, 31), 1, 100), A("current", date(2025, 1, 1), date(2025, 5, 31), 1, 100)
    assert "coverage_changed" in F.comparability(b, unknown, a, partial)["reasons"]
    assert "coverage_changed" in F.comparability(b, partial, a, unknown)["reasons"]
    assert "coverage_changed" not in F.comparability(b, unknown, a, unknown)["reasons"]
    # no national population at all: a period flagged partial by the source against one that is not
    assert _coverage_reason(80, 80, None, ((), ("partial_area_coverage",))) == (True, ["unknown", "partial"])


def test_runs_record_the_population_observations_they_used(db):
    assert run_ingestion("fsnwg-cadre-harmonise", "AFRICA",
                         adapter=fixture(FsnwgCadreHarmonise, workbook(base_rows()), ".xlsx"))["status"] == "succeeded"
    doc = json.dumps([{"page": 1, "pages": 1, "lastupdated": "2026-11-11"},
                      [{"countryiso3code": "NGA", "date": str(y), "value": 1000 + y, "obs_status": ""} for y in range(2010, 2026)]])
    assert run_ingestion("wb-wdi-population", "AFRICA", adapter=fixture(WdiPopulation, doc.encode(), ".json"))["status"] == "succeeded"
    today = date(2026, 12, 15)
    with session_scope() as s:
        for pid in ("acute_fi_situation", "assessment_timeline"):
            _, res, inputs = fs.compute(s, pid, "NGA", today)
            o = res["outputs"]
            shown = o["periods"] if pid == "assessment_timeline" else [o["current"], o["projected"], *o["later_partial_analyses"]]
            years = {a["national_population_year"] for a in shown if a}
            assert [x.period_start.year for r, x in inputs if r == "national_population"] == sorted(years)
            run = fs.run_product(s, pid, "NGA", today=today)
            used = s.scalars(select(ProductRunInput.value_used).where(ProductRunInput.run_id == run.id,
                                                                      ProductRunInput.role == "national_population")).all()
            assert sorted(used) == [1000 + y for y in sorted(years)]
        per = {a["period_start"]: a["national_population_year"] for a in fs.overview(s, today)["acute"]["NGA"]["analyses"]}
        assert per and all(y == min(int(d[:4]), 2025) for d, y in per.items())


def test_landing_map_judges_coverage_by_the_analysis_own_year(db, monkeypatch):
    from app.services import landing
    assert run_ingestion("fsnwg-cadre-harmonise", "AFRICA",
                         adapter=fixture(FsnwgCadreHarmonise, workbook(base_rows()), ".xlsx"))["status"] == "succeeded"
    monkeypatch.setattr(landing, "ACUTE_MAX_AGE_DAYS", 10_000)
    with session_scope() as s:
        a = fs.compute(s, "acute_fi_situation", "NGA", date(2026, 12, 15))[1]["outputs"]["current"]
    year, analysed = int(a["period_start"][:4]), a["population_analysed"]
    # 90% of its own year's population, 60% of a later one
    doc = json.dumps([{"page": 1, "pages": 1, "lastupdated": "2026-11-11"},
                      [{"countryiso3code": "NGA", "date": str(y), "value": round(analysed / k), "obs_status": ""}
                       for y, k in ((year, 0.9), (year + 1, 0.6))]])
    r = run_ingestion("wb-wdi-population", "AFRICA", adapter=fixture(WdiPopulation, doc.encode(), ".json"))
    assert r["status"] == "succeeded" and r["stats"]["inserted"] == 2, r
    with session_scope() as s:
        layer = next(x for x in landing.map_layers(s)["layers"] if x["id"] == "phase3")
    assert layer["countries"]["NGA"]["period_start"] == a["period_start"]


def test_validity_policy_attributes_are_independent():
    from app.analytics import validity as V
    d = date(2026, 12, 17)
    assert V.acute_validity("current", "2025-09-01", "2025-12-31", d) == "historical"
    assert V.acute_validity("projected", "2026-06-01", "2026-08-31", d) == "expired_projection"
    assert V.acute_validity("projected", "2027-06-01", "2027-08-31", d) == "upcoming"
    assert V.acute_validity("current", "2026-10-01", "2026-12-31", d) == "active"
    assert V.acute_validity("projected", "2026-12-17", "2026-12-17", d) == "active"
    assert V.acute_coverage([], 91.8) == "full" and V.acute_coverage(["partial_area_coverage"], 91.8) == "partial"
    assert V.acute_coverage([], 79.9) == "partial" and V.acute_coverage([], None) == "unknown"
    assert V.acute_coverage(["partial_area_coverage"], None) == "partial"


def test_a_tiny_phase_share_is_kept_not_rounded_to_zero():
    # Nigeria, projection June-August 2026: 10,277 people in Phase 5 of about 217 million analysed
    a = F.Analysis("projected", date(2026, 6, 1), date(2026, 8, 31), 36_100_000, 217_000_000, "Cadre Harmonisé", "c",
                   phases={"1": 120e6, "2": 60.9e6, "3": 33e6, "4": 3_089_723, "5": 10_277})
    o = a.out()
    assert 0 < o["phase_share_pct"]["5"] < 0.01 and o["phase_share_pct"]["5"] == 0.0047
    assert o["share_phase3plus_pct"] == 16.6359


def test_the_projection_in_force_is_read_not_an_earlier_expired_one():
    # Madagascar on 31 December 2026: the current analysis and a first projection have ended, a second one is in force
    an = [A("current", date(2026, 3, 1), date(2026, 5, 31), 2_572_569, 32_683_605, "May 2026"),
          A("projected", date(2026, 6, 1), date(2026, 9, 30), 2_124_101, 32_683_875, "May 2026"),
          A("projected", date(2026, 10, 1), date(2027, 2, 28), 3_722_457, 32_683_875, "May 2026")]

    def read(today):
        o = F.acute_fi_situation(an, today=today, national_population=33_000_000)["outputs"]
        items = F.key_findings(latest={}, earlier={}, acute=o, today=today)["items"]
        return o, {i["code"]: i for i in items}

    o, codes = read(date(2026, 12, 31))
    assert o["projected"] == o["valid_now"] and o["projected"]["phase3plus"] == 3_722_457
    assert o["change_phase3plus"] == 3_722_457 - 2_572_569
    rise = codes["acute_projected_rise"]
    assert rise["kind"] == "concern" and rise["params"]["pct"] == 44.7
    assert "acute_latest" in codes and "acute_projection_expired" not in codes
    # while the first projection runs, it is the one read
    assert read(date(2026, 7, 1))[0]["projected"]["phase3plus"] == 2_124_101
    # once both have ended nothing is forecast, and the result is as before
    o, codes = read(date(2027, 3, 15))
    assert o["status"] == "none_valid" and "acute_projection_expired" in codes and "acute_projected_rise" not in codes


def test_a_projection_in_force_is_said_even_when_it_changes_little():
    # Somalia on 31 December 2026: 4.8% above an analysis that has ended
    cur = A("current", date(2026, 7, 1), date(2026, 9, 30), 5_095_741, 19_442_156, "Aug 2026")
    proj = A("projected", date(2026, 10, 1), date(2026, 12, 31), 5_340_230, 19_442_156, "Nov 2026")

    def similar(today):
        o = F.acute_fi_situation([cur, proj], today=today, national_population=19_600_000)["outputs"]
        return [i for i in F.key_findings(latest={}, earlier={}, acute=o, today=today)["items"]
                if i["code"] == "acute_projected_similar"]

    [it] = similar(date(2026, 12, 31))
    assert it["kind"] == "finding" and it["params"]["pct"] == 4.8 and it["params"]["projected"] == 5_340_230
    assert not similar(date(2026, 9, 1))  # the current analysis is in force: it is the finding
    assert not similar(date(2027, 1, 1))  # expired


def test_an_expired_projection_is_history_not_a_concern():
    # Nigeria as read on 17 December 2026: the latest broadly covered analysis (September-December 2025) and the
    # projection after it (June-August 2026) have both ended, and a later partial re-analysis covers 2% of people
    an = [A("current", date(2025, 9, 1), date(2025, 12, 31), 27_200_000, 217_600_000, "Nov 2025"),
          A("projected", date(2026, 6, 1), date(2026, 8, 31), 36_100_000, 216_200_000, "Nov 2025"),
          A("current", date(2026, 1, 1), date(2026, 5, 31), 2_000_000, 4_800_000, "Mar 2026", ["partial_area_coverage"])]
    acute = F.acute_fi_situation(an, today=date(2026, 12, 17), national_population=237_000_000)["outputs"]
    assert acute["current"]["coverage"] == "full" and acute["status"] == "none_valid"
    r = F.key_findings(latest={}, earlier={}, acute=acute, today=date(2026, 12, 17))
    codes = [(i["kind"], i["code"]) for i in r["items"]]
    assert ("finding", "acute_latest") in codes and ("finding", "acute_current") not in codes
    assert ("limitation", "acute_projection_expired") in codes and ("limitation", "acute_none_valid") in codes
    assert not any(c in ("acute_projected_rise", "acute_projected_fall") for _, c in codes)
    assert r["counts"]["concern"] == 0
    latest = next(i for i in r["items"] if i["code"] == "acute_latest")["params"]
    assert latest["validity"] == "historical" and latest["people"] == 27_200_000
    # read in July 2026 the same projection is in force, and its rise is a concern
    july = F.acute_fi_situation(an, today=date(2026, 7, 1), national_population=237_000_000)["outputs"]
    r = F.key_findings(latest={}, earlier={}, acute=july, today=date(2026, 7, 1))
    assert any(i["code"] == "acute_projected_rise" and i["kind"] == "concern" for i in r["items"])
    assert any(i["code"] == "acute_latest" for i in r["items"])  # the analysis itself has still ended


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
    # the full classification: people by household phase, 3+ and 4+, and areas by official area phase
    cur = body["acute_fi_situation"]["outputs"]["current"]
    assert cur["phases"] == {"1": 1200, "2": 500, "3": 250, "4": 50, "5": 0, "3+": 300, "4+": 50}
    assert cur["phase_share_pct"]["4+"] == 2.5 and cur["phase_share_pct"]["1"] == 60.0
    assert cur["areas_by_phase"] == {"1": 0, "2": 0, "3": 2, "4": 0, "5": 0} and cur["famine_areas"] == 0
    assert cur["highest_area_phase"] == 3 and cur["areas_analysed"] == 2
    ov = client.get(f"{API}/food-security/overview").json()
    nga = ov["acute"]["NGA"]["analyses"]
    assert all("phases" in a and "areas_by_phase" in a for a in nga)
    # area table: official area phase as published, never drawn (no boundaries in the source)
    ar = client.get(f"{API}/food-security/NGA/areas", params={"situation": "current", "period_start": "2025-09-01",
                                                             "period_end": "2025-12-31"}).json()
    assert [a["area"] for a in ar["areas"]] == ["Maiduguri", "Damaturu"] and ar["boundaries"] is None
    assert ar["areas"][0]["phase_class"] == 3 and ar["areas"][0]["phase3plus"] == 200
    assert ar["areas"][0]["share_phase3plus_pct"] == 20.0 and ar["areas"][0]["pcode"] == "Maiduguri"
    assert client.get(f"{API}/food-security/NGA/areas", params={"situation": "current", "period_start": "2020-01-01",
                                                               "period_end": "2020-12-31"}).status_code == 404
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


# ------------------------------------------------------------------ cross-country view and key findings
def test_measures_have_increasing_breaks_and_known_basis():
    assert len(F.MEASURE_IDS) == len(set(F.MEASURE_IDS))
    for m in F.MEASURES:
        assert m["breaks"] == sorted(m["breaks"]) and len(m["breaks"]) == 4, m["id"]
        assert m["basis"] in {"hub", "who_unicef", "fao_hunger_map"} and m["worse"] in {"up", "down", None}
    assert set(F.TREND_RULES) | set(F.NOT_OUTCOMES) <= set(F.MEASURE_IDS) and set(F.WHO_CLASSES) <= set(F.MEASURE_IDS)


def test_key_findings_codes_and_order():
    pou, stunt, cost = "undernourishment_prevalence", "stunting_prevalence_modelled", "healthy_diet_cost_ppp"
    latest = {pou: P(pou, 30.0, 2023, 2025), stunt: P(stunt, 32.0, 2024), cost: P(cost, 4.6, 2024),
              "wasting_prevalence": P("wasting_prevalence", 8.0, 2016),
              "fies_severe_prevalence": P("fies_severe_prevalence", 2.5, 2023, 2025, flags=["below_threshold"])}
    earlier = {pou: P(pou, 25.0, 2018, 2020), stunt: P(stunt, 36.0, 2019), cost: P(cost, 3.5, 2019)}
    acute = {"current": {"phase3plus": 1000, "share_phase3plus_pct": 10.0, "period_start": "2025-10-01",
                         "period_end": "2025-12-31", "classification_system": "Cadre Harmonisé",
                         "analysed_share_of_national_pct": 60.0},
             "projected": {"phase3plus": 1500, "period_start": "2027-06-01", "period_end": "2027-08-31",
                           "validity": "upcoming"},
             "status": "none_valid", "later_partial_analyses": []}
    r = F.key_findings(latest=latest, earlier=earlier, acute=acute, today=date(2026, 12, 15))
    codes = [(i["kind"], i["code"], i["measure"]) for i in r["items"]]
    assert ("concern", "acute_projected_rise", "acute_fi_phase3plus") in codes
    assert ("concern", "worsening", pou) in codes and ("finding", "improving", stunt) in codes
    assert ("concern", "who_class", stunt) in codes  # 32% stunting: very high
    assert next(i for i in r["items"] if i["code"] == "who_class")["params"]["level"] == "very_high"
    assert not any(m == cost for _, _, m in codes)  # the cost of a diet is Module 3's, not an outcome in people
    assert ("limitation", "acute_partial_coverage", "acute_fi_phase3plus") in codes
    assert ("limitation", "survey_old", "wasting_prevalence") in codes
    below = next(i for i in r["items"] if i["code"] == "below_threshold")
    assert below["params"]["measures"] == ["fies_severe_prevalence"]
    kinds = [i["kind"] for i in r["items"]]
    assert kinds == sorted(kinds, key=["concern", "finding", "limitation"].index)
    assert r["counts"]["concern"] == 3 and "no model" in r["rules"]
    rise = next(i for i in r["items"] if i["code"] == "acute_projected_rise")
    assert rise["params"]["pct"] == 50.0
    assert ("finding", "acute_latest", "acute_fi_phase3plus") in codes  # no validity given: not in force
    assert ("limitation", "acute_none_valid", "acute_fi_phase3plus") in codes
    none = F.key_findings(latest={}, earlier={}, acute=None, today=date(2026, 12, 15))
    missing = next(i for i in none["items"] if i["code"] == "missing")["params"]["measures"]
    assert missing[0] == "acute_fi_phase3plus" and len(missing) == len(F.MEASURE_IDS) - 1 - len(F.NOT_OUTCOMES)
    assert not set(missing) & set(F.NOT_OUTCOMES)


FEWS = {"highest_phase": 3, "period_start": "2026-10-01", "period_end": "2026-10-31", "ended": True,
        "people": {"month": "2026-01-01", "low": 8e6, "high": 8_999_999}, "observation_ids": ["map", "range"]}


def _fews_findings(acute, fews, today):
    items = F.key_findings(latest={}, earlier={}, acute=acute, today=today, fews_net=fews)["items"]
    return items, {i["code"]: i for i in items if i["code"].startswith("fews_net")}


def test_fews_net_speaks_only_when_no_ch_ipc_assessment_is_in_force():
    an = [A("current", date(2025, 9, 1), date(2025, 12, 31), 100, 1000), A("projected", date(2026, 6, 1), date(2026, 8, 31), 150, 1000)]
    at = lambda d: F.acute_fi_situation(an, today=d, national_population=1100)["outputs"]  # noqa: E731
    # CH/IPC in force: the findings are the same with and without FEWS NET
    july = date(2026, 7, 1)
    items, fews = _fews_findings(at(july), FEWS, july)
    assert not fews and items == _fews_findings(at(july), None, july)[0]
    # none in force, FEWS NET running: one finding with its evidence, and the CH/IPC items as before
    october = date(2026, 10, 15)
    items, fews = _fews_findings(at(october), FEWS | {"ended": False}, october)
    assert list(fews) == ["fews_net_current"]
    f = fews["fews_net_current"]
    assert f["kind"] == "finding" and f["measure"] is None and f["observation_ids"] == ["map", "range"]
    assert f["params"] == {"phase": 3, "period_start": "2026-10-01", "period_end": "2026-10-31", "ended": False,
                           "month": "2026-01-01", "low": 8e6, "high": 8_999_999}
    without = _fews_findings(at(october), None, october)[0]
    assert [i for i in items if i is not f] == without and "acute_none_valid" in {i["code"] for i in without}
    # none in force and FEWS NET ended: the finding, plus a limitation
    december = date(2026, 12, 31)
    items, fews = _fews_findings(at(december), FEWS, december)
    assert {c: i["kind"] for c, i in fews.items()} == {"fews_net_current": "finding", "fews_net_ended": "limitation"}
    assert fews["fews_net_ended"]["params"] == {"period_end": "2026-10-31"}
    assert "acute_none_valid" in {i["code"] for i in items}
    # a recent range without a current map: a finding of its own code, with no phase
    alone = FEWS | {"highest_phase": None, "period_start": "2026-11-01", "period_end": "2026-11-30", "observation_ids": ["range"],
                    "people": {"month": "2026-11-01", "low": 21e6, "high": 21_999_999}}
    _, fews = _fews_findings(at(december), alone, december)
    assert set(fews) == {"fews_net_range", "fews_net_ended"}
    p = fews["fews_net_range"]["params"]
    assert (p["phase"], p["month"], p["low"], p["high"]) == (None, "2026-11-01", 21e6, 21_999_999)
    assert fews["fews_net_range"]["observation_ids"] == ["range"]
    # no CH/IPC analysis at all is not in force either; a map without a range gives no range
    _, fews = _fews_findings(None, FEWS | {"people": None, "observation_ids": ["map"]}, december)
    assert fews["fews_net_current"]["params"]["low"] is None and fews["fews_net_current"]["observation_ids"] == ["map"]


def test_overview_and_summary_findings_over_the_api(client, db):
    assert run_ingestion("fsnwg-cadre-harmonise", "AFRICA",
                         adapter=fixture(FsnwgCadreHarmonise, workbook(base_rows()), ".xlsx"))["status"] == "succeeded"
    body = client.get(f"{API}/food-security/overview").json()
    assert "_points" not in body and len(body["countries"]) >= 54
    assert {m["id"] for m in body["measures"]} == set(F.MEASURE_IDS)
    assert body["acute"]["NGA"]["analyses"] and "undernourishment_prevalence" not in body["series"]
    # a new load changes the data fingerprint: the cached overview is not served
    assert run_ingestion("faostat-bulk-fs", "AFRICA", adapter=fixture(FaostatFoodSecurity, fs_file(), ".zip"))["status"] == "succeeded"
    body = client.get(f"{API}/food-security/overview").json()
    nga = body["series"]["undernourishment_prevalence"]["NGA"]
    assert [p["v"] for p in nga] == [19.3, 20.8] and nga[-1]["y"] == 2023 and nga[-1]["p"] == "2022-2024"
    assert body["freshness"]["undernourishment_prevalence"]["NGA"]
    mus = body["series"]["undernourishment_prevalence"]["MUS"][-1]
    assert mus["v"] == 2.5 and "below_threshold" in mus["f"]
    s = client.get(f"{API}/food-security/NGA/summary?group=sro_west").json()
    # the number beside a share is the published one, with its period
    assert (s["people"]["undernourishment_prevalence"]["v"], s["people"]["undernourishment_prevalence"]["p"]) == (45.2e6, "2022-2024")
    assert s["people"]["fies_moderate_severe_prevalence"]["lo"] == 164e6 and "wasting_prevalence" not in s["people"]
    assert s["people"]["adult_obesity_prevalence"]["p"] == "2023" and "fies_severe_prevalence" not in s["people"]
    sex = s["fies_by_sex"]
    assert [x["measure"] for x in sex] == ["fies_moderate_severe_prevalence"]  # severe: none published, so none shown
    assert sex[0]["period"] == "2022-2024" and sex[0]["women"]["share"]["value"] == 75.0
    assert sex[0]["men"]["people"]["lower"] == 43.9e6 and sex[0]["women"]["people"]["observation_id"]
    assert client.get(f"{API}/food-security/MUS/summary").json()["fies_by_sex"] == []
    assert "benchmark" not in s["findings"]  # countries are compared in Module 8 only
    assert any(i["code"] in ("acute_current", "acute_latest") for i in s["findings"]["items"])
    assert body["validity_policy"]["acute"]["applicability"] == "reference_period"
    assert {"validity", "coverage", "assessment_type"} <= set(body["acute"]["NGA"]["analyses"][0])
    assert [p["v"] for p in s["series"]["undernourishment_prevalence"]] == [19.3, 20.8]
    assert client.get(f"{API}/food-security/NGA/summary?group=nope").status_code == 404
    default = client.get(f"{API}/food-security/NGA/summary").json()
    assert default == s  # the group changes nothing since 2027-01; old links still answer
    # national population for every country that has one, CH or not (population-weighted group estimates)
    doc = json.dumps([{"page": 1, "pages": 1, "lastupdated": "2026-11-11"},
                      [{"countryiso3code": "ETH", "date": "2025", "value": 135472051, "obs_status": ""}]]).encode()
    assert run_ingestion("wb-wdi-population", "AFRICA", adapter=fixture(WdiPopulation, doc, ".json"))["status"] == "succeeded"
    body = client.get(f"{API}/food-security/overview").json()
    assert body["population"]["ETH"] == {"v": 135472051, "y": 2025} and "ETH" not in body["acute"]


def test_readiness_counts_results_computed_on_request_with_reasons(client, db):
    """M1 products are never persisted: readiness evaluates them for every member State, as the dashboard does,
    and says which countries are eligible, why the others are not, when, by which method and input versions."""
    assert run_ingestion("fsnwg-cadre-harmonise", "AFRICA",
                         adapter=fixture(FsnwgCadreHarmonise, workbook(base_rows()), ".xlsx"))["status"] == "succeeded"
    body = client.get(f"{API}/modules/M1").json()
    r = {p["id"]: p["readiness"] for p in body["products"]}
    a = r["acute_fi_situation"]
    assert a["stage"] == "eligible_result" and a["eligible_results"] >= 1
    ev = a["evaluation"]
    assert ev["mode"] == "on_request" and ev["eligible"] == len(ev["eligible_countries"]) >= 1
    assert "NGA" in ev["eligible_countries"] and ev["countries_evaluated"] == ev["eligible"] + ev["ineligible"]
    assert ev["ineligible"] == 0  # countries with no CH/IPC analysis have no input; they are not "ineligible"
    assert ev["method_version"] == "1.3.0" and ev["validity_policy"].startswith("m1-validity/")
    assert ev["last_calculated"] and ev["review_status"].startswith("not_reviewed")
    assert ev["publication_status"].startswith("not_published")
    assert [v["dataset_id"] for v in ev["input_versions"]] == ["fsnwg-cadre-harmonise"]
    assert ev["input_versions"][0]["releases"] >= 1
    # the CH periods have ended: the validity check fails, which is reported without making the result ineligible
    assert ev["failed_checks"].get("validity", 0) >= 1
    for bad in r["source_comparison"]["evaluation"]["ineligible_countries"]:
        assert bad["failed_checks"] or bad["gaps"]
    # cached per data fingerprint: a second call returns the same calculation time
    again = client.get(f"{API}/modules/M1").json()
    assert next(p for p in again["products"] if p["id"] == "acute_fi_situation")["readiness"]["evaluation"][
        "last_calculated"] == ev["last_calculated"]
