"""JME breakdowns (unicef-jme/1.2.0, numbers of stunted children since 1.3.0): survey groups by sex, age band, residence, wealth quintile and mother's education, the
modelled series by sex and the under-five population, each under its own indicator id so a group is never read
as a national total; and the nutrition-groups endpoint."""
import json

from sqlalchemy import func, select

from app.adapters.unicef_unhcr import UnicefJme
from app.db import session_scope
from app.models import Observation
from app.pipeline.runner import run_ingestion
from tests.test_m6_baseline_climate import fixture

API = "/api/v1"
HEAD = ("REF_AREA,INDICATOR,SEX,AGE,WEALTH_QUINTILE,RESIDENCE,MATERNAL_EDU_LVL,HEAD_OF_HOUSE,TIME_PERIOD,OBS_VALUE,"
        "LOWER_BOUND,UPPER_BOUND,DATA_SOURCE,OBS_STATUS,SERIES_FOOTNOTE,WGTD_SAMPL_SIZE\n")
DHS = "Nigeria DHS 2018"


def _row(ind, sex="_T", wq="_T", res="_T", edu="_T", period="2018", v="36.8", lo="35.6", hi="38.1", src=DHS, age="_T"):
    return f"NGA,{ind},{sex},{age},{wq},{res},{edu},_T,{period},{v},{lo},{hi},{src},RA,JME March 2025,12000\n"


def _content():
    totals = HEAD + _row("NT_ANT_HAZ_NE2") + _row("NT_ANT_HAZ_NE2", period="2013", v="36.4", src="Nigeria DHS 2013")
    modelled = HEAD + _row("NT_ANT_HAZ_NE2_MOD", period="2024", v="33.8", lo="31.1", hi="36.6", src="JME")
    sex = HEAD + _row("NT_ANT_HAZ_NE2", sex="M", v="39.4") + _row("NT_ANT_HAZ_NE2", sex="F", v="34.1")
    wealth = HEAD + _row("NT_ANT_HAZ_NE2", wq="Q1", v="55.4") + _row("NT_ANT_HAZ_NE2", wq="Q5", v="16.8") \
        + _row("NT_ANT_HAZ_NE2", wq="Q1", res="U", v="40.0")  # a cross-tabulation: never read as a group
    res = HEAD + _row("NT_ANT_HAZ_NE2", res="U", v="26.8") + _row("NT_ANT_HAZ_NE2", res="R", v="44.8") \
        + _row("NT_ANT_HAZ_NE2", res="U", period="2013", v="22.0", src="Nigeria DHS 2013")
    edu = HEAD + _row("NT_ANT_HAZ_NE2", edu="ISCED11A_01", v="54.0") + _row("NT_ANT_HAZ_NE2", edu="AGG_5T8", v="13.7")
    msex = HEAD + _row("NT_ANT_HAZ_NE2_MOD", sex="M", period="2024", v="36.2", src="JME") \
        + _row("NT_ANT_HAZ_NE2_MOD", sex="F", period="2024", v="31.4", src="JME")
    # one partition of 0-59 months; overlapping bands (0-23, 12-17) and age-by-sex rows are never read
    age = HEAD + _row("NT_ANT_HAZ_NE2", age="M48T59", v="41.2") + _row("NT_ANT_HAZ_NE2", age="M0T5", v="21.3") \
        + _row("NT_ANT_HAZ_NE2", age="M12T23", v="38.9") + _row("NT_ANT_HAZ_NE2", age="M0T23", v="30.1") \
        + _row("NT_ANT_HAZ_NE2", age="M12T17", v="33.3") + _row("NT_ANT_HAZ_NE2", age="M12T23", sex="M", v="42.2")
    pop = ("REF_AREA,INDICATOR,RESIDENCE,SEX,AGE,TIME_PERIOD,OBS_VALUE,UNIT_MULTIPLIER,OBS_STATUS,DATA_SOURCE\n"
           "NGA,DM_POP_U5,_T,_T,_T,2023,33526.624,3,PRED,UN WPP 2024\n"
           "NGA,DM_POP_U5,_T,F,_T,2023,16500.1,3,PRED,UN WPP 2024\n")
    # numbers of stunted children, in thousands; a by-sex row is never read as the national number
    nums = ("REF_AREA,INDICATOR,SEX,AGE,TIME_PERIOD,OBS_VALUE,UNIT_MULTIPLIER,LOWER_BOUND,UPPER_BOUND,DATA_SOURCE,"
            "SERIES_FOOTNOTE\n"
            "NGA,NT_ANT_HAZ_NE2_MOD_NUMTH,_T,_T,2012,11515.6211,3,10965.5557,12076.8018,JME,JME March 2025\n"
            "NGA,NT_ANT_HAZ_NE2_MOD_NUMTH,_T,_T,2024,11438.0791,3,10520.0176,12393.6602,JME,JME March 2025\n"
            "NGA,NT_ANT_HAZ_NE2_MOD_NUMTH,M,_T,2024,6100.5,3,,,JME,JME March 2025\n"
            "SDGRC_ECA_ALL,NT_ANT_HAZ_NE2_MOD_NUMTH,_T,_T,2024,58000,3,,,JME,JME March 2025\n")
    parts = [(None, totals), (None, modelled), ("sex", sex), ("wealth_quintile", wealth), ("residence", res),
             ("maternal_education", edu), ("sex", msex), ("age", age), ("numbers", nums), ("population_under5", pop)]
    return json.dumps([{"url": f"u{i}", "dimension": d, "csv": c} for i, (d, c) in enumerate(parts)]).encode()


