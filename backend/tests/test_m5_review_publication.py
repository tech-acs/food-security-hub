"""M5: human review, server-enforced publication, fixed published content, exports, verification, decisions."""
import csv
import io
import json
from datetime import date, timedelta

from docx import Document
from sqlalchemy import select, update

from app.db import session_scope
from app.models import EvidencePack, ReviewItem
from app.pipeline.runner import run_ingestion
from app.services.trade import run_import_dependence, run_supplier_concentration
from tests.test_api import make_user, token
from tests.test_m4_pipeline_and_briefs import FAO_ROWS, FaoFixture, faostat_zip, load_trade_and_production

API = "/api/v1"


def _runs():
    with session_scope() as s:
        hhi = run_supplier_concentration(s, iso3="ETH", commodity="wheat", year=2023)
        dep = run_import_dependence(s, iso3="ETH", commodity="wheat", year=2023)
        return [hhi.id, dep.id]


def setup(client, stages=None, author="analyst"):
    load_trade_and_production()
    for role in ("analyst", "reviewer", "publisher", "viewer"):
        make_user(role)
    h = {r: token(client, r) for r in ("analyst", "reviewer", "publisher", "viewer")}
    pack = client.post(f"{API}/evidence-packs", json={"title": "ETH wheat", "product_run_ids": _runs()}, headers=h[author])
    assert pack.status_code == 201, pack.text
    body = {"workflow": "supply_import_risk", "pack_id": pack.json()["id"], "title": "ETH wheat supply",
            "audience": "Ministry of Trade", "geography": {"iso3": ["ETH"]}, "period": {"year": 2023}}
    if stages:
        body["review_stages"] = stages
    b = client.post(f"{API}/briefs/draft", json=body, headers=h[author])
    assert b.status_code == 201, b.text
    return h, b.json()["id"]


def approve_all(client, h, bid, who="reviewer"):
    for it in client.get(f"{API}/briefs/{bid}/review", headers=h["analyst"]).json()["items"]:
        if it["current"] and it["status"] == "pending":
            r = client.post(f"{API}/review-items/{it['id']}/respond", json={"decision": "approve"}, headers=h[who])
            assert r.status_code == 200, r.text


def test_full_lifecycle_permissions_and_exports(client):
    h, bid = setup(client)
    assert client.get(f"{API}/briefs/{bid}").status_code == 404  # draft hidden from public
    assert client.get(f"{API}/briefs/{bid}", headers=h["viewer"]).status_code == 404
    assert client.post(f"{API}/briefs/{bid}/publish", json={}, headers=h["publisher"]).status_code == 409  # still draft
    assert client.post(f"{API}/briefs/{bid}/submit", json={}, headers=h["viewer"]).status_code == 403
    r = client.post(f"{API}/briefs/{bid}/submit", json={}, headers=h["analyst"])
    assert r.status_code == 200 and r.json()["state"] == "in_review"
    items = client.get(f"{API}/briefs/{bid}/review", headers=h["analyst"]).json()["items"]
    assert len(items) == 5 and {i["status"] for i in items} == {"pending"}
    assert client.post(f"{API}/review-items/{items[0]['id']}/respond", json={"decision": "approve"},
                       headers=h["analyst"]).status_code == 403  # analysts cannot clear review items
    approve_all(client, h, bid)
    brief = client.get(f"{API}/briefs/{bid}", headers=h["analyst"]).json()
    assert brief["state"] == "approved" and brief["publication_blockers"] == []
    assert client.post(f"{API}/briefs/{bid}/publish", json={}, headers=h["reviewer"]).status_code == 403
    pub = client.post(f"{API}/briefs/{bid}/publish", json={}, headers=h["publisher"])
    assert pub.status_code == 201, pub.text
    pub = pub.json()
    assert pub["kind"] == "original" and set(pub["formats"]) == {"html", "pdf", "docx", "json", "csv"}

    public = client.get(f"{API}/briefs/{bid}").json()
    assert public["state"] == "published" and "publication_blockers" not in public
    claims = {c["id"]: c for c in public["claims"]}
    files = {}
    for fmt in pub["formats"]:
        r = client.get(f"{API}/publications/{pub['id']}/download/{fmt}")
        assert r.status_code == 200 and r.headers["x-content-sha256"] == pub["formats"][fmt]["sha256"]
        files[fmt] = r.content
    assert files["pdf"][:4] == b"%PDF"
    doc = json.loads(files["json"])
    assert doc["content_hash"] == public["content_hash"] and doc["status"]["publication"]["kind"] == "original"
    assert all(r["status"] == "approved" for r in doc["status"]["human_review"])
    page = files["html"].decode()
    for c in claims.values():
        assert f"[{c['id']}]" in page
    for a in public["assumptions"]:
        assert a.split(";")[0] in page  # every assumption is in the HTML
    word = "\n".join(p.text for p in Document(io.BytesIO(files["docx"])).paragraphs)
    assert public["title"] in word and "Assumptions" in word and "Human review: 5 of 5" in word
    rows = list(csv.DictReader(line for line in files["csv"].decode("utf-8-sig").splitlines() if not line.startswith("#")))
    assert {r["claim_id"] for r in rows} == set(claims)
    # Comtrade raw records are not confirmed for redistribution: withheld publicly, provenance kept
    comtrade = [r for r in rows if r["dataset_id"] == "comtrade-annual-bilateral"]
    assert comtrade and all(r["value_used"] == "" and r["value_withheld_reason"] and r["checksum_sha256"] for r in comtrade)
    # internal export of the same version carries the values
    internal = client.get(f"{API}/briefs/{bid}/export/csv", headers=h["analyst"]).content.decode("utf-8-sig")
    assert any(r["value_used"] for r in csv.DictReader(x for x in internal.splitlines() if not x.startswith("#")))
    assert client.get(f"{API}/briefs/{bid}/export/csv").status_code == 401
    lib = client.get(f"{API}/publications").json()
    assert [x["id"] for x in lib] == [pub["id"]]


