"""IPC country files on HDX: which analysis stands for a period, partial analyses, and one distributor per country."""
from datetime import date

from app.adapters.base import Acquired
from app.adapters.cadre_harmonise import FsnwgCadreHarmonise
from app.adapters.ipc_hdx import AREA_COLS, NATIONAL_COLS, SITUATIONS, IpcHdxAcute, bundle
from app.db import session_scope
from app.models import Observation
from app.pipeline.runner import run_ingestion
from app.services import food_security as fs
from app.services import landing, notices
from sqlalchemy import select
from tests.test_cadre_harmonise import area as ch_area
from tests.test_cadre_harmonise import base_rows, fixture, workbook


def nat(iso3, doa, kind, start, end, pop, phases, p35=None):
    """The seven rows (all, 3+, 1..5) of one analysis, as the national file lists them."""
    p35 = sum(phases[2:]) if p35 is None else p35
    return [[doa, iso3, kind, start, end, p, n] for p, n in zip(("all", "3+", "1", "2", "3", "4", "5"), (pop, p35, *phases))]


def area(iso3, doa, kind, start, end, adm1, name, pop, phases):
    r = dict.fromkeys(AREA_COLS, "") | {"Date of analysis": doa, "Country": iso3, "Level 1": adm1, "Area": name}
    c = kind.capitalize()
    r |= {f"{c} from": start, f"{c} to": end, f"Population analyzed {kind}": pop}
    r |= {f"Phase {i} number {kind}": v for i, v in enumerate(phases, 1)}
    return [r[k] for k in AREA_COLS]


def csv(cols, rows):
    return "\n".join(",".join(map(str, r)) for r in [cols, *rows]).encode()


def content(national, areas=()):
    return bundle(csv(NATIONAL_COLS, [r for a in national for r in a]), csv(AREA_COLS, areas))


class Fixture(IpcHdxAcute):
    def __init__(self, data):
        self.data = data

    def acquire(self, scope):
        return Acquired(self.data, "https://example.test/ipc.zip", "application/zip", "test", None, "CC0", {}, ".zip")


def load(*a):
    res = run_ingestion("ipc-hdx-afi", "AFRICA", adapter=Fixture(content(*a)))
    assert res["status"] == "succeeded", res
    return res


JUL, OCT = ("2026-07-01", "2026-10-31"), ("2026-11-01", "2027-01-31")
BIG, SMALL = (500, 300, 150, 40, 10), (50, 30, 15, 5, 0)
NATIONAL = [
    nat("KEN", "Jul 2026", "current", *JUL, 1000, BIG),
    nat("KEN", "Feb 2026", "second projection", *OCT, 1000, (600, 300, 100, 0, 0)),
    nat("KEN", "Jul 2026", "first projection", *OCT, 1000, BIG),
    # a small-area analysis published later, for the same period and for another one
    nat("KEN", "Sep 2026", "first projection", *OCT, 100, SMALL),
    nat("KEN", "Sep 2026", "current", "2026-09-01", "2026-10-31", 100, SMALL),
    nat("NGA", "Mar 2026", "current", *JUL, 9999, BIG),  # Cadre Harmonisé country: not from this file
    nat("AFG", "Sep 2026", "current", *JUL, 1000, BIG)]


