"""M4 adapters (synthetic fixtures), evidence-pack immutability, claim checks and brief access control."""
import io
import json
import zipfile
from datetime import date

from sqlalchemy import func, select

from app.adapters.base import Acquired
from app.adapters.comtrade import ComtradeAnnual
from app.adapters.faostat_qcl import FaostatQcl
from app.db import session_scope
from app.models import EvidencePack, Observation
from app.pipeline.runner import run_ingestion
from app.services.briefs import check_claims, create_evidence_pack, draft_brief
from app.services.products import run_affordability, run_price_change
from app.services.trade import run_import_dependence, run_supplier_concentration
from tests.test_api import make_user, token
from tests.test_ingestion import BASE, ingest


# ------------------------------------------------------------------ fixtures
def comtrade_doc(rows_2023, cap=False):
    def r(cmd, flow, partner, value, kg):
        return {"cmdCode": cmd, "flowCode": flow, "partnerCode": partner, "primaryValue": value, "cifvalue": value,
                "fobvalue": None, "netWgt": kg, "qtyUnitCode": 8, "isQtyEstimated": False, "isNetWgtEstimated": False,
                "customsCode": "C00", "motCode": 0, "mosCode": "0", "partner2Code": 0, "classificationCode": "H6",
                "isReported": True}
    data = [r(*x) for x in rows_2023]
    data.append(dict(r("1001", "M", 643, 1, 1), customsCode="C01"))  # non-total breakdown: must be ignored
    return {"endpoint": "test", "reporter": "ETH", "reporter_m49": 231, "years": [2023], "hs_codes": "1001,1005",
            "responses": [{"params": {"period": "2023"}, "count": 500 if cap else len(data), "data": data}],
            "partner_reference": {"643": {"iso3": "RUS", "name": "Russian Federation", "is_group": False},
                                  "804": {"iso3": "UKR", "name": "Ukraine", "is_group": False}}}


WHEAT = [("1001", "M", 0, 300_000_000, 1_000_000_000), ("1001", "M", 643, 225_000_000, 750_000_000),
         ("1001", "M", 804, 75_000_000, 250_000_000), ("1001", "X", 0, 1_000_000, 2_000_000)]


class ComtradeFixture(ComtradeAnnual):
    def __init__(self, doc):
        super().__init__([2023])
        self.doc = doc

    def acquire(self, scope):
        return Acquired(json.dumps(self.doc, sort_keys=True).encode(), "test://comtrade", "application/json",
                        "fixture", None, "test", {"dataset_source": "TEST FIXTURE"}, ".json")


def faostat_zip(rows):
    head = "Area Code,Area Code (M49),Area,Item Code,Item Code (CPC),Item,Element Code,Element,Unit,Y2023,Y2023F,Y2023N\n"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        # fixed timestamp: identical content must give identical bytes (no_change is checksum-based)
        z.writestr(zipfile.ZipInfo("Production_Crops_Livestock_E_Africa.csv", date_time=(2025, 1, 1, 0, 0, 0)),
                   head + "".join(rows))
    return buf.getvalue()


class FaoFixture(FaostatQcl):
    def __init__(self, content):
        self.content = content

    def acquire(self, scope):
        return Acquired(self.content, "test://fao", "application/zip", "fixture", None, "test", {}, ".zip")


FAO_ROWS = ["238,'231,Ethiopia,15,'0111,Wheat,5510,Production,t,4000000.0,A,\n",
            "238,'231,Ethiopia,56,'0112,Maize (corn),5510,Production,t,,M,\n",
            "206,'736,Sudan (former),15,'0111,Wheat,5510,Production,t,1.0,A,\n",
            "238,'231,Ethiopia,15,'0111,Wheat,5312,Area harvested,ha,2000000.0,E,\n"]


def load_trade_and_production():
    assert run_ingestion("comtrade-annual-bilateral", "ETH", adapter=ComtradeFixture(comtrade_doc(WHEAT)))["status"] == "succeeded"
    assert run_ingestion("faostat-bulk-qcl", "AFRICA", adapter=FaoFixture(faostat_zip(FAO_ROWS)))["status"] == "succeeded"


# ------------------------------------------------------------------ adapters
def test_faostat_flags_missing_and_boundary_change(db):
    r = run_ingestion("faostat-bulk-qcl", "AFRICA", adapter=FaoFixture(faostat_zip(FAO_ROWS)))
    assert r["status"] == "succeeded" and r["stats"]["inserted"] == 3 and r["stats"]["warnings"] == 1
    with session_scope() as s:
        maize = s.scalar(select(Observation).where(Observation.commodity_id == "fao:56"))
        assert maize.value is None and maize.availability == "missing" and "flag M" in maize.missing_reason
        area = s.scalar(select(Observation).where(Observation.indicator_id == "area_harvested"))
        assert area.evidence_type == "modelled_estimate" and "fao_estimated" in area.quality_flags
    again = run_ingestion("faostat-bulk-qcl", "AFRICA", adapter=FaoFixture(faostat_zip(FAO_ROWS)))
    assert again["status"] == "no_change"