def test_automated_check_never_completes_human_review(client):
    h, bid = setup(client)
    client.post(f"{API}/briefs/{bid}/submit", json={}, headers=h["analyst"])
    brief = client.get(f"{API}/briefs/{bid}", headers=h["analyst"]).json()
    assert brief["claim_check"]["passed"] is True and brief["state"] == "in_review"
    assert any("human review" in x for x in brief["publication_blockers"])
    r = client.post(f"{API}/briefs/{bid}/publish", json={}, headers=h["publisher"])
    assert r.status_code == 409 and "human review" in r.json()["detail"]
    with session_scope() as s:
        assert all(i.status == "pending" and i.reviewer_id is None for i in s.scalars(select(ReviewItem)))


def test_authors_cannot_clear_their_own_brief(client):
    h, bid = setup(client, author="reviewer")
    client.post(f"{API}/briefs/{bid}/submit", json={}, headers=h["reviewer"])
    item = client.get(f"{API}/briefs/{bid}/review", headers=h["reviewer"]).json()["items"][0]
    r = client.post(f"{API}/review-items/{item['id']}/respond", json={"decision": "approve"}, headers=h["reviewer"])
    assert r.status_code == 403 and "own brief" in r.json()["detail"]
    assert client.post(f"{API}/review-items/{item['id']}/respond", json={"decision": "approve"},
                       headers=h["publisher"]).status_code == 200  # a different (higher-role) person may


def test_edit_reopens_review_invalidates_changed_sections_only(client):
    h, bid = setup(client)
    client.post(f"{API}/briefs/{bid}/submit", json={}, headers=h["analyst"])
    approve_all(client, h, bid)
    gaps = next(x for x in client.get(f"{API}/briefs/{bid}", headers=h["analyst"]).json()["sections"] if x["key"] == "gaps")
    r = client.put(f"{API}/briefs/{bid}/sections", json={"sections": {"gaps": gaps["body"] + "\nNational customs data were not consulted."},
                                                        "note": "added limitation"}, headers=h["analyst"])
    assert r.status_code == 200 and r.json()["version"] == 2 and r.json()["changed_sections"] == ["gaps"]
    assert r.json()["state"] == "in_review"
    rv = client.get(f"{API}/briefs/{bid}/review", headers=h["analyst"]).json()
    cur = {i["target"]: i for i in rv["items"] if i["current"]}
    old = {i["target"]: i for i in rv["items"] if not i["current"]}
    assert cur["gaps"]["status"] == "pending" and old["gaps"]["status"] == "invalidated"
    assert all(cur[k]["status"] == "approved" and cur[k]["carried_forward_from"] for k in cur if k != "gaps")
    assert client.post(f"{API}/briefs/{bid}/publish", json={}, headers=h["publisher"]).status_code == 409
    approve_all(client, h, bid)
    assert client.post(f"{API}/briefs/{bid}/publish", json={}, headers=h["publisher"]).status_code == 201

    # an edit that introduces an uncited number fails the automated check and drops back to draft
    f = next(x for x in client.get(f"{API}/briefs/{bid}", headers=h["analyst"]).json()["sections"] if x["key"] == "findings")
    r = client.put(f"{API}/briefs/{bid}/sections", json={"sections": {"findings": f["body"] + "\nStocks fell by 40 percent."}},
                   headers=h["analyst"])
    assert r.json()["state"] == "draft" and r.json()["claim_check"]["passed"] is False
    assert client.post(f"{API}/briefs/{bid}/submit", json={}, headers=h["analyst"]).status_code == 409
    assert client.get(f"{API}/briefs/{bid}").json()["version"] == 2  # public still sees the published version


