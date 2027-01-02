"""The 24 December 2026 M1 release review (Nigeria): its acceptance tests on fixed figures and dates, the source
notices with their reviewer step, and the check that a published cycle is the one loaded."""
import json
from datetime import date
from pathlib import Path

from app.analytics import food_security as F
from app.analytics.subnational import aggregate
from app.analytics.validity import annotate, ended, in_force
from app.db import session_scope
from app.models import AuditEvent, User
from app.pipeline.runner import run_ingestion
from app.registry import nutrition_targets as NT
from app.registry.indicators import INDICATORS
from app.registry.source_notices import NOTICES
from app.services import notices
from sqlalchemy import select

from app.adapters.cadre_harmonise import FsnwgCadreHarmonise
from tests.test_api import make_user, token
from tests.test_cadre_harmonise import area, base_rows, fixture, workbook

CH = "nga-ch-2026-11"
NOV26 = (2026, 1, "Oct-Dec")
OCT_DEC_26 = (2026, 1, "Oct-Dec")
JUN_AUG_27 = (2027, 1, "Jun-Aug")


def an(situation, start, end, p3, pop, cycle="c", flags=()):
    return F.Analysis(situation, date.fromisoformat(start), date.fromisoformat(end), p3, pop, "Cadre Harmonisé", cycle,
                      list(flags), ["o"])


NEW_CYCLE = [an("current", "2025-09-01", "2025-12-31", 27_212_933, 217_933_704),
             an("current", "2026-10-01", "2026-12-31", 26_800_000, 214_200_000, "n"),
             an("projected", "2027-06-01", "2027-08-31", 33_500_000, 214_200_000, "n")]


def situation(on):
    return F.acute_fi_situation(NEW_CYCLE, today=date.fromisoformat(on), national_population=237_000_000)["outputs"]


def test_new_cycle_at_its_date_boundaries():
    o = situation("2026-12-24")
    assert o["status"] == "valid" and o["valid_now"]["period_start"] == "2026-10-01"
    assert o["projected"]["validity"] == "upcoming"
    # the day after the period: history, and the June-August projection is not carried into the months between
    for day in ("2027-01-01", "2027-03-15", "2027-05-31"):
        o = situation(day)
        assert o["status"] == "none_valid" and o["valid_now"] is None, day
        assert o["current"]["validity"] == "historical" and o["upcoming"]["period_start"] == "2027-06-01"
    for day in ("2027-06-01", "2027-08-31"):
        o = situation(day)
        assert o["valid_now"]["assessment_type"] == "projection", day
    o = situation("2027-09-01")
    assert o["status"] == "none_valid" and o["projected"]["validity"] == "expired_projection"


def test_an_analysis_published_before_its_period_does_not_replace_the_latest_evidence():
    o = situation("2026-09-15")
    assert o["current"]["period_start"] == "2025-09-01" and o["upcoming"]["period_start"] == "2026-10-01"


def test_upcoming_is_neither_in_force_nor_ended():
    a = annotate({"situation": "projected", "period_start": "2027-06-01", "period_end": "2027-08-31"}, date(2026, 12, 24))
    assert not in_force(a) and not ended(a)


def test_borno_september_december_2025_from_the_published_areas():
    areas = json.loads((Path(__file__).parent / "fixtures/ch_nga_borno_2025-09.json").read_text("utf8"))["areas"]
    r = aggregate("NGA", areas, {"NG008": "Borno"})
    u = r["units"]["NG008"]
    assert round(u["phases"]["3+"]) == 1_919_644 and round(u["population"]) == 5_916_357
    assert round(u["share_phase3plus_pct"], 1) == 32.4 and u["areas"] == 23
    assert len(r["special_groups"]) == len(areas) - 23  # displaced people stay outside the state figure


def test_expired_projection_gives_no_alert_and_keeps_its_10_277_people():
    a = an("projected", "2026-06-01", "2026-08-31", 36_120_304, 216_706_857)
    a.phases = {"1": 80_813_075, "2": 99_773_478, "3": 34_037_919, "4": 2_072_109, "5": 10_277}
    acute = F.acute_fi_situation([NEW_CYCLE[0], a], today=date(2026, 12, 24))["outputs"]
    assert acute["projected"]["phases"]["5"] == 10_277 and 0 < acute["projected"]["phase_share_pct"]["5"] < 0.01
    items = F.key_findings(latest={}, earlier={}, acute=acute, today=date(2026, 12, 24))["items"]
    assert not [i for i in items if i["kind"] == "concern"]
    assert "acute_projection_expired" in {i["code"] for i in items}


def test_one_target_definition_for_the_dictionary_and_the_page(client):
    d = next(i["definition"] for i in INDICATORS if i["id"] == "stunted_children_modelled")
    assert "40% fewer" in d and "half" not in d
    served = client.get("/api/v1/food-security/overview").json()["sdg_targets"]
    assert served["version"] == NT.VERSION and served["targets"] == NT.TARGETS
    t = {x["measure"]: x for x in served["targets"]}
    assert t["stunted_children_modelled"]["value"] == 0.6 and t["stunted_children_modelled"]["baselineYear"] == 2012
    assert t["stunted_children_modelled"]["prevalence_measure"] == "stunting_prevalence_modelled"
    for m in ("wasting_prevalence", "overweight_prevalence_modelled"):
        assert (t[m]["value"], t[m]["cmp"]) == (5, "lt")