def test_comtrade_world_partners_and_reporting_gaps(db):
    r = run_ingestion("comtrade-annual-bilateral", "ETH", adapter=ComtradeFixture(comtrade_doc(WHEAT)))
    assert r["status"] == "succeeded"
    with session_scope() as s:
        gaps = s.scalars(select(Observation).where(Observation.availability == "missing")).all()
        # maize (1005) imports+exports have no World row -> value and quantity gaps for each flow
        assert {(g.commodity_id, g.flow) for g in gaps} == {("hs:1005", "import"), ("hs:1005", "export")}
        assert all("reporting_gap" in g.quality_flags for g in gaps)
        assert s.scalar(select(func.count()).select_from(Observation).where(Observation.partner_iso3 == "RUS")) == 2


def test_comtrade_capped_response_is_quarantined(db):
    r = run_ingestion("comtrade-annual-bilateral", "ETH", adapter=ComtradeFixture(comtrade_doc(WHEAT, cap=True)))
    assert r["status"] == "quarantined" and "truncated" in r["error"]


# ------------------------------------------------------------------ products over persisted data
def test_concentration_and_dependence_runs(db):
    load_trade_and_production()
    with session_scope() as s:
        hhi = run_supplier_concentration(s, iso3="ETH", commodity="wheat", year=2023)
        assert hhi.status == "accepted" and hhi.outputs["hhi"] == 6250.0  # 75% / 25%
        dep = run_import_dependence(s, iso3="ETH", commodity="wheat", year=2023)
        # 1,000,000 t / (4,000,000 + 1,000,000 - 2,000 t)
        assert dep.status == "accepted" and abs(dep.outputs["import_dependence_pct"] - 20.01) < 0.01
        maize = run_import_dependence(s, iso3="ETH", commodity="maize", year=2023)
        assert maize.status == "ineligible"


# ------------------------------------------------------------------ packs and briefs
def _supply_pack(s):
    hhi = run_supplier_concentration(s, iso3="ETH", commodity="wheat", year=2023)
    dep = run_import_dependence(s, iso3="ETH", commodity="wheat", year=2023)
    return create_evidence_pack(s, title="ETH wheat", product_run_ids=[hhi.id, dep.id])


def test_supply_brief_claims_resolve_and_tampering_is_detected(db):
    load_trade_and_production()
    with session_scope() as s:
        pack = _supply_pack(s)
        brief, v = draft_brief(s, workflow="supply_import_risk", pack_id=pack.id, title="t", audience=None,
                               geography={"iso3": ["ETH"]}, period={"year": 2023})
        assert v.claim_check["passed"], v.claim_check["problems"]
        assert brief.state == "draft" and v.claims and all(c["refs"] for c in v.claims)
        tampered = [dict(c) for c in v.claims]
        tampered[0]["value"] = 1.0
        assert not check_claims(v.sections, tampered, pack.snapshot)["passed"]
        bad_text = [dict(sec) for sec in v.sections]
        bad_text[0]["body"] += "\nETH: stocks fell by 40 percent."
        assert not check_claims(bad_text, v.claims, pack.snapshot)["passed"]


def test_evidence_pack_is_fixed_after_source_revision(db):
    ingest(BASE)
    with session_scope() as s:
        run = run_price_change(s, iso3="ETH", market_id="wfp:ETH:1", commodity_id="wfp:67", price_type="retail",
                               current_period=date(2026, 9, 1), reference_period=date(2026, 1, 1))
        pack = create_evidence_pack(s, title="p", product_run_ids=[run.id])
        pack_id, before = pack.id, pack.snapshot_hash
        value_before = pack.snapshot["runs"][0]["outputs"]["percent_change"]
    ingest(BASE.replace(",8600,", ",8800,"))  # provider revision
    with session_scope() as s:
        pack = s.get(EvidencePack, pack_id)
        assert pack.snapshot_hash == before and pack.snapshot["runs"][0]["outputs"]["percent_change"] == value_before
        try:
            create_evidence_pack(s, title="p2", product_run_ids=[run.id])
            raise AssertionError("stale run must not be packed")
        except ValueError as e:
            assert "stale" in str(e)


def test_price_brief_without_resource_is_price_pressure_only(db):
    ingest(BASE)
    with session_scope() as s:
        out = run_affordability(s, iso3="ETH", market_id="wfp:ETH:1", period=date(2026, 1, 1),
                                basket=[{"commodity_id": "wfp:67", "quantity": 15, "unit": "kg"}],
                                basket_name="test basket", basket_basis="per_household_per_month", currency="ETB")
        pack = create_evidence_pack(s, title="p", product_run_ids=[out["basket_run_id"], out["purchasing_power_run_id"]])
        _, v = draft_brief(s, workflow="price_affordability", pack_id=pack.id, title="t", audience=None,
                           geography={}, period={})
        assert v.claim_check["passed"], v.claim_check["problems"]
        gaps = next(sec for sec in v.sections if sec["key"] == "gaps")["body"]
        assert "food-price pressure review" in gaps
        findings = [dict(sec) for sec in v.sections]
        findings[0]["body"] += "\nHouseholds can no longer afford the basket."
        assert not check_claims(findings, v.claims, pack.snapshot)["passed"]