def test_request_changes_needs_comment_and_returns_to_author(client):
    h, bid = setup(client)
    client.post(f"{API}/briefs/{bid}/submit", json={}, headers=h["analyst"])
    item = client.get(f"{API}/briefs/{bid}/review", headers=h["analyst"]).json()["items"][0]
    assert client.post(f"{API}/review-items/{item['id']}/respond", json={"decision": "request_changes"},
                       headers=h["reviewer"]).status_code == 422
    r = client.post(f"{API}/review-items/{item['id']}/respond",
                    json={"decision": "request_changes", "comment": "State the reference year explicitly."},
                    headers=h["reviewer"])
    assert r.json()["brief_state"] == "changes_requested"
    rv = client.get(f"{API}/briefs/{bid}/review", headers=h["analyst"]).json()
    assert rv["items"][0]["comments"][0]["body"].startswith("State the reference")
    f = next(x for x in client.get(f"{API}/briefs/{bid}", headers=h["analyst"]).json()["sections"] if x["key"] == "findings")
    e = client.put(f"{API}/briefs/{bid}/sections", json={"sections": {"findings": f["body"] + "\nReference year: calendar 2023."}},
                   headers=h["analyst"])
    assert e.json()["state"] == "draft"
    assert client.post(f"{API}/briefs/{bid}/submit", json={}, headers=h["analyst"]).json()["state"] == "in_review"
    cur = [i for i in client.get(f"{API}/briefs/{bid}/review", headers=h["analyst"]).json()["items"] if i["current"]]
    assert next(i for i in cur if i["target"] == "findings")["status"] == "pending"


def test_stage_order_is_enforced(client):
    h, bid = setup(client, stages=["technical", "policy"])
    client.post(f"{API}/briefs/{bid}/submit", json={}, headers=h["analyst"])
    items = client.get(f"{API}/briefs/{bid}/review", headers=h["analyst"]).json()["items"]
    assert len(items) == 10
    policy = next(i for i in items if i["stage"] == "policy")
    r = client.post(f"{API}/review-items/{policy['id']}/respond", json={"decision": "approve"}, headers=h["reviewer"])
    assert r.status_code == 409 and "Earlier review stages" in r.json()["detail"]