def test_who_targets_added_in_2030_and_the_kampala_ones(client):
    ov = client.get("/api/v1/food-security/overview").json()
    t = {x["measure"]: x for x in ov["sdg_targets"]["targets"]}
    assert (t["anaemia_women_prevalence"]["value"], t["anaemia_women_prevalence"]["sdg"]) == (0.5, "2.2.3")
    assert t["low_birthweight_prevalence"]["value"] == 0.7 and t["low_birthweight_prevalence"]["sdg"] is None
    assert (t["exclusive_breastfeeding_rate"]["value"], t["exclusive_breastfeeding_rate"]["cmp"]) == (60, "ge")
    k = ov["kampala_targets"]
    assert (k["baseline_year"], k["target_year"], k["baseline_basis"]) == (2025, 2035, "eca_reading")
    kt = {x["measure"]: x for x in k["targets"]}
    assert all(x["baselineYear"] == 2025 and x["targetYear"] == 2035 and x["exactBaseline"] for x in k["targets"])
    assert {m for m, x in kt.items() if x["kind"] == "relative" and x["value"] == 0.75} == {
        "stunting_prevalence_modelled", "wasting_prevalence", "overweight_prevalence_modelled"}
    assert (kt["healthy_diet_unaffordable_pct"]["value"], kt["undernourishment_prevalence"]["value"]) == (40, 2.5)
    from app.analytics.food_security import MEASURE_IDS
    assert set(kt) <= set(MEASURE_IDS)  # every target is read on a series the page holds


def test_a_notice_is_public_only_after_a_reviewer_approves_it_as_read(client, monkeypatch):
    url = "/api/v1/food-security/NGA/notices"
    assert client.get(url).json()["notices"] == []
    assert client.get("/api/v1/food-security/NGA/summary").json()["notices"] == []
    for r in ("analyst", "reviewer"):
        make_user(r)
    rows = client.get(url, headers=token(client, "analyst")).json()["notices"]
    assert {n["id"] for n in rows} == {n["id"] for n in NOTICES if n["iso3"] == "NGA"}
    n = next(x for x in rows if x["id"] == CH)
    assert n["review"]["state"] == "pending"
    body = {"decision": "approved", "fingerprint": n["fingerprint"]}
    post = f"/api/v1/source-notices/{CH}/review"
    assert client.post(post, json=body).status_code == 401
    assert client.post(post, json=body, headers=token(client, "analyst")).status_code == 403
    h = token(client, "reviewer")
    assert client.post(post, json=body | {"fingerprint": "0" * 40}, headers=h).status_code == 409
    assert client.post("/api/v1/source-notices/nope/review", json=body, headers=h).status_code == 404
    assert client.post(post, json=body, headers=h).json()["review"]["state"] == "approved"
    (pub,) = client.get("/api/v1/food-security/NGA/summary").json()["notices"]
    assert pub["id"] == CH and pub["periods"][0]["phase3plus"] == 26_800_000
    assert "fingerprint" not in pub and "reviewer_id" not in pub["review"]
    with session_scope() as s:
        assert s.scalar(select(AuditEvent).where(AuditEvent.action == "source_notice.approved")).entity_id == CH
    # an edited entry needs a new review
    changed = [x | {"publisher": "edited"} if x["id"] == CH else x for x in NOTICES]
    monkeypatch.setattr(notices, "NOTICES", changed)
    assert client.get(url).json()["notices"] == []
    monkeypatch.setattr(notices, "NOTICES", NOTICES)
    assert client.post(post, json=body | {"decision": "withdrawn"}, headers=h).status_code == 200
    assert client.get(url).json()["notices"] == []


def load(rows):
    r = run_ingestion("fsnwg-cadre-harmonise", "AFRICA", adapter=fixture(FsnwgCadreHarmonise, workbook(rows), ".xlsx"))
    assert r["status"] == "succeeded", r


def new_cycle_rows(p3_current):
    m = 1_000_000
    return [area("NGA", "Borno", "Maiduguri", NOV26, "current", OCT_DEC_26, 214.2 * m,
                 (100 * m, 214.2 * m - 100 * m - p3_current, p3_current, 0, 0)),
            area("NGA", "Borno", "Maiduguri", NOV26, "projected", JUN_AUG_27, 214.2 * m,
                 (100 * m, 80.72 * m, 33.48 * m, 0, 0))]


