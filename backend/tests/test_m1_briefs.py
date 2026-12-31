"""M1 review and publication: a country brief drafted from the four M1 products, then the ordinary review rules."""
from datetime import date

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


def test_brief_cites_fews_net_when_no_ch_ipc_assessment_is_in_force(client, db):
    from app.adapters import fews_net as FN
    from app.models import Brief, BriefVersion, Observation, ObservationRevision
    from app.services import exports, review
    from app.services import food_security as fs
    from tests.test_fews_net import CS, est, feat, load, maps, people
    _load()
    h = _users(client)
    load(FN.FewsNetClassification, maps(NGA=[feat(CS, 4)]))
    load(FN.FewsNetPopulation, people(NGA_current_situation=[est("2026-10", 17e6, 17_999_999)]))
    sec = lambda b, k: next(x["body"] for x in b["sections"] if x["key"] == k)  # noqa: E731
    b = client.post(f"{API}/food-security/NGA/brief", headers=h["analyst"]).json()
    assert b["claim_check"]["passed"], b["claim_check"]["problems"]
    line = next(x for x in sec(b, "findings").splitlines() if x.startswith("FEWS NET's own assessment"))
    assert "not a Cadre Harmonisé or IPC consensus classification" in line and "is 4 [c" in line
    assert "17,000,000 people [c" in line and "17,999,999 people [c" in line
    assert "FEWS NET's assessment (Oct 2026) has itself ended" in sec(b, "gaps") and "FEWS NET" in sec(b, "sources")
    cited = [c for c in b["claims"] if c["refs"][0]["run_id"] == "fews_net"]
    assert len(cited) == 3 and all(len(c["observation_ids"]) == 2 for c in cited)
    # a changed figure fails the check like any other claim
    put = lambda text: client.put(f"{API}/briefs/{b['id']}/sections", headers=h["analyst"],  # noqa: E731
                                  json={"sections": {"findings": text}}).json()["claim_check"]["passed"]
    body = sec(b, "findings")
    assert not put(body.replace("17,000,000", "18,000,000")) and put(body)
    with session_scope() as s:  # exported with its observations; a later revision of one is reported
        br = s.get(Brief, b["id"])
        v = s.query(BriefVersion).filter_by(brief_id=br.id, version=br.current_version).one()
        rows = [e for e in exports.build_document(s, br, v)["evidence"] if e["product_id"] == "fews_net"]
        assert {e["indicator_id"] for e in rows} == {"fewsnet_highest_phase", "fewsnet_phase3plus_range"} and len(rows) == 6
        assert not review.evidence_status(s, br)["updates_available"]
        o = s.get(Observation, cited[0]["observation_ids"][0])
        s.add(ObservationRevision(observation_id=o.id, previous_release_id=o.release_id, new_release_id=o.release_id,
                                  previous={}, current={}))
        s.flush()
        assert review.evidence_status(s, br)["stale_runs"] == ["fews_net"]
        s.rollback()
        # with a CH/IPC assessment in force, the brief has no FEWS NET line
        br, _ = fs.prepare_brief(s, "NGA", today=date(2025, 10, 1))
        pack = s.get(EvidencePack, s.query(BriefVersion).filter_by(brief_id=br.id).one().evidence_pack_id)
        assert "fews_net" not in pack.snapshot
        s.rollback()


def test_brief_cites_a_fews_net_range_without_a_map_and_states_no_phase(client, db):
    from app.adapters import fews_net as FN
    from app.services import food_security as fs
    from tests.test_fews_net import est, load, people
    _load()
    load(FN.FewsNetPopulation, people(NGA_current_situation=[est("2026-10", 21e6, 21_999_999)]))
    with session_scope() as s:
        _, v = fs.prepare_brief(s, "NGA", today=date(2026, 12, 31))
        assert v.claim_check["passed"], v.claim_check["problems"]
        body = next(x["body"] for x in v.sections if x["key"] == "findings")
        line = next(x for x in body.splitlines() if x.startswith("FEWS NET's own assessment"))
        assert "no phase is stated" in line and "21,000,000 people [c" in line and "highest phase" not in line
        run = s.get(EvidencePack, v.evidence_pack_id).snapshot["fews_net"]
        assert [i["role"] for i in run["inputs"]] == ["phase3plus_range"]
        s.rollback()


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