def test_price_brief_with_matched_wage_allows_affordability(db):
    ingest(BASE)
    with session_scope() as s:
        out = run_affordability(s, iso3="ETH", market_id="wfp:ETH:1", period=date(2026, 9, 1),
                                basket=[{"commodity_id": "wfp:67", "quantity": 15, "unit": "kg"}],
                                basket_name="test basket", basket_basis="per_household_per_month", currency="ETB")
        pack = create_evidence_pack(s, title="p", product_run_ids=[out["basket_run_id"], out["purchasing_power_run_id"]])
        _, v = draft_brief(s, workflow="price_affordability", pack_id=pack.id, title="t", audience=None,
                           geography={}, period={})
        assert v.claim_check["passed"], v.claim_check["problems"]
        assert "labour days" in v.sections[0]["body"]


def test_draft_briefs_hidden_from_public_and_viewers_cannot_pack(client):
    load_trade_and_production()
    make_user("analyst")
    make_user("viewer")
    with session_scope() as s:  # noqa: F811
        hhi = run_supplier_concentration(s, iso3="ETH", commodity="wheat", year=2023)
        run_id = hhi.id
    h = token(client, "analyst")
    assert client.post("/api/v1/evidence-packs", json={"title": "x", "product_run_ids": [run_id]},
                       headers=token(client, "viewer")).status_code == 403
    pack = client.post("/api/v1/evidence-packs", json={"title": "x", "product_run_ids": [run_id]}, headers=h).json()
    b = client.post("/api/v1/briefs/draft", json={"workflow": "supply_import_risk", "pack_id": pack["id"],
                                                  "title": "draft"}, headers=h).json()
    assert client.get(f"/api/v1/briefs/{b['id']}").status_code == 404
    assert client.get(f"/api/v1/briefs/{b['id']}", headers=h).status_code == 200
    assert b["id"] not in [x["id"] for x in client.get("/api/v1/briefs").json()]
    assert client.get(f"/api/v1/evidence-packs/{pack['id']}").status_code == 401


def test_mixed_gap_and_value_rows_insert_in_one_batch(db):
    # Regression: gap rows carry missing_reason, value rows omit it; executemany needs uniform keys.
    gap_first = [("1005", "X", 0, 5, 10)] + WHEAT  # forces a mix of shapes in the same insert batch
    r = run_ingestion("comtrade-annual-bilateral", "ETH", adapter=ComtradeFixture(comtrade_doc(gap_first)))
    assert r["status"] == "succeeded", r["error"]


def test_assumed_zero_exports_is_explicit_in_brief(db):
    load_trade_and_production()
    with session_scope() as s:
        dep = run_import_dependence(s, iso3="ETH", commodity="maize", year=2023,
                                    assume_zero_exports_when_unreported=True)
        assert dep.status == "ineligible"  # maize production is flag M (missing): assumption cannot rescue it
    doc = comtrade_doc([("1001", "M", 0, 300_000_000, 1_000_000_000), ("1001", "M", 643, 300_000_000, 1_000_000_000)])
    run_ingestion("comtrade-annual-bilateral", "ETH", adapter=ComtradeFixture(doc))
    with session_scope() as s:
        dep = run_import_dependence(s, iso3="ETH", commodity="wheat", year=2023, assume_zero_exports_when_unreported=True)
        assert dep.status == "accepted" and dep.outputs["exports_t"] == 0.0
        pack = create_evidence_pack(s, title="p", product_run_ids=[dep.id])
        _, v = draft_brief(s, workflow="supply_import_risk", pack_id=pack.id, title="t", audience=None,
                           geography={}, period={})
        assert "exports assumed zero" in next(sec for sec in v.sections if sec["key"] == "assumptions")["body"]


def test_gap_only_indicator_is_reported_missing_in_profile(client):
    # maize (HS 1005) has only reporting-gap records: it must not appear as available
    run_ingestion("comtrade-annual-bilateral", "ETH", adapter=ComtradeFixture(comtrade_doc(WHEAT)))
    rows = {r["indicator_id"]: r for r in client.get("/api/v1/countries/ETH/profile").json()["indicators"]}
    assert rows["import_value"]["availability"] == "available"  # wheat is reported
    assert rows["import_value"]["observations"] == 3  # world + 2 partners; maize gap records not counted
    eth = next(c for c in client.get("/api/v1/countries").json() if c["iso3"] == "ETH")
    assert eth["indicators_available"] >= 2