def test_latest_broad_analysis_of_each_period_and_its_areas(client, db):
    load(NATIONAL, [area("KEN", "Jul 2026", "current", *JUL, "Turkana", "Turkana", 600, (300, 180, 90, 24, 6)),
                    area("KEN", "Jul 2026", "current", *JUL, "Garissa", "Garissa", 400, (200, 120, 60, 16, 4))])
    with session_scope() as s:
        got = s.scalars(select(Observation).where(Observation.dataset_id == "ipc-hdx-afi",
                                                  Observation.indicator_id == "acute_fi_phase3plus")).all()
        assert {o.iso3 for o in got} == {"KEN"} and len(got) == 3
        by = {(o.attrs["situation"], o.period_start.isoformat()): o for o in got}
        p = by[("projected", "2026-11-01")]
        assert (p.attrs["analysis_cycle"], p.value, p.attrs["projection"]) == ("Jul 2026", 200, "first")
        assert p.attrs["earlier_cycles_for_period"] == 2 and p.quality_flags == []
        assert by[("current", "2026-09-01")].quality_flags == ["partial_area_coverage"]
        assert by[("current", "2026-07-01")].attrs["share_phase3plus_pct"] == 20.0
        _, res, _ = fs.compute(s, "acute_fi_situation", "KEN", date(2026, 12, 24))
        o = res["outputs"]
        assert o["current"]["period_start"] == "2026-07-01" and o["current"]["validity"] == "historical"
        assert o["status"] == "valid" and o["valid_now"]["period_start"] == "2026-11-01"
        assert o["current"]["classification_system"] == "IPC" and "areas_by_phase" not in o["current"]
        assert notices.availability(s, "KEN")["dataset_id"] == "ipc-hdx-afi"
    a = client.get("/api/v1/food-security/KEN/areas", params={"situation": "current", "period_start": JUL[0],
                                                              "period_end": JUL[1]}).json()
    assert [(x["area"], x["phase3plus"], x["phase_class"]) for x in a["areas"]] == [("Turkana", 120, None),
                                                                                    ("Garissa", 80, None)]


def test_an_analysis_posted_twice_is_read_once():
    small, big = nat("ETH", "May 2021", "current", *JUL, 100, SMALL), nat("ETH", "May 2021", "current", *JUL, 1000, BIG)
    som = [nat("SOM", "Jan 2026", "current", *JUL, n, BIG) for n in (1000, 1001)]
    areas = [area(c, d, "current", *JUL, "A", "A1", 1000, BIG) for c, d in (("ETH", "May 2021"), ("SOM", "Jan 2026"),
                                                                           ("SOM", "Jan 2026"))]
    p = IpcHdxAcute().parse(content([small, big, *som], areas), "AFRICA")
    got = {r["iso3"]: r for r in p.rows}
    # different sizes: the larger one, without areas that could belong to either; a repost: its areas once
    assert len(p.rows) == 2 and got["ETH"]["population"] == 1000 and got["ETH"]["areas"] == []
    assert got["SOM"]["population"] == 1001 and len(got["SOM"]["areas"]) == 1


def test_bad_totals_are_refused_and_differences_reported():
    p = IpcHdxAcute().parse(content([
        nat("KEN", "Jul 2026", "current", *JUL, 1000, BIG, p35=2000), nat("UGA", "Jul 2026", "current", *JUL, "", BIG),
        nat("BDI", "Jul 2026", "current", *JUL, 1000, BIG, p35=300), nat("SOM", "July", "current", *JUL, 1000, BIG)]), "AFRICA")
    assert [r["iso3"] for r in p.rows] == ["BDI"] and p.rows[0]["phase3plus"] == 300
    assert {i.rule for i in p.issues} == {"phase3plus_above_analysed", "no_totals", "phase_sum_differs", "invalid_value"}
    assert "missing" in IpcHdxAcute().parse(bundle(b"a,b\n1,2", csv(AREA_COLS, [])), "AFRICA").structural_error
    assert set(SITUATIONS) == {"current", "first projection", "second projection"}


def test_a_projection_of_a_few_areas_beside_the_whole_countrys_population(client, db):
    """Sudan, June 2026: the file repeats the country's population beside phases that cover a sixth of it."""
    few = (5, 25, 70, 40, 10)
    zero = (0, 0, 0, 0, 0)
    national = [nat("SDN", "Jan 2026", "current", *JUL, 1000, BIG), nat("SDN", "Jan 2026", "first projection", *OCT, 1000, few)]
    areas = [area("SDN", "Jan 2026", "first projection", *OCT, "A", "Analysed", 150, few),
             area("SDN", "Jan 2026", "first projection", *OCT, "B", "Not analysed", 850, zero)]
    p = IpcHdxAcute().parse(content(national, areas), "AFRICA")
    assert [i.rule for i in p.issues] == ["phases_below_analysed"] and p.issues[0].severity == "warning"
    load(national, areas)
    with session_scope() as s:
        proj = next(a for a in fs.analyses(s, "SDN")[0] if a.situation == "projected")
        assert (proj.analysed, proj.phase3plus, proj.flags) == (150, 120, ["partial_area_coverage"])
        rows = s.scalars(select(Observation).where(Observation.dataset_id == "ipc-hdx-afi",
                                                   Observation.period_start == date(2026, 11, 1))).all()
        by = {o.indicator_id: o for o in rows}
        assert by["acute_fi_population_analysed"].original_value == 1000
        p3 = by["acute_fi_phase3plus"].attrs
        assert p3["share_phase3plus_pct"] == 80.0 and [a["area"] for a in p3["areas"]] == ["Analysed"]
        out = fs.compute(s, "acute_fi_situation", "SDN", date(2026, 12, 24))[1]["outputs"]
        assert out["projected"] is None and out["change_phase3plus"] is None  # no false fall of 80 people
        assert out["status"] == "none_valid" and out["valid_now"] is None
        assert (out["partial_now"]["phase3plus"], out["partial_now"]["coverage"]) == (120, "partial")


