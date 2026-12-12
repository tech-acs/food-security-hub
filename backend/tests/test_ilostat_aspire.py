"""ILOSTAT wages (minimum wage, average earnings) and World Bank ASPIRE social protection: one record per country,
indicator and year, local currency kept with ILO's own conversions as attributes, survey-year-only ASPIRE values."""
import json
from datetime import date

from sqlalchemy import select

from app.adapters.base import uses_africa_scope
from app.adapters.ilostat import IlostatWages
from app.adapters.worldbank import AspireSocialProtection
from app.db import session_scope
from app.models import Observation, ObservationRevision
from app.pipeline.runner import run_ingestion
from app.services.readiness import FAMILY_COMPONENTS
from tests.test_m6_baseline_climate import fixture

MW_COLS = "DATAFLOW,REF_AREA,FREQ,MEASURE,CUR,TIME_PERIOD,OBS_VALUE,OBS_STATUS,UNIT_MEASURE_TYPE,UNIT_MEASURE,UNIT_MULT," \
          "SOURCE,NOTE_SOURCE,NOTE_INDICATOR,NOTE_CLASSIF,DECIMALS,UPPER_BOUND,LOWER_BOUND"
EA_COLS = MW_COLS.replace("MEASURE,CUR", "MEASURE,SEX,CUR")


def mw(iso3, cur, year, value, note="Type of minimum wage: Occupational | KES: Kenyan shilling",
       note_source="Geographical coverage: Mavoko & Riuru & Limuru"):
    return (f"ILO:DF_EAR_INEE_CUR_NB(1.0),{iso3},A,EAR_INEE_NB,CUR_TYPE_{cur},{year},{value},,NB,CR,0,"
            f"ADM - Labour legislation,{note_source},{note},,2,,")


def ea(iso3, sex, cur, year, value, status=""):
    return (f"ILO:DF_EAR_EMTA_SEX_CUR_NB(1.0),{iso3},A,EAR_EMTA_NB,{sex},CUR_TYPE_{cur},{year},{value},{status},NB,CR,0,"
            f"LFS - National Labor Force Survey,Repository: ILO-STATISTICS - Micro data processing,ETB: Birr,,2,,")


def ilo_bundle(mw_rows, ea_rows, ea_cols=EA_COLS) -> bytes:
    return json.dumps([{"flow": "DF_EAR_INEE_CUR_NB", "url": "test", "csv": "\n".join([MW_COLS, *mw_rows])},
                       {"flow": "DF_EAR_EMTA_SEX_CUR_NB", "url": "test", "csv": "\n".join([ea_cols, *ea_rows])}]).encode()


def base_ilo(kes_2024="16033.14"):
    return ilo_bundle(
        [mw("KEN", "LCU", 2024, kes_2024), mw("KEN", "USD", 2024, "124.1"), mw("KEN", "PPP", 2024, "330.5"),
         mw("FRA", "LCU", 2024, "1766.9", note="EUR: Euro", note_source="")],  # outside scope
        [ea("ETH", "SEX_T", "LCU", 2021, "4195.965", status="B"), ea("ETH", "SEX_T", "USD", 2021, "95.943"),
         ea("ETH", "SEX_M", "LCU", 2021, "4617.399"), ea("ETH", "SEX_F", "LCU", 2021, "3439.449")])


def one(s, dataset, indicator, iso3, year):
    return s.scalars(select(Observation).where(Observation.dataset_id == dataset, Observation.indicator_id == indicator,
                                               Observation.iso3 == iso3,
                                               Observation.period_start == date(year, 1, 1))).all()


def test_ilostat_local_currency_records_with_conversions_flags_and_revision(db):
    assert uses_africa_scope("ilostat-wages") and uses_africa_scope("wb-aspire")
    r = run_ingestion("ilostat-wages", "AFRICA", adapter=fixture(IlostatWages, base_ilo(), ".json"))
    assert r["status"] == "succeeded", r
    with session_scope() as s:
        (k,) = one(s, "ilostat-wages", "minimum_wage_monthly", "KEN", 2024)
        assert k.value == 16033.14 and k.currency == "KES" and k.unit == "KES/month"
        assert k.evidence_type == "official_statistic" and k.period_end == date(2024, 12, 31)
        assert k.attrs["ilo_usd_value"] == 124.1 and k.attrs["ilo_ppp_value"] == 330.5
        assert k.attrs["minimum_wage_type"] == "Occupational" and "partial_geographic_coverage" in k.quality_flags
        assert k.geography_label == "KEN (Mavoko & Riuru & Limuru)"
        # both sexes only; the break in series is kept as a flag; a labour force survey is a survey estimate
        (e,) = one(s, "ilostat-wages", "earnings_monthly_mean", "ETH", 2021)
        assert e.value == 4195.965 and e.currency == "ETB" and e.evidence_type == "survey_estimate"
        assert "break_in_series" in e.quality_flags and e.attrs["ilo_usd_value"] == 95.943
        assert len(s.scalars(select(Observation).where(Observation.dataset_id == "ilostat-wages")).all()) == 2

    r2 = run_ingestion("ilostat-wages", "AFRICA", adapter=fixture(IlostatWages, base_ilo("17000"), ".json"))
    assert r2["status"] == "succeeded", r2
    with session_scope() as s:
        (k,) = one(s, "ilostat-wages", "minimum_wage_monthly", "KEN", 2024)
        assert k.value == 17000
        assert s.scalar(select(ObservationRevision).where(ObservationRevision.observation_id == k.id)) is not None