def test_published_content_fixed_after_source_refresh_and_correction_versioning(client):
    h, bid = setup(client)
    client.post(f"{API}/briefs/{bid}/submit", json={}, headers=h["analyst"])
    approve_all(client, h, bid)
    pub1 = client.post(f"{API}/briefs/{bid}/publish", json={}, headers=h["publisher"]).json()
    before = client.get(f"{API}/briefs/{bid}").json()

    revised = [FAO_ROWS[0].replace("4000000.0", "4100000.0")] + FAO_ROWS[1:]
    assert run_ingestion("faostat-bulk-qcl", "AFRICA", adapter=FaoFixture(faostat_zip(revised)))["status"] == "succeeded"
    after = client.get(f"{API}/briefs/{bid}").json()
    assert after["content_hash"] == before["content_hash"] and after["claims"] == before["claims"]
    internal = client.get(f"{API}/briefs/{bid}", headers=h["analyst"]).json()
    assert internal["evidence_status"]["updates_available"] is True

    pack2 = client.post(f"{API}/evidence-packs", json={"title": "ETH wheat v2", "product_run_ids": _runs()},
                        headers=h["analyst"]).json()
    r = client.post(f"{API}/briefs/{bid}/redraft", json={"pack_id": pack2["id"], "note": "FAOSTAT revision"},
                    headers=h["analyst"])
    assert r.status_code == 200 and r.json()["version"] == 2 and r.json()["state"] == "draft"
    assert client.get(f"{API}/briefs/{bid}").json()["version"] == 1  # public unchanged while v2 is drafted
    client.post(f"{API}/briefs/{bid}/submit", json={}, headers=h["analyst"])
    approve_all(client, h, bid)
    assert client.post(f"{API}/briefs/{bid}/publish", json={"kind": "correction"},
                       headers=h["publisher"]).status_code == 422  # correction notice required
    pub2 = client.post(f"{API}/briefs/{bid}/publish", json={"kind": "correction", "note": "Production revised by FAOSTAT."},
                       headers=h["publisher"]).json()
    assert pub2["supersedes_id"] == pub1["id"]
    now = client.get(f"{API}/briefs/{bid}").json()
    assert now["version"] == 2 and now["state"] == "corrected" and now["content_hash"] != before["content_hash"]
    old = client.get(f"{API}/briefs/{bid}?version=1").json()
    assert old["content_hash"] == before["content_hash"] and old["publication"]["status"] == "corrected"
    hist = client.get(f"{API}/publications?include_history=true").json()
    assert {(x["id"], x["status"]) for x in hist} == {(pub1["id"], "corrected"), (pub2["id"], "current")}
    # stored artifacts of the first publication are unchanged
    j1 = json.loads(client.get(f"{API}/publications/{pub1['id']}/download/json").content)
    assert j1["content_hash"] == before["content_hash"]
    audit = [a["action"] for a in client.get(f"{API}/briefs/{bid}/audit", headers=h["analyst"]).json()]
    assert "brief.redraft" in audit and audit.count("brief.state") >= 6


def test_blocking_verification_request_prevents_publication(client):
    h, bid = setup(client)
    claim = client.get(f"{API}/briefs/{bid}", headers=h["analyst"]).json()["claims"][0]["id"]
    vr = client.post(f"{API}/verification-requests", json={
        "brief_id": bid, "claim_ids": [claim], "addressed_to": "National statistics office",
        "question": "Please confirm the 2023 wheat import volume.", "due_date": str(date.today() - timedelta(days=1))},
        headers=h["analyst"])
    assert vr.status_code == 201 and vr.json()["observation_ids"] and vr.json()["overdue"] is True
    client.post(f"{API}/briefs/{bid}/submit", json={}, headers=h["analyst"])
    approve_all(client, h, bid)
    r = client.post(f"{API}/briefs/{bid}/publish", json={}, headers=h["publisher"])
    assert r.status_code == 409 and "verification" in r.json()["detail"]
    client.post(f"{API}/verification-requests/{vr.json()['id']}/response",
                json={"status": "disputed", "response": "Customs figure differs."}, headers=h["analyst"])
    assert client.post(f"{API}/briefs/{bid}/publish", json={}, headers=h["publisher"]).status_code == 409
    ok = client.post(f"{API}/verification-requests/{vr.json()['id']}/response",
                     json={"status": "confirmed", "response": "Confirmed after reconciliation (letter ref. 12)."},
                     headers=h["analyst"])
    assert ok.json()["status"] == "confirmed" and len(ok.json()["history"]) == 3
    assert client.post(f"{API}/briefs/{bid}/publish", json={}, headers=h["publisher"]).status_code == 201


def test_restricted_pack_cannot_be_published(client):
    h, bid = setup(client)
    with session_scope() as s:
        s.execute(update(EvidencePack).values(restricted=True))
    make_user("admin", restricted=True)
    a = token(client, "admin")
    client.post(f"{API}/briefs/{bid}/submit", json={}, headers=a)
    approve_all(client, h | {"analyst": a}, bid)
    r = client.post(f"{API}/briefs/{bid}/publish", json={}, headers=a)
    assert r.status_code == 409 and "restricted" in r.json()["detail"]
    assert client.get(f"{API}/briefs/{bid}", headers=h["analyst"]).status_code == 404  # no restricted access


