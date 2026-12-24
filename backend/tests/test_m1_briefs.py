"""M1 review and publication: a country brief drafted from the four M1 products, then the ordinary review rules."""
from app.adapters.cadre_harmonise import FsnwgCadreHarmonise
from app.adapters.faostat_fs import FaostatFoodSecurity, FaostatHealthyDiet
from app.db import session_scope
from app.models import EvidencePack, ProductRun
from app.pipeline.runner import run_ingestion
from tests.test_api import make_user, token
from tests.test_cadre_harmonise import base_rows, workbook
from tests.test_m1_food_security import cahd_file, fs_file
from tests.test_m5_review_publication import approve_all
from tests.test_m6_baseline_climate import fixture

API = "/api/v1"


def _load():
    for ds, cls, data, ext in (("fsnwg-cadre-harmonise", FsnwgCadreHarmonise, workbook(base_rows()), ".xlsx"),
                               ("faostat-bulk-fs", FaostatFoodSecurity, fs_file(), ".zip"),
                               ("faostat-bulk-cahd", FaostatHealthyDiet, cahd_file(), ".zip")):
        assert run_ingestion(ds, "AFRICA", adapter=fixture(cls, data, ext))["status"] == "succeeded"


def _users(client):
    for role in ("analyst", "reviewer", "publisher", "viewer"):
        make_user(role)
    return {r: token(client, r) for r in ("analyst", "reviewer", "publisher", "viewer")}


def test_country_brief_is_drafted_cited_reviewed_and_published(client, db):
    _load()
    h = _users(client)
    assert client.post(f"{API}/food-security/NGA/brief").status_code == 401
    assert client.post(f"{API}/food-security/NGA/brief", headers=h["viewer"]).status_code == 403
    r = client.post(f"{API}/food-security/NGA/brief", json={"audience": "ECA Subregional Office"}, headers=h["analyst"])
    assert r.status_code == 201, r.text
    b = r.json()
    assert b["workflow"] == "food_security_situation" and b["state"] == "draft" and b["geography"] == {"iso3": "NGA"}
    assert b["title"].startswith("Nigeria: food security and nutrition situation")
    assert b["claim_check"]["passed"], b["claim_check"]["problems"]
    findings = next(x["body"] for x in b["sections"] if x["key"] == "findings")
    # every figure cites the pack, the validity is stated in words, the projection is labelled
    assert "300 people [c1] were in Phase 3 or above, 15.0% [c2] of the population analysed" in findings
    assert "(reference period ended)" in findings and "were projected to be in Phase 3 or above" in findings
    assert "Unable to afford a healthy diet" in findings or "Moderate or severe food insecurity" in findings
    gaps = next(x["body"] for x in b["sections"] if x["key"] == "gaps")
    assert "No active CH/IPC assessment is loaded in M1" in gaps and "only part of the usual area" in gaps
    with session_scope() as s:  # four persisted runs with their inputs, frozen in one pack
        pack = s.get(EvidencePack, b["evidence_pack_id"])
        assert pack.status == "frozen" and len(pack.product_run_ids) == 4
        assert {s.get(ProductRun, i).product_id for i in pack.product_run_ids} == {
            "acute_fi_situation", "assessment_timeline", "nutrition_diet_profile", "source_comparison"}
    # drafts are internal: the public sees no brief, the summary says nothing is published
    assert client.get(f"{API}/food-security/NGA/briefs").json() == []
    assert [x["state"] for x in client.get(f"{API}/food-security/NGA/briefs", headers=h["analyst"]).json()] == ["draft"]
    assert client.get(f"{API}/food-security/NGA/summary").json()["brief"] is None

    # an uncited affordability statement fails the automated check; citing FAO's published measure does not
    bad = client.put(f"{API}/briefs/{b['id']}/sections", headers=h["analyst"], json={
        "sections": {"assumptions": "Households cannot afford a healthy diet."}}).json()
    assert not bad["claim_check"]["passed"]
    assert any("affordability" in p["problem"] for p in bad["claim_check"]["problems"])
    ok = client.put(f"{API}/briefs/{b['id']}/sections", headers=h["analyst"], json={
        "sections": {"assumptions": "Read each measure with its own period."}}).json()
    assert ok["claim_check"]["passed"], ok["claim_check"]["problems"]

    # the ordinary review and publication rules
    assert client.post(f"{API}/briefs/{b['id']}/publish", json={}, headers=h["publisher"]).status_code == 409
    assert client.post(f"{API}/briefs/{b['id']}/submit", json={}, headers=h["analyst"]).status_code == 200
    approve_all(client, h, b["id"])
    pub = client.post(f"{API}/briefs/{b['id']}/publish", json={}, headers=h["publisher"])
    assert pub.status_code == 201, pub.text
    public = client.get(f"{API}/food-security/NGA/briefs").json()
    assert len(public) == 1 and public[0]["publication"]["id"] == pub.json()["id"]
    sm = client.get(f"{API}/food-security/NGA/summary").json()
    assert sm["brief"]["id"] == b["id"] and sm["brief"]["publication"]["version"] == 3
    assert client.get(f"{API}/briefs/{b['id']}").status_code == 200  # published: readable without signing in
    ready = {p["id"]: p["readiness"] for p in client.get(f"{API}/modules/M1").json()["products"]}
    assert ready["acute_fi_situation"]["stage"] == "published"
    assert ready["acute_fi_situation"]["evaluation"]["publication_status"] == "1 current publications"


def test_no_brief_without_an_eligible_result(client, db):
    h = _users(client)
    r = client.post(f"{API}/food-security/KEN/brief", headers=h["analyst"])
    assert r.status_code == 422 and "nothing to review" in r.json()["detail"]
    assert client.post(f"{API}/food-security/FRA/brief", headers=h["analyst"]).status_code == 404


def test_below_threshold_values_read_below():
    from app.services.briefs import M1_TERMS, _food_security_sections, check_claims
    pt = lambda v, per, flags: {"value": v, "period": per, "unit": "% of population",  # noqa: E731
                                "evidence_type": "modelled_estimate", "flags": flags}
    run = {"run_id": "r1", "product_id": "nutrition_diet_profile", "module_id": "M1", "status": "accepted",
           "eligibility": {}, "inputs": [], "outputs": {"interpretation": "x", "rows": [
               {"indicator": "undernourishment_prevalence", "label": "Prevalence of undernourishment",
                "latest": pt(2.5, "2022-2024", ["below_threshold"]), "earlier": pt(3.1, "2017-2019", [])}]}}
    snap = {"runs": [run], "labels": dict(M1_TERMS)}
    findings, gaps, assumptions, claims = _food_security_sections(snap)
    assert findings == ["Prevalence of undernourishment: below 2.5% [c1] in 2022-2024 (modelled estimate), "
                        "against 3.1% [c2] in 2017-2019."]
    assert check_claims([{"key": "findings", "heading": "F", "body": findings[0]}], claims, snap)["passed"]