def test_central_african_republic_is_read_from_one_file(client, db):
    old = ch_area("CAF", "Vakaga", "Birao", (2024, 1, "Sep-Dec"), "current", (2024, 1, "Sep-Dec"), 400, (100, 100, 150, 50, 0))
    assert run_ingestion("fsnwg-cadre-harmonise", "AFRICA", adapter=fixture(
        FsnwgCadreHarmonise, workbook([*base_rows(), old]), ".xlsx"))["status"] == "succeeded"

    def periods(iso3):
        with session_scope() as s:
            return [(a.period_start.isoformat(), a.system, a.phase3plus) for a in fs.analyses(s, iso3)[0]]
    nga = periods("NGA")
    assert [p[0] for p in periods("CAF")] == ["2024-09-01", "2025-09-01"]  # nothing changes before the IPC file loads
    load([nat("CAF", "Sep 2025", "current", "2025-09-01", "2026-03-31", 1000, BIG),
          nat("NGA", "Sep 2025", "current", "2025-10-01", "2025-12-31", 9999, BIG)])
    # the FSNWG file only for the years before IPC's first period; its copy of 2025 is not read a second time
    assert periods("CAF") == [("2024-09-01", "IPC", 200), ("2025-09-01", "IPC", 200)]
    with session_scope() as s:
        newest = fs.analyses(s, "CAF")[0][-1]
        assert newest.period_end == date(2026, 3, 31) and newest.analysed == 1000
        assert notices.duplicate_assessments(s, "CAF") == []
        assert notices.availability(s, "CAF")["dataset_id"] == "ipc-hdx-afi"
        assert notices.availability(s, "NGA")["dataset_id"] == "fsnwg-cadre-harmonise"
        layer = next(x for x in landing.map_layers(s)["layers"] if x["id"] == "phase3")
        assert layer["countries"]["CAF"]["period_end"] == "2026-03-31"
    assert periods("NGA") == nga


def test_landing_map_leaves_out_part_country_and_old_analyses(client, db):
    from types import SimpleNamespace as Row
    layer = next(x for x in landing.MAP_LAYERS if x["id"] == "phase3")

    def row(start, end, **kw):
        return Row(**{"id": start.isoformat(), "iso3": "KEN", "dataset_id": "ipc-hdx-afi", "value": 10.0, "period_start": start,
                      "period_end": end, "evidence_type": "consensus_classification", "quality_flags": [],
                      "attrs": {"share_phase3plus_pct": 10.0, "situation": "current"}, **kw})
    old, broad, part = (row(date(2021, 5, 1), date(2021, 6, 30)), row(date(2025, 7, 1), date(2025, 9, 30)),
                        row(date(2026, 7, 1), date(2026, 10, 31)))
    pct = {landing._analysis_key(old): 95.0, landing._analysis_key(broad): 80.0, landing._analysis_key(part): 32.0}
    today = date(2026, 12, 24)
    assert landing._pick(layer, [old, broad, part], pct, today)["period_start"] == "2025-07-01"
    assert landing._pick(layer, [old, part], pct, today) is None
    flagged = row(date(2026, 7, 1), date(2026, 10, 31), quality_flags=["partial_area_coverage"])
    assert landing._pick(layer, [flagged], {}, today) is None
    assert landing._pick(layer, [part], {}, today)["value"] == 10.0  # no national population loaded: not judged