def test_loading_the_cycle_retires_the_notice_and_reconciles_its_totals(client):
    load(base_rows())
    with session_scope() as s:
        (g,) = notices.release_gaps(s)
        assert len(g["missing"]) == 2 and not g["differ"]
        from app.ops import monitor
        assert any("not loaded" in i["message"] for i in monitor.ops_status(s)["issues"])
        n = next(x for x in notices.for_country(s, "NGA", internal=True) if x["id"] == CH)
        notices.review(s, CH, decision="approved", seen_fingerprint=n["fingerprint"], note=None, actor_id="u",
                       actor_role="reviewer")
        assert [x["id"] for x in notices.for_country(s, "NGA")] == [CH]
    load(base_rows() + new_cycle_rows(26_830_000))
    with session_scope() as s:
        assert notices.release_gaps(s) == [] and notices.for_country(s, "NGA") == []
        assert notices.duplicate_assessments(s, "NGA") == []
        # the older cycle is still held
        assert ("current", "2025-09-01", "2025-12-31") in notices._loaded_periods(s, "NGA")
        a = notices.availability(s, "NGA")
        assert a["latest_period"] == {"start": "2026-10-01", "end": "2026-12-31"} and a["last_import_at"]
    load(base_rows() + new_cycle_rows(20_000_000))
    with session_scope() as s:
        (g,) = notices.release_gaps(s)
        assert g["differ"] == ["current 2026-10-01 to 2026-12-31"] and not g["missing"]


def test_survey_notice_reads_jme_inclusion_from_the_data(db):
    with session_scope() as s:
        n = next(x for x in notices.for_country(s, "NGA", internal=True) if x["kind"] == "survey")
        assert n["jme"]["included"] is False
        by = {e["measure"]: e for e in n["survey"]["estimates"]}
        assert (by["stunting_prevalence"]["value"], by["wasting_prevalence"]["value"]) == (39.5, 8.4)


def test_every_notice_is_bilingual_linked_and_dated():
    assert len({n["id"] for n in NOTICES}) == len(NOTICES)
    for n in NOTICES:
        assert all(n[k]["en"] and n[k]["fr"] for k in ("title", "scope", "caveat")), n["id"]
        assert n["links"] and all(x["url"].startswith("https://") for x in n["links"])
        assert n["transcribed_from"] in ("document", "secondary")


def test_a_reviewer_limited_to_other_countries_cannot_approve(client, db):
    make_user("reviewer")
    with session_scope() as s:
        s.scalars(select(User).where(User.role == "reviewer")).one().country_scope = ["KEN"]
    r = client.post(f"/api/v1/source-notices/{CH}/review", headers=token(client, "reviewer"),
                    json={"decision": "approved", "fingerprint": "x"})
    assert r.status_code == 403


def test_phase_3_plus_is_one_figure_and_missing_detail_is_not_zero():
    # the source's total differs from the sum of its phases by one person: the headline and the phase table say the same
    a = an("current", "2025-08-01", "2026-02-28", 1_424_642, 15_091_000)
    a.phases = {"1": 7_669_895, "2": 5_996_434, "3": 1_413_656, "4": 10_987, "5": 0}
    o = a.out()
    assert o["phase3plus"] == o["phases"]["3+"] == 1_424_642 and o["share_phase3plus_pct"] == o["phase_share_pct"]["3+"]
    assert o["phases_complete"] and o["phases"]["5"] == 0  # a published zero stays a zero
    # Central African Republic, June 2016: a total and no detail, stored by the source as zeros
    b = an("current", "2016-06-01", "2016-08-31", 2_008_856, 5_053_330)
    b.phases = {k: 0 for k in "12345"}
    o = b.out()
    assert o["phases"] == {"1": None, "2": None, "3": None, "4": None, "5": None, "3+": 2_008_856, "4+": None}
    assert o["phase4plus"] is None and not o["phases_complete"] and o["phase_share_pct"]["4"] is None


def test_an_old_survey_is_one_limitation_however_many_measures_it_gave():
    def pt(mid, year, survey, ds="jme"):
        return F.Point(mid, 20.0, date(year, 1, 1), date(year, 12, 31), ds, "survey_estimate", "%", mid, survey=survey)
    latest = {"stunting_prevalence": pt("stunting_prevalence", 2019, "Mini DHS 2019"),
              "wasting_prevalence": pt("wasting_prevalence", 2019, "Mini  DHS, 2019"),
              "minimum_acceptable_diet_children": pt("minimum_acceptable_diet_children", 2019, "Mini DHS 2019", "iycf"),
              "overweight_prevalence": pt("overweight_prevalence", 2019, "MICS 2019"),  # another survey of that year
              "exclusive_breastfeeding_rate": pt("exclusive_breastfeeding_rate", 2024, "DHS 2024")}
    r = F.key_findings(latest=latest, earlier={}, acute=None, today=date(2027, 1, 2))
    old = [i for i in r["items"] if i["code"] == "survey_old"]
    assert [i["params"]["measures"] for i in old] == [
        ["stunting_prevalence", "wasting_prevalence", "minimum_acceptable_diet_children"], ["overweight_prevalence"]]
    assert len(old[0]["observation_ids"]) == 3 and old[0]["measure"] is None and old[1]["measure"] == "overweight_prevalence"
