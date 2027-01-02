"""Women's anaemia, infant feeding and low birthweight (unicef-feeding/1.0.0), with the WHO check on anaemia."""
import json

import pytest
from sqlalchemy import select

from app.adapters import unicef_feeding as U
from app.adapters.http import AcquisitionError, Fetched
from app.db import session_scope
from app.models import Observation
from app.pipeline.runner import run_ingestion
from tests.test_m6_baseline_climate import fixture

HEAD = ("REF_AREA,INDICATOR,SEX,AGE,WEALTH_QUINTILE,RESIDENCE,MATERNAL_EDU_LVL,HEAD_OF_HOUSE,TIME_PERIOD,OBS_VALUE,"
        "LOWER_BOUND,UPPER_BOUND,DATA_SOURCE,DATA_SOURCE_PRIORITY,OBS_STATUS,SERIES_FOOTNOTE,OBS_FOOTNOTE,WGTD_SAMPL_SIZE\n")


def _row(code, period, v, iso="NGA", prio="1", sex="_T", lo="", hi="", status=""):
    return f"{iso},{code},{sex},_T,_T,_T,_T,_T,{period},{v},{lo},{hi},Survey {period},{prio},{status},Edition,,\n"


def _who(iso, year, v, dim="PREGNANCYSTATUS_TOTAL"):
    return {"SpatialDim": iso, "TimeDim": year, "Dim2": dim, "NumericValue": v, "Low": v - 5, "High": v + 5}


def _doc(who=None, numbers=None, **csv):
    return json.dumps({"unicef": [{"code": c, "url": "u", "csv": HEAD + csv.get(c, "")} for c in U.CODES],
                       "who": who if who is not None else {"rows": []}, "who_numbers": numbers or {"rows": []}}).encode()


def _parse(**kw):
    res = U.UnicefFeeding().parse(_doc(**kw), "AFRICA")
    assert res.structural_error is None
    return {(r["iso3"], r["code"], r["period"]): r for r in res.rows}, [i.rule for i in res.issues]


def test_only_the_national_total_of_the_preferred_survey_is_read():
    rows, issues = _parse(NT_BF_EXBF=_row("NT_BF_EXBF", "2018-03", "25.2", prio="0")
                          + _row("NT_BF_EXBF", "2018-10", "28.7", status="RA")
                          + _row("NT_BF_EXBF", "2018-10", "31.0", sex="F") + _row("NT_BF_EXBF", "2018", "44", iso="FRA"))
    assert [(k, r["value"]) for k, r in rows.items()] == [(("NGA", "NT_BF_EXBF", "2018-10"), 28.7)]
    assert issues == ["secondary_source_skipped"]


def test_who_agrees_differs_or_fills_and_says_which():
    rows, issues = _parse(
        NT_ANE_WOM_15_49_MOD=_row(U.ANAEMIA, "2022", "50.0") + _row(U.ANAEMIA, "2023", "50.1")
        + _row(U.ANAEMIA, "2023", "", iso="ETH"),
        who={"rows": [_who("NGA", 2022, 50.0), _who("NGA", 2023, 50.2), _who("ETH", 2023, 20.0), _who("KEN", 2023, 28.0),
                      _who("KEN", 2022, 40.0, dim="PREGNANCYSTATUS_PREG"), _who("KEN", 1999, 30.0)]})
    a = {(k[0], k[2]): (r["value"], r["who_check"]) for k, r in rows.items()}
    assert a == {("NGA", "2022"): (50.0, "agrees"), ("NGA", "2023"): (50.1, "differs"), ("ETH", "2023"): (20.0, "fallback"),
                 ("KEN", "2023"): (28.0, "fallback")}
    assert "who_differs" in issues


def test_without_who_the_load_goes_on_and_never_claims_agreement():
    rows, issues = _parse(NT_ANE_WOM_15_49_MOD=_row(U.ANAEMIA, "2023", "50.1"), who={"error": "timeout"})
    (r,) = rows.values()
    assert r["who_check"] == "unavailable" and "who_value" not in r and issues == ["who_check_unavailable"]