def test_decisions_actions_and_follow_up(client):
    h, bid = setup(client)
    client.post(f"{API}/briefs/{bid}/submit", json={}, headers=h["analyst"])
    approve_all(client, h, bid)
    pub = client.post(f"{API}/briefs/{bid}/publish", json={}, headers=h["publisher"]).json()
    assert client.get(f"{API}/decisions").status_code == 401
    d = client.post(f"{API}/decisions", json={"publication_id": pub["id"], "decided_by_institution": "Ministry of Trade",
                                              "decision_date": "2026-12-01", "summary": "Diversify wheat import origins."},
                    headers=h["analyst"])
    assert d.status_code == 201 and d.json()["brief_id"] == bid
    act = client.post(f"{API}/decisions/{d.json()['id']}/actions", json={
        "description": "Open tender to two additional origins", "responsible_institution": "Grain board",
        "deadline": str(date.today() - timedelta(days=3)), "follow_up_date": str(date.today())}, headers=h["analyst"]).json()
    assert act["overdue"] and act["follow_up_due"] and act["status"] == "planned"
    aid = act["id"]
    assert client.patch(f"{API}/actions/{aid}", json={"status": "done"}, headers=h["analyst"]).status_code == 422
    assert client.patch(f"{API}/actions/{aid}", json={"status": "blocked"}, headers=h["analyst"]).status_code == 422
    assert client.patch(f"{API}/actions/{aid}", json={"add_evidence": [{"kind": "observation", "id": "nope"}]},
                        headers=h["analyst"]).status_code == 422
    done = client.patch(f"{API}/actions/{aid}", json={"status": "done", "note": "Tender awarded",
                                                      "add_evidence": [{"kind": "publication", "id": pub["id"]}]},
                        headers=h["analyst"]).json()
    assert done["status"] == "done" and not done["overdue"] and len(done["history"]) == 2
    assert client.patch(f"{API}/actions/{aid}", json={"status": "in_progress"}, headers=h["analyst"]).status_code == 409
    summary = client.get(f"{API}/register/summary", headers=h["analyst"]).json()
    assert summary["decisions"] == 1 and summary["actions"]["done"] == 1
    rev = client.patch(f"{API}/decisions/{d.json()['id']}", json={"status": "revised", "summary": "Diversify origins and stocks.",
                                                                    "note": "Cabinet amendment"}, headers=h["analyst"]).json()
    assert rev["status"] == "revised" and rev["history"][-1]["previous_summary"].startswith("Diversify wheat")


def test_carry_forward_skips_unsubmitted_versions_and_names_and_questions(client):
    h, bid = setup(client)
    client.post(f"{API}/briefs/{bid}/submit", json={}, headers=h["analyst"])
    approve_all(client, h, bid)
    client.post(f"{API}/briefs/{bid}/publish", json={}, headers=h["publisher"])
    secs = {x["key"]: x["body"] for x in client.get(f"{API}/briefs/{bid}", headers=h["analyst"]).json()["sections"]}
    bad = client.put(f"{API}/briefs/{bid}/sections", json={"sections": {"findings": secs["findings"] + "\nUp 40 percent."}},
                     headers=h["analyst"]).json()
    assert bad["claim_check"]["passed"] is False  # v2 never submitted
    client.put(f"{API}/briefs/{bid}/sections", json={"sections": {"findings": secs["findings"],
                                                                 "gaps": secs["gaps"] + "\nCustoms not consulted."}},
               headers=h["analyst"])  # v3: findings back to the reviewed v1 text, gaps changed
    client.post(f"{API}/briefs/{bid}/submit", json={}, headers=h["analyst"])
    cur = {i["target"]: i for i in client.get(f"{API}/briefs/{bid}/review", headers=h["analyst"]).json()["items"]
           if i["current"]}
    assert cur["findings"]["status"] == "approved" and cur["findings"]["carried_forward_from"]
    assert cur["gaps"]["status"] == "pending"
    audit = client.get(f"{API}/briefs/{bid}/audit", headers=h["analyst"]).json()
    assert any(a["actor"] == "reviewer" for a in audit)
    assert client.get(f"{API}/briefs/{bid}/versions", headers=h["analyst"]).json()[0]["created_by_name"] == "analyst"
    q = client.post(f"{API}/questions", json={"question": "Is wheat supply at risk?", "workflow": "supply_import_risk"},
                    headers=h["analyst"]).json()
    u = client.patch(f"{API}/questions/{q['id']}", json={"status": "answered", "note": "Brief published"},
                     headers=h["analyst"]).json()
    assert u["status"] == "answered" and u["history"][-1]["from"] == "open"
    r = client.get(f"{API}/publications", headers={"Origin": "http://localhost:3000"})
    assert "x-content-sha256" in r.headers.get("access-control-expose-headers", "").lower()
    assert len(client.get(f"{API}/publications?offset=1").json()) == 0
