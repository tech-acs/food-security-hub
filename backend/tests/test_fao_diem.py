"""FAO DIEM household surveys: food consumption and coping per surveyed unit, never a national figure."""
from app.adapters.base import Acquired
from app.adapters.fao_diem import ID_COLS, VALUE_COLS, FaoDiemFoodSecurity
from app.db import session_scope
from app.models import Observation
from app.pipeline.runner import run_ingestion
from sqlalchemy import select

COLS = ID_COLS + VALUE_COLS


def row(iso3="NGA", unit="Borno", pcode="NG008", level=1, rnd=8, start="9/11/2025", end="9/25/2025", n=208,
        fcg=("25", "37", "38"), rcsi=("16.48", "15.45", "17.51"), fcs="31.3", adm1="Borno"):
    return dict(zip(COLS, [iso3, adm1, "NG008", unit, pcode, level, rnd, f"{start} 12:00:00 AM", f"{end} 12:00:00 AM", n,
                           *fcg, *rcsi, fcs]))


def csv(rows, cols=COLS):
    return ("\ufeff" + "\n".join([",".join(cols)] + [",".join(str(r[c]) for c in cols) for r in rows])).encode()


class Fixture(FaoDiemFoodSecurity):
    def __init__(self, content):
        self.content = content

    def acquire(self, scope):
        return Acquired(self.content, "https://example.test/diem.csv", "text/csv", "test", None, "CC BY 4.0", {}, ".csv")


def load(rows):
    return run_ingestion("fao-diem-food-security", "AFRICA", adapter=Fixture(csv(rows)))


ROWS = [row(), row(unit="Yobe", pcode="NG036", n=20, fcg=("", "55", "45"), rcsi=("", "", ""), adm1="Yobe"),
        row(rnd=7, start="9/7/2024", end="9/21/2024", fcg=("10", "20", "70")),
        row(iso3="YEM", unit="Aden", pcode="YE24")]


def test_latest_round_per_unit_with_its_sample_and_gaps(client, db):
    assert load(ROWS)["status"] == "succeeded"
    d = client.get("/api/v1/food-security/NGA/household-surveys").json()
    assert d["round"] == 8 and d["earlier_rounds"] == 1 and d["households"] == 228
    assert (d["period_start"], d["period_end"]) == ("2025-09-11", "2025-09-25")
    borno, yobe = d["units"]
    assert borno["poor"]["value"] == 25 and borno["borderline"]["value"] == 37 and not borno["small_sample"]
    assert (borno["rcsi"]["value"], borno["rcsi"]["lower"], borno["rcsi"]["upper"]) == (16.48, 15.45, 17.51)
    # a blank group beside published ones is no household in it; a measure the round did not publish stays missing
    assert yobe["poor"]["value"] == 0 and yobe["rcsi"] is None and yobe["small_sample"]
    assert client.get("/api/v1/food-security/KEN/household-surveys").json()["units"] == []
    with session_scope() as s:  # only member States, and never at country level
        got = s.scalars(select(Observation).where(Observation.dataset_id == "fao-diem-food-security")).all()
        assert {o.iso3 for o in got} == {"NGA"} and {o.geography_level for o in got} == {"admin1"}


def test_bad_rows_are_refused():
    p = FaoDiemFoodSecurity().parse(csv([
        row(), row(unit="A", pcode="A", fcg=("50", "20", "10")), row(unit="B", pcode="B", rcsi=("70", "", "")),
        row(unit="C", pcode="C"), row(unit="C", pcode="C", fcg=("1", "2", "97")), row(unit="D", pcode="D", n="x")]), "AFRICA")
    assert [r["unit"] for r in p.rows] == ["Borno"]
    assert sorted(i.rule for i in p.issues) == ["duplicate_unit", "groups_not_100", "invalid_value", "invalid_value"]
    assert "Schema change" in FaoDiemFoodSecurity().parse(csv([row()], [c for c in COLS if c != "fcg_1"]), "AFRICA").structural_error
