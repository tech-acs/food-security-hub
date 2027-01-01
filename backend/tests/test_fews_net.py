"""FEWS NET phase maps and population ranges: shapes, scenarios, open ranges, failed files, and apart from CH/IPC."""
import io
import json
import zipfile
from datetime import date, timedelta

import pytest
from app.adapters import fews_net as F
from app.adapters.base import Acquired
from app.adapters.http import AcquisitionError
from app.db import session_scope
from app.models import Observation
from app.pipeline.runner import run_ingestion
from app.services import food_security as fs
from sqlalchemy import select

TODAY = date(2026, 12, 25)
CS, ML1, ML2 = (("CS", "2026-10-01", "2026-10-31"), ("ML1", "2026-10-01", "2027-01-31"), ("ML2", "2027-02-01", "2027-05-31"))


def box(x, y, size=1.0):
    return [[x, y], [x + size, y], [x + size, y + size], [x, y + size], [x, y]]


def feat(scenario, phase, geometry=None, reported="2026-10-31", assist=False, unit="fsc_admin"):
    code, start, end = scenario
    return {"type": "Feature", "geometry": geometry or {"type": "Polygon", "coordinates": [box(36, 0)]},
            "properties": {"scenario": code, "projection_start": start, "projection_end": end, "reporting_date": reported,
                           "value": phase, "is_allowing_for_assistance": assist, "unit_type": unit,
                           "classification_scale": "IPC31"}}


def bundle(files, failed=()):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, body in files.items():
            z.writestr(name, body)
        z.writestr("manifest.json", json.dumps({"files": {}, "failed": list(failed)}))
    return buf.getvalue()


def maps(failed=(), **countries):
    return bundle({f"{c}.geojson": json.dumps({"features": f}) for c, f in countries.items()}, failed)


def people(failed=(), **files):
    lines = {f"{n}.csv": "\n".join([",".join(F.NEEDED), *(",".join(map(str, r)) for r in rows)])
             for n, rows in files.items()}
    return bundle(lines, failed)


def est(month, low, high, scenario="CS", desc="range", reported="2026-10-31", phase="3+", policy="Public"):
    return ["XX", phase, scenario, f"{month}-01", f"{month}-28", low, high, desc, reported, policy]


def load(cls, content):
    class Fixture(cls):
        def acquire(self, scope):
            return Acquired(content, "https://example.test/f.zip", "application/zip", "test", None, "CC BY", {}, ".zip")
    res = run_ingestion(cls.dataset_id, "AFRICA", adapter=Fixture())
    assert res["status"] == "succeeded", res
    return res


def test_shapes_follow_the_map_grid():
    # 36E 0N is (620, 385) px on the grid of africa.json; collinear and repeated points go, small rings vanish
    ring = [[36, 0], [36.5, 0], [37, 0], [37, 0], [37, 1], [36, 1], [36, 0]]
    assert F.ring_path(ring) == "M620,385L630,385L630,375L620,375Z"
    assert F.ring_path(box(36, 0, 0.001)) == ""
    hole = {"type": "MultiPolygon", "coordinates": [[box(36, 0), box(36.2, 0.2, 0.5)]]}
    assert F.shape_of(hole)[0].count("M") == 2
    assert F.shape_of({"type": "Point", "coordinates": [36, 0]}) == ("", [[620.0, 385.0]])
    with pytest.raises(ValueError):
        F.shape_of({"type": "LineString", "coordinates": []})


def test_outlines_in_relative_steps_keep_every_point():
    assert fs.relative_path("M620,385L630,385L630,375.2L620,375Z") == "M620,385l10,0 0,-9.8 -10,-.2Z"
    assert fs.relative_path("M1,2L1.2,2L1.2,2.4ZM3,3L4,3L4,4Z") == "M1,2l.2,0 0,.4ZM3,3l1,0 0,1Z"
    assert fs.relative_path("") == ""
    assert fs.relative_path("M1.05,2L3,4L5,6Z") == "M1.05,2L3,4L5,6Z"  # finer than the grid: left as it is