def _review_notice(client, h, nid, decision="approved"):
    n = next(x for x in client.get(f"{API}/food-security/NGA/notices", headers=h["analyst"]).json()["notices"]
             if x["id"] == nid)
    r = client.post(f"{API}/source-notices/{nid}/review", headers=h["reviewer"],
                    json={"decision": decision, "fingerprint": n["fingerprint"]})
    assert r.status_code == 200, r.text


def test_brief_quotes_approved_source_notices_as_gaps_with_citations(client, db):
    _load()
    h = _users(client)
    sec = lambda b, k: next(x["body"] for x in b["sections"] if x["key"] == k)  # noqa: E731
    draft = lambda: client.post(f"{API}/food-security/NGA/brief", headers=h["analyst"]).json()  # noqa: E731
    assert "not held as data" not in str(draft()["sections"])  # pending notices stay out
    ids = ("nga-ch-2026-11", "nga-ndhs-2024", "nga-ipc-amn-2026-10", "nga-fewsnet-2026-11")
    for nid in ids:
        _review_notice(client, h, nid)
    b = draft()
    assert b["claim_check"]["passed"], b["claim_check"]["problems"]
    gaps = sec(b, "gaps")
    assert "Cadre Harmonisé, Nigeria, November 2026 cycle" in gaps and "about 26,800,000 people [c" in gaps
    assert "stunting 39.5% [c" in gaps and "43 areas [c" in gaps and "FEWS NET" in gaps
    assert "26,800,000" not in sec(b, "findings") and "snapshop_Nigeria_nov26.pdf" in sec(b, "sources")
    cited = [c for c in b["claims"] if c["refs"][0]["run_id"] == "source_notices"]
    assert len(cited) == 9 and all(c["observation_ids"] == [] for c in cited)
    # a changed figure fails the check like any other claim
    bad = client.put(f"{API}/briefs/{b['id']}/sections", headers=h["analyst"], json={
        "sections": {"gaps": gaps.replace("26,800,000", "20,800,000")}}).json()
    assert not bad["claim_check"]["passed"]
    assert client.put(f"{API}/briefs/{b['id']}/sections", headers=h["analyst"],
                      json={"sections": {"gaps": gaps}}).json()["claim_check"]["passed"]

    # every format exports it, marked as a notice and not as an observation
    with session_scope() as s:
        from app.models import Brief, BriefVersion
        from app.services import exports
        br = s.get(Brief, b["id"])
        v = s.query(BriefVersion).filter_by(brief_id=br.id, version=br.current_version).one()
        doc = exports.build_document(s, br, v, audience_scope="public")
        rows = [e for e in doc["evidence"] if e["product_id"] == "source_notice"]
        assert len(rows) == 9 and rows[0]["period_start"] == "2026-10-01" and rows[0]["observation_id"] is None
        assert all(f(doc) for f in (exports.render_html, exports.render_pdf, exports.render_docx, exports.render_json,
                                    exports.render_csv))

    # withdrawn before publication: refused until redrafted
    assert client.post(f"{API}/briefs/{b['id']}/submit", json={}, headers=h["analyst"]).status_code == 200
    approve_all(client, h, b["id"])
    _review_notice(client, h, ids[0], "withdrawn")
    r = client.post(f"{API}/briefs/{b['id']}/publish", json={}, headers=h["publisher"])
    assert r.status_code == 409 and "no longer approved" in r.text
    st = client.get(f"{API}/briefs/{b['id']}", headers=h["analyst"]).json()["evidence_status"]
    assert st["updates_available"] and st["changed_notices"] == [ids[0]]
    _review_notice(client, h, ids[0])
    assert client.post(f"{API}/briefs/{b['id']}/publish", json={}, headers=h["publisher"]).status_code == 201