def test_ilostat_schema_change_is_quarantined(db):
    content = ilo_bundle([mw("KEN", "LCU", 2024, "1")], [ea("ETH", "SEX_T", "LCU", 2021, "1")],
                         ea_cols=EA_COLS.replace(",SEX,", ",GENDER,"))
    r = run_ingestion("ilostat-wages", "AFRICA", adapter=fixture(IlostatWages, content, ".json"))
    assert r["status"] in ("failed", "quarantined"), r


def wb_page(code, rows):
    return json.dumps([{"page": 1, "pages": 1, "per_page": 5000, "total": len(rows), "lastupdated": "2025-08-25"},
                       [{"indicator": {"id": code}, "country": {"id": iso3}, "countryiso3code": "", "date": str(y),
                         "value": v} for iso3, y, v in rows]])


def aspire_bundle(cov_ago_2018=10.334, extra=()) -> bytes:
    return json.dumps([
        {"code": "per_allsp.cov_pop_tot", "url": "test",
         "json": wb_page("per_allsp.cov_pop_tot", [("AGO", 2018, cov_ago_2018), ("AGO", 2019, None),
                                                   ("BRA", 2018, 40.0)])},
        {"code": "per_sa_allsa.adq_pop_tot", "url": "test",
         "json": wb_page("per_sa_allsa.adq_pop_tot", [("ETH", 2015, 12.5), *extra])},
    ]).encode()


def test_aspire_survey_years_only_with_units_and_revision(db):
    r = run_ingestion("wb-aspire", "AFRICA", adapter=fixture(AspireSocialProtection, aspire_bundle(), ".json"))
    assert r["status"] == "succeeded", r
    with session_scope() as s:
        rows = s.scalars(select(Observation).where(Observation.dataset_id == "wb-aspire")).all()
        # no row for the year without a survey (null) or for a non-member State
        assert sorted((o.iso3, o.period_start.year) for o in rows) == [("AGO", 2018), ("ETH", 2015)]
        (c,) = one(s, "wb-aspire", "social_protection_coverage", "AGO", 2018)
        assert c.value == 10.334 and c.unit == "% of population" and c.evidence_type == "survey_estimate"
        (a,) = one(s, "wb-aspire", "social_assistance_adequacy", "ETH", 2015)
        assert a.unit == "% of beneficiary welfare" and a.attrs["welfare_quintiles"] == "post-transfer welfare"

    r2 = run_ingestion("wb-aspire", "AFRICA", adapter=fixture(AspireSocialProtection, aspire_bundle(11.0), ".json"))
    assert r2["status"] == "succeeded", r2
    with session_scope() as s:
        (c,) = one(s, "wb-aspire", "social_protection_coverage", "AGO", 2018)
        assert c.value == 11.0
        assert s.scalar(select(ObservationRevision).where(ObservationRevision.observation_id == c.id)) is not None


def test_aspire_rejects_a_share_outside_0_100():
    pr = AspireSocialProtection().parse(aspire_bundle(extra=[("ETH", 2016, 140.0)]), "AFRICA")
    assert [i.rule for i in pr.issues] == ["out_of_range"] and len(pr.rows) == 2


def test_new_components_are_named_in_their_families():
    a06 = {k: ids for k, _, _, ids in FAMILY_COMPONENTS["A06"]}
    a08 = {k: ids for k, _, _, ids in FAMILY_COMPONENTS["A08"]}
    assert a06["aspire"] == ["wb-aspire"] and a08["ilostat"] == ["ilostat-wages"]
    assert a08["national"] == ["a08-planned"]  # country agreements stay a separate, planned component