def test_phase_maps_by_scenario_with_settlements_assistance_and_unmapped(client, db):
    load(F.FewsNetClassification, maps(KEN=[
        feat(CS, 2), feat(CS, 3, assist=True), feat(CS, 99),
        feat(CS, 4, {"type": "MultiPoint", "coordinates": [[36, 0], [37, 1]]}, unit="idp_camp"),
        feat(ML1, 3), feat(ML2, 3), feat(CS, 5, reported="2026-06-30")]))
    with session_scope() as s:
        d = fs.fews_net(s, "KEN", TODAY)
        m = d["maps"]
        assert m["reporting_date"] == "2026-10-31"  # only the latest report
        assert [(x["scenario"], x["ended"], x["highest_phase"]) for x in m["scenarios"]] == [
            ("current", True, 4), ("near_term", False, 3), ("medium_term", False, 3)]
        cur = m["scenarios"][0]
        assert [(z["phase"], z["assistance"]) for z in cur["zones"]] == [(2, False), (3, True)]
        assert cur["settlements"][0]["points"] == [[620.0, 385.0], [630.0, 375.0]]
        assert cur["unmapped"].startswith("M")
        rows = s.scalars(select(Observation).where(Observation.dataset_id == "fewsnet-hdx-classification")).all()
        assert {r.evidence_type for r in rows} == {"analytical_assessment", "projection"}
        # no CH/IPC result comes out of it
        assert fs.compute(s, "acute_fi_situation", "KEN", TODAY)[1]["outputs"] is None
    got = client.get("/api/v1/food-security/KEN/fews-net")
    assert got.status_code == 200 and len(got.json()["maps"]["scenarios"]) == 3
    # one map at a time: the figures of every scenario, the outlines of the one asked for
    full = got.json()["maps"]["scenarios"]
    with session_scope() as s:
        shown = fs.fews_net(s, "KEN", TODAY, "shown")["maps"]["scenarios"]  # the one running, near term here
        assert [x["zones"] is None for x in shown] == [True, False, True] and shown[1] == full[1] | {"ended": shown[1]["ended"]}
        late = fs.fews_net(s, "KEN", date(2030, 1, 1), "shown")["maps"]["scenarios"]  # all over: the last
        assert [x["zones"] is None for x in late] == [True, True, False]
    one = client.get("/api/v1/food-security/KEN/fews-net?scenario=current").json()["maps"]["scenarios"]
    assert one[0] == full[0] and one[1]["zones"] is one[1]["settlements"] is one[1]["unmapped"] is None
    assert [x["highest_phase"] for x in one] == [x["highest_phase"] for x in full]
    assert client.get("/api/v1/food-security/KEN/fews-net?scenario=worst").status_code == 422
    none = client.get("/api/v1/food-security/EGY/fews-net?scenario=shown").json()
    assert none["maps"] is None and none["people"] == [] and none["people_ended"] is False


def test_population_ranges_open_ends_newest_report_and_projection_after_current(db):
    res = load(F.FewsNetPopulation, people(
        KEN_current_situation=[est("2026-09", 1e6, 2e6, reported="2026-08-31"), est("2026-09", 2e6, 3e6),
                               est("2026-10", 15e6, 9_999_999_999, desc="≥ 15 million"),
                               est("2026-10", 1, 2, phase="4+"), est("2026-10", 1, 2, policy="Restricted"),
                               est("2026-08", 5, 1)] + [est(f"2025-{i:02d}", 1, 2) for i in range(1, 13)]
                              + [est(f"2024-{i:02d}", 1, 2) for i in range(1, 13)],
        KEN_most_likely=[est("2026-10", 7e6, 8e6, "ML"), est("2026-11", 1e6, 2e6, "ML"),
                         est("2026-08", 3e6, 4e6, "ML")]))
    assert res["stats"]["row_errors"] == 1  # upper end below the lower one
    with session_scope() as s:
        d = fs.fews_net(s, "KEN", TODAY)
    assert [(p["month"][:7], p["scenario"], p["low"], p["high"]) for p in d["people"][-4:]] == [
        ("2026-08", "most_likely", 3e6, 4e6),  # no current estimate was published for the month
        ("2026-09", "current", 2e6, 3e6), ("2026-10", "current", 15e6, None), ("2026-11", "most_likely", 1e6, 2e6)]
    assert d["people"][0]["month"] == "2024-11-01" and len(d["people"]) == 2 + 12 + 4  # 24 months to October 2026
    assert d["people_ended"] is True and d["people_last_month"] == "2026-11-01"