def test_breakdowns_have_their_own_ids_and_never_mix_with_totals(client, db):
    r = run_ingestion("unicef-jme-nutrition", "AFRICA", adapter=fixture(UnicefJme, _content(), ".json"))
    assert r["status"] == "succeeded"
    with session_scope() as s:
        n = dict(s.execute(select(Observation.indicator_id, func.count()).where(
            Observation.dataset_id == "unicef-jme-nutrition").group_by(Observation.indicator_id)).all())
        assert n == {"stunting_prevalence": 2, "stunting_prevalence_modelled": 1, "stunting_prevalence_by_group": 12,
                     "stunting_prevalence_modelled_by_sex": 2, "population_under5": 1, "stunted_children_modelled": 2}
        num = s.scalar(select(Observation).where(Observation.indicator_id == "stunted_children_modelled",
                                                 Observation.value == 11438079))
        assert num.unit == "children under 5" and num.evidence_type == "modelled_estimate"
        assert num.uncertainty["lower_bound"] == 10520018 and num.uncertainty["upper_bound"] == 12393660
        assert num.method_version == "unicef-jme/1.3.0"
        q1 = s.scalar(select(Observation).where(Observation.indicator_id == "stunting_prevalence_by_group",
                                                Observation.value == 55.4))
        assert q1.attrs["dimension"] == "wealth_quintile" and q1.attrs["group"] == "Q1"
        assert q1.attrs["group_label"] == "Poorest quintile" and q1.evidence_type == "survey_estimate"
        assert q1.uncertainty["lower_bound"] == 35.6 and q1.source_record_id.endswith("/wealth_quintile=Q1")
        assert not s.scalar(select(func.count()).select_from(Observation).where(Observation.value.in_((40.0, 30.1, 33.3, 42.2))))
        a = s.scalar(select(Observation).where(Observation.indicator_id == "stunting_prevalence_by_group",
                                               Observation.value == 21.3))
        assert a.attrs["dimension"] == "age" and a.attrs["group"] == "M0T5" and a.attrs["group_label"] == "0-5 months"
        assert a.source_record_id.endswith("/age=M0T5") and a.method_version == "unicef-jme/1.3.0"
        pop = s.scalar(select(Observation).where(Observation.indicator_id == "population_under5"))
        assert pop.value == 33526624 and pop.unit == "persons" and pop.evidence_type == "modelled_estimate"
        assert pop.quality_flags == ["dm_pred"]
        # the national totals queries the M1 products use see totals only
        tot = s.scalars(select(Observation.value).where(Observation.indicator_id == "stunting_prevalence")).all()
        assert sorted(tot) == [36.4, 36.8]
    body = client.get(f"{API}/food-security/NGA/nutrition-groups").json()
    sv = body["surveys"][0]
    assert sv["measure"] == "stunting_prevalence" and sv["survey"] == DHS and sv["year"] == 2018
    assert sv["total"]["value"] == 36.8 and sv["total"]["lower"] == 35.6
    dims = {d["dimension"]: [(g["group"], g["value"]) for g in d["groups"]] for d in sv["dimensions"]}
    assert list(dims) == ["sex", "age", "residence", "wealth_quintile", "maternal_education"]
    assert dims["age"] == [("M0T5", 21.3), ("M12T23", 38.9), ("M48T59", 41.2)]  # youngest first
    assert dims["sex"] == [("M", 39.4), ("F", 34.1)] and dims["residence"] == [("U", 26.8), ("R", 44.8)]
    assert dims["wealth_quintile"] == [("Q1", 55.4), ("Q5", 16.8)]  # the 2013 survey's urban row is not mixed in
    m = body["modelled_by_sex"][0]
    assert m["year"] == 2024 and m["boys"]["value"] == 36.2 and m["girls"]["value"] == 31.4 and m["total"]["value"] == 33.8
    assert "within that survey only" in body["note"]
    empty = client.get(f"{API}/food-security/KEN/nutrition-groups").json()
    assert empty["surveys"] == [] and empty["modelled_by_sex"] == []
    assert client.get(f"{API}/food-security/GBR/nutrition-groups").status_code == 404
    # the overview carries the under-five population by year: the weight of the regional child-nutrition estimate
    ov = client.get(f"{API}/food-security/overview").json()
    assert ov["population_under5"]["NGA"] == {"2023": 33526624}
    # and the numbers of stunted children, with their bounds, for the SDG 2.2 reading (never a map measure)
    assert ov["sdg_numbers"]["stunted_children_modelled"]["NGA"] == [
        {"y": 2012, "v": 11515621, "p": "2012", "lo": 10965556, "hi": 12076802},
        {"y": 2024, "v": 11438079, "p": "2024", "lo": 10520018, "hi": 12393660}]
    assert "stunted_children_modelled" not in ov["series"]


def test_requests_fix_every_other_dimension_at_its_total():
    reqs = dict((d or "totals", u) for d, u in UnicefJme.requests()[2:6])
    assert reqs["sex"].endswith(".M+F._T._T._T._T._T")
    assert reqs["wealth_quintile"].endswith("._T._T.Q1+Q2+Q3+Q4+Q5._T._T._T")
    assert reqs["residence"].endswith("._T._T._T.U+R._T._T")
    assert reqs["maternal_education"].endswith("._T._T._T._T.ISCED11A_01+ISCED11_1+AGG_2_3+AGG_5T8._T")
    age = dict((d, u) for d, u in UnicefJme.requests() if d == "age")["age"]
    assert age.endswith(".NT_ANT_HAZ_NE2+NT_ANT_WHZ_NE2+NT_ANT_WHZ_PO2._T.M0T5+M6T11+M12T23+M24T35+M36T47+M48T59._T._T._T._T")
    assert UnicefJme.requests()[-1][1].split("/")[-1].endswith(".DM_POP_U5._T._T._T")
    nums = dict((d, u) for d, u in UnicefJme.requests() if d == "numbers")["numbers"]
    assert nums.endswith(".NT_ANT_HAZ_NE2_MOD_NUMTH._T")