def test_bad_values_and_a_changed_file_are_refused():
    rows, issues = _parse(NT_BW_LBW=_row("NT_BW_LBW", "2020", "140") + _row("NT_BW_LBW", "2019", "x"))
    assert rows == {} and sorted(issues) == ["non_numeric_value", "out_of_range"]
    bad = json.dumps({"unicef": [{"code": "NT_BW_LBW", "url": "u", "csv": "A,B\n1,2\n"}], "who": {"rows": []}}).encode()
    assert "missing" in U.UnicefFeeding().parse(bad, "AFRICA").structural_error
    assert U.UnicefFeeding().parse(b"{", "AFRICA").structural_error


def test_acquire_survives_a_who_failure_but_not_a_unicef_one(monkeypatch):
    def fake(fail):
        def f(url, **kw):
            if fail in url:
                raise AcquisitionError("down")
            return Fetched(url, b'{"value": []}' if "ghoapi" in url else HEAD.encode(), 200, {})
        return f
    monkeypatch.setattr(U, "fetch", fake("ghoapi"))
    doc = json.loads(U.UnicefFeeding().acquire("AFRICA").content)
    assert "down" in doc["who"]["error"] and "down" in doc["who_numbers"]["error"]
    monkeypatch.setattr(U, "fetch", fake("sdmx"))
    with pytest.raises(AcquisitionError):
        U.UnicefFeeding().acquire("AFRICA")


def test_stored_with_source_interval_and_who_value(client, db):
    content = _doc(who={"rows": [_who("NGA", 2023, 50.2), _who("KEN", 2023, 28.0)]},
                   numbers={"rows": [_who("NGA", 2023, 20567.5)]},
                   NT_ANE_WOM_15_49_MOD=_row(U.ANAEMIA, "2023", "50.1", lo="40", hi="60"),
                   NT_CF_MDD=_row("NT_CF_MDD", "2018", "22.6", status="RA"))
    assert run_ingestion("unicef-women-infant-nutrition", "AFRICA",
                         adapter=fixture(U.UnicefFeeding, content, ".json"))["status"] == "succeeded"
    with session_scope() as s:
        o = {(x.indicator_id, x.iso3): x for x in s.scalars(
            select(Observation).where(Observation.dataset_id == "unicef-women-infant-nutrition"))}
        assert len(o) == 4
        nga, ken = o["anaemia_women_prevalence", "NGA"], o["anaemia_women_prevalence", "KEN"]
        assert nga.attrs["who_value"] == 50.2 and nga.quality_flags == ["who_differs"]
        assert nga.uncertainty["lower_bound"] == 40 and nga.evidence_type == "modelled_estimate"
        assert ken.quality_flags == ["who_fallback"] and ken.original_provider == "WHO Global Health Observatory"
        women = o["anaemic_women", "NGA"]
        assert (women.value, women.uncertainty["lower_bound"], women.unit) == (20567500, 20562500, "women 15-49")
        mdd = o["minimum_dietary_diversity_children", "NGA"]
        assert mdd.evidence_type == "survey_estimate" and mdd.original_provider == "Survey 2018"
    s = client.get("/api/v1/food-security/NGA/summary").json()
    assert s["anaemia_check"]["status"] == "differs" and s["anaemia_check"]["who_value"] == 50.2
    assert s["people"]["anaemia_women_prevalence"]["v"] == 20567500 and s["series"]["anaemia_women_prevalence"][0]["v"] == 50.1
    assert client.get("/api/v1/food-security/KEN/summary").json()["anaemia_check"]["status"] == "fallback"
    assert client.get("/api/v1/food-security/MUS/summary").json()["anaemia_check"] is None


def test_without_who_numbers_the_share_still_loads():
    _, issues = _parse(NT_BW_LBW=_row("NT_BW_LBW", "2020", "14"), numbers={"error": "timeout"})
    assert issues == ["who_numbers_unavailable"]


def test_a_rise_in_breastfeeding_is_never_reported_as_worse():
    from app.analytics import food_security as F
    better = {m["id"] for m in F.MEASURES if m["worse"] == "down"}
    assert better == {"exclusive_breastfeeding_rate", "minimum_dietary_diversity_children", "minimum_acceptable_diet_children"}
    assert not better & (set(F.TREND_RULES) | set(F.WHO_CLASSES))  # both read a rise, or a high value, as a concern