def test_the_summary_is_the_current_scenario_with_its_own_range_month(client, db):
    load(F.FewsNetClassification, maps(KEN=[feat(CS, 3), feat(CS, 5, reported="2026-06-30"), feat(ML1, 4)], UGA=[feat(ML1, 4)]))
    load(F.FewsNetPopulation, people(KEN_current_situation=[est("2026-08", 1e6, 2e6), est("2026-09", 15e6, 9_999_999_999, desc="≥ 15 million")],
                                     KEN_most_likely=[est("2027-01", 7e6, 8e6, "ML")]))
    with session_scope() as s:
        d = fs.fews_net_summary(s, "KEN", TODAY)
        assert (d["highest_phase"], d["period_start"], d["period_end"], d["ended"]) == (3, "2026-10-01", "2026-10-31", True)
        assert d["people"] == {"month": "2026-09-01", "low": 15e6, "high": None}  # the latest month estimated as current
        assert [s.get(Observation, i).indicator_id for i in d["observation_ids"]] == ["fewsnet_highest_phase", "fewsnet_phase3plus_range"]
        assert not fs.fews_net_summary(s, "KEN", date(2026, 10, 31))["ended"]
        assert fs.fews_net_summary(s, "UGA", TODAY) is None  # no current scenario
        assert fs.fews_net_summary(s, "EGY", TODAY) is None
        # UGA maps the near term only: its range stands alone while it is recent, with no phase, then goes
        load(F.FewsNetPopulation, people(UGA_current_situation=[est("2026-10", 1e6, 1_499_999)]))
        s.expire_all()
        u = fs.fews_net_summary(s, "UGA", TODAY)
        assert (u["highest_phase"], u["period_start"], u["ended"]) == (None, "2026-10-01", True)
        assert u["people"] == {"month": "2026-10-01", "low": 1e6, "high": 1_499_999} and len(u["observation_ids"]) == 1
        end = date.fromisoformat(u["period_end"])
        assert fs.fews_net_summary(s, "UGA", end + timedelta(days=fs.FEWS_RANGE_RECENT_DAYS))
        assert fs.fews_net_summary(s, "UGA", end + timedelta(days=fs.FEWS_RANGE_RECENT_DAYS + 1)) is None
    from app.registry.indicators import INDICATORS
    assert fs.FEWS_RANGE_RECENT_DAYS == next(i for i in INDICATORS if i["id"] == "fewsnet_phase3plus_range")["stale_after_days"]
    got = client.get("/api/v1/food-security/KEN/summary").json()
    assert got["fews_net"]["highest_phase"] == 3
    assert "fews_net_current" in {i["code"] for i in got["findings"]["items"]}
    # it enters no CH/IPC result, comparison, map or ranking
    ov = client.get("/api/v1/food-security/overview").json()
    assert "KEN" not in ov["acute"] and "fewsnet" not in str(ov["series"].keys()) + str([m["id"] for m in ov["measures"]])
    assert got["acute_fi_situation"]["outputs"] is None and "fews" not in str(got["source_comparison"]).lower()


def test_a_country_whose_file_failed_keeps_its_figures(db):
    load(F.FewsNetClassification, maps(KEN=[feat(CS, 2)], UGA=[feat(CS, 3)]))
    res = load(F.FewsNetClassification, maps(failed=["UGA.geojson"], KEN=[feat(CS, 4)]))
    assert res["stats"]["warnings"] == 1
    with session_scope() as s:
        assert fs.fews_net(s, "UGA", TODAY)["maps"]["scenarios"][0]["highest_phase"] == 3
        assert fs.fews_net(s, "KEN", TODAY)["maps"]["scenarios"][0]["highest_phase"] == 4


def test_bundle_names_failures_refuses_many_and_is_reproducible(monkeypatch):
    class R:
        content = b"x"

    def fake(url, **_):
        if "bad" in url:
            raise AcquisitionError("down", "retry")
        return R()
    monkeypatch.setattr(F, "fetch", fake)
    ok = {f"{i}.csv": f"ok{i}" for i in range(5)}
    a = F._bundle(ok | {"z.csv": "bad"})
    assert a == F._bundle(ok | {"z.csv": "bad"})
    assert [i.rule for i in F._open(a)[1]] == ["file_unavailable"]
    with pytest.raises(AcquisitionError):
        F._bundle(ok | {f"b{i}.csv": "bad" for i in range(F.MAX_FAILED + 1)})
    with pytest.raises(AcquisitionError):
        F._bundle({"z.csv": "bad"})


def test_features_are_read_one_at_a_time_and_a_cut_file_is_refused():
    fs_ = [feat(CS, 2), feat(ML1, 3)]
    raw = json.dumps({"type": "FeatureCollection", "features": fs_, "crs": None}, indent=1).encode()
    assert list(F.features(raw)) == fs_ and list(F.features(b'{"features": []}')) == []
    cut = bundle({"KEN.geojson": raw[:-200], "UGA.geojson": raw})
    got = F.FewsNetClassification().parse(cut, "AFRICA")
    assert {r["iso3"] for r in got.rows} == {"UGA"} and [i.rule for i in got.issues] == ["unreadable_file"]
    assert got.total_rows == 3
