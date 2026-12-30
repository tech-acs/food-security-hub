"""M1 policy briefs: framed before evidence, planned with waivers, judged by a person, checked, signed off and cleared."""
import copy
import re
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.db import session_scope
from app.models import AIRequest, Brief, BriefVersion, DecisionQuestion, EvidencePack, Observation
from app.registry import policy_briefs as R, policy_options as O
from app.services import ai, brief_checks, exports, food_security as fs, policy_brief as P, review
from tests.test_ai import _use, enabled, FakeClient  # noqa: F401  (`enabled` is a fixture)
from tests.test_m1_briefs import API, _users
from tests.test_m1_briefs import _load as _load_basic
from tests.test_m5_review_publication import approve_all

FRAME = {"domain": "situation", "question": "What does the food security situation require from government this year?",
         "owner": "Ministry of Agriculture and Food Security", "purpose": "Agree the response plan and its lead institution",
         "why_now": "The national response plan is due for approval this quarter.", "audience_layer": "L1",
         "edition": "retrospective"}


def _load():
    """The M1 fixtures, plus one child nutrition survey so that the nutrition profile is eligible."""
    _load_basic()
    with session_scope() as s:
        rel = s.scalars(select(Observation).where(Observation.indicator_id == "undernourishment_prevalence",
                                                  Observation.iso3 == "NGA")).first()
        s.add(Observation(**{c.name: getattr(rel, c.name) for c in Observation.__table__.columns if c.name not in ("id",)} | {
            "record_key": "test-stunting", "source_record_id": "t", "upstream_key": "t", "indicator_id": "stunting_prevalence",
            "evidence_type": "survey_estimate", "value": 39.5, "original_value": 39.5, "unit": "% of children under 5",
            "period_start": date(2023, 1, 1), "period_end": date(2023, 12, 31), "quality_flags": []}))


def create(client, h, **kw):
    r = client.post(f"{API}/food-security/NGA/policy-brief", json=FRAME | kw, headers=h["analyst"])
    assert r.status_code == 201, r.text
    return r.json()


def sec(b, k):
    return next(x["body"] for x in b["sections"] if x["key"] == k)


def get(client, h, bid):
    return client.get(f"{API}/briefs/{bid}", headers=h["analyst"]).json()


def flow(client, h, bid, who="analyst"):
    r = client.get(f"{API}/briefs/{bid}/workflow", headers=h[who])
    assert r.status_code == 200, r.text
    return r.json()


def failing(w):
    return {c["id"] for c in w["checks"] if c["status"] == "fail"}


REC = {"actor": "Ministry of Agriculture", "action": "Extend seasonal food assistance to the areas in Phase 3 or above.",
       "horizon": "immediate", "expected_effect": "Fewer households would have to cut meals.", "evidence": ["c1"]}


def judge(client, h, bid, implications="The 300 people [c1] in Phase 3 or above would need support first.", recs=(REC,), version=None, expect=200):
    r = client.put(f"{API}/briefs/{bid}/judgment", headers=h["analyst"], json={
        "base_version": version or get(client, h, bid)["version"], "implications": implications, "recommendations": list(recs)})
    assert r.status_code == expect, r.text
    return r.json()


def sign(client, h, bid, expect=200, **kw):
    w = flow(client, h, bid)
    r = client.put(f"{API}/briefs/{bid}/signoff", headers=h["analyst"],
                   json={"content_hash": w["content_hash"], "sections": w["sign_sections"]} | kw)
    assert r.status_code == expect, r.text
    return r


def submit(client, h, bid):
    return client.post(f"{API}/briefs/{bid}/submit", json={}, headers=h["analyst"])


def full_clearance(w, **kw):
    answers = {i["id"]: {"answer": "acceptable", "reason": "Checked against the published CH results, 2026-12-29" if i["needs_source"] else ""}
               for i in w["checklist"]["items"]}
    return {"content_hash": w["content_hash"], "checklist_fingerprint": w["checklist"]["fingerprint"], "answers": answers,
            "suitability": {p: {"verdict": "suitable"} for p in w["judged_products"]}, "authorize": True} | kw


def clear(client, h, bid, who="reviewer", **kw):
    return client.put(f"{API}/briefs/{bid}/clearance", headers=h[who], json=full_clearance(flow(client, h, bid), **kw))


def publish(client, h, **kw):
    b = create(client, h, **kw)
    judge(client, h, b["id"])
    sign(client, h, b["id"])
    assert (r := submit(client, h, b["id"])).status_code == 200, r.text
    approve_all(client, h, b["id"])
    assert (r := clear(client, h, b["id"])).status_code == 200, r.text
    r = client.post(f"{API}/briefs/{b['id']}/publish", json={}, headers=h["publisher"])
    assert r.status_code == 201, r.text
    return b["id"], r.json()


def test_whole_workflow_from_decision_to_publication(client, db):
    _load()
    h = _users(client)
    b = create(client, h)
    assert [x["key"] for x in b["sections"]] == ["summary", "findings", "implications", "gaps", "assumptions", "methods", "sources"]
    assert b["claim_check"]["passed"], b["claim_check"]["problems"]
    assert "300 people [c" in sec(b, "summary") and sec(b, "implications") == ""
    w = flow(client, h, b["id"])
    assert failing(w) == {"implications", "recommendations"} and w["current"] == 5
    assert all(c["section"] and (c["status"] == "pass" or c["action"]) for c in w["checks"])
    # nothing to review until judged and signed
    assert submit(client, h, b["id"]).status_code == 409
    judge(client, h, b["id"])
    r = submit(client, h, b["id"])
    assert r.status_code == 409 and "signed off" in r.text
    sign(client, h, b["id"], expect=422, sections=["summary"])
    sign(client, h, b["id"], expect=409, content_hash="0" * 64)
    sign(client, h, b["id"])
    # an edit makes the sign-off void
    judge(client, h, b["id"], implications="The 300 people [c1] in Phase 3 or above need support first.")
    assert submit(client, h, b["id"]).status_code == 409
    sign(client, h, b["id"])
    assert submit(client, h, b["id"]).status_code == 200
    # authorizing needs every section approved; approving every section does not authorize
    r = clear(client, h, b["id"])
    assert r.status_code == 409 and "not every section is approved" in r.text
    assert flow(client, h, b["id"], "reviewer")["my_clearance"]["answers"]["question"]["answer"] == "acceptable"  # kept
    approve_all(client, h, b["id"])
    assert get(client, h, b["id"])["state"] == "in_review"
    assert client.post(f"{API}/briefs/{b['id']}/publish", json={}, headers=h["publisher"]).status_code == 409
    assert clear(client, h, b["id"]).json()["state"] == "approved"
    pub = client.post(f"{API}/briefs/{b['id']}/publish", json={}, headers=h["publisher"])
    assert pub.status_code == 201, pub.text
    assert set(pub.json()["formats"]) == set(exports.FORMATS) | {f"{x}-{f}" for x in ("L1", "L2", "L4") for f in ("html", "pdf", "docx")}
    one = client.get(f"{API}/publications/{pub.json()['id']}/download/L1-pdf")
    assert one.status_code == 200 and one.content[:4] == b"%PDF" and "-L1.pdf" in one.headers["content-disposition"]
    public = client.get(f"{API}/briefs/{b['id']}").json()
    assert public["decision"]["owner"] == FRAME["owner"] and "plan" not in public["decision"]
    assert public["checks_since_clearance"] == [] and "publication_blockers" not in public


def test_decision_is_on_record_before_evidence_and_kept_when_none_exists(client, db):
    h = _users(client)
    r = client.post(f"{API}/food-security/KEN/policy-brief", json=FRAME, headers=h["analyst"])
    assert r.status_code == 422 and "none of the planned evidence" in r.text
    with session_scope() as s:
        q = s.scalars(select(DecisionQuestion)).one()
        assert q.question == FRAME["question"] and q.status == "open" and q.geography == {"iso3": ["KEN"]}
    assert client.post(f"{API}/food-security/KEN/policy-brief", json=FRAME, headers=h["viewer"]).status_code == 403


@pytest.mark.parametrize("change", [{"question": "Too short"}, {"edition": "operational", "why_now": ""}, {"domain": "weather"},
                                    {"purpose": "x" * 301}, {"tiers": {"acute_fi_situation": "optional"}},
                                    {"tiers": {"nutrition_diet_profile": "excluded"}, "waivers": {"nutrition_diet_profile": "no"}}])
def test_incomplete_framing_is_refused(client, db, change):
    h = _users(client)
    r = client.post(f"{API}/food-security/NGA/policy-brief", json=FRAME | change, headers=h["analyst"])
    assert r.status_code == 422, r.text
    with session_scope() as s:
        assert s.scalars(select(DecisionQuestion)).all() == []


def test_waived_evidence_is_left_out_recorded_and_printed(client, db):
    _load()
    h = _users(client)
    b = create(client, h, tiers={"acute_fi_situation": "excluded"}, waivers={"acute_fi_situation": "The decision concerns nutrition only."})
    w = flow(client, h, b["id"])
    row = next(r for r in w["evidence"] if r["product_id"] == "acute_fi_situation")
    assert row["status"] == "excluded" and row["waiver"]["reason"].startswith("The decision") and row["waiver"]["by"]
    assert any(c["id"] == "waivers" and c["status"] == "warn" for c in w["checks"])
    html = client.get(f"{API}/briefs/{b['id']}/export/L2-html", headers=h["analyst"]).text
    assert "Required evidence waived" in html and "nutrition only" in html


def test_human_text_meets_the_same_claim_check_and_recommendations_are_numbered(client, db):
    _load()
    h = _users(client)
    bid = create(client, h)["id"]
    out = judge(client, h, bid, implications="About 5000 people need support.")
    assert not out["claim_check"]["passed"]
    assert not judge(client, h, bid, implications="About 2000 households need support.")["claim_check"]["passed"]
    out = judge(client, h, bid, implications="The 400 people [c1] in Phase 3 or above need support.")
    assert not out["claim_check"]["passed"]
    out = judge(client, h, bid, implications="Support within 3 months, in line with SDG 2, for the 300 people [c1] in Phase 3+.",
                recs=[REC, REC | {"action": "Publish the next analysis within 6-12 months of this one."}])
    assert out["claim_check"]["passed"], out["claim_check"]["problems"]
    assert [r["id"] for r in get(client, h, bid)["recommendations"]] == ["P1", "P2"]
    judge(client, h, bid, recs=[REC | {"evidence": ["c999"]}], expect=422)
    judge(client, h, bid, recs=[REC | {"horizon": "someday"}], expect=422)
    judge(client, h, bid, version=1, expect=409)  # saved from an old page
    judge(client, h, bid, implications="Support is needed.", recs=[REC | {"evidence": []}])
    assert "rec_evidence" in failing(flow(client, h, bid))
    # every remedy the page offers for the framing is accepted
    d = {k: v for k, v in FRAME.items() if k != "domain"} | {"base_version": get(client, h, bid)["version"], "edition": "operational"}
    r = client.put(f"{API}/briefs/{bid}/decision", headers=h["analyst"], json=d)
    assert r.status_code == 200 and r.json()["changed_sections"] == ["decision"]


@pytest.mark.parametrize("text, check, status", [
    ("Famine threatens the north.", "wording_famine", "fail"),
    ("No area is classified in Famine.", "wording_famine", "pass"),
    ("The 300 people [c1] are currently in Phase 3 or above.", "wording_present", "fail"),
    ("Most people, 15.0% [c2] of the population analysed, are in Phase 3 or above.", "wording_most", "fail"),
    ("At most 15.0% [c2] of the population analysed were in Phase 3 or above.", "wording_most", "pass"),
    ("Use the most recent CH projection, for the areas most affected.", "wording_most", "pass"),
    ("The most vulnerable households are most likely to need help.", "wording_most", "pass"),
    ("Most affected households, 15.0% [c2] of the population analysed, need help.", "wording_most", "pass"),
    ("The majority, 15.0% [c2] of the population analysed, need help.", "wording_most", "fail"),
    ("Phase 3 or above holds 15.0% [c2] of the population.", "wording_coverage", "fail"),
    ("Phase 3 or above holds 15.0% [c2] of the population analysed.", "wording_coverage", "pass"),
    ("Hunger rose because of conflict in the north.", "wording_cause", "warn"),
    ("Hunger may rise because of conflict in the north.", "wording_cause", "pass"),
])
def test_wording_rules(client, db, text, check, status):
    _load()
    h = _users(client)
    b = create(client, h)
    judge(client, h, b["id"], implications=text)
    assert {c["id"]: c["status"] for c in flow(client, h, b["id"])["checks"]}[check] == status


def test_projection_must_be_worded_as_one(client, db):
    _load()
    h = _users(client)
    b = create(client, h)
    cid = next(c["id"] for c in b["claims"] if c["refs"][0]["path"] == "outputs.projected.phase3plus")
    n = f"{next(c['value'] for c in b['claims'] if c['id'] == cid):,.0f}"
    judge(client, h, b["id"], implications=f"{n} people [{cid}] are in Phase 3 or above.")
    assert "wording_projection" in failing(flow(client, h, b["id"]))
    judge(client, h, b["id"], implications=f"{n} people [{cid}] were projected to be in Phase 3 or above.")
    assert "wording_projection" not in failing(flow(client, h, b["id"]))


def test_age_matters_only_for_a_decision_now(client, db):
    _load()
    h = _users(client)
    b = create(client, h)
    with session_scope() as s:
        br = s.get(Brief, b["id"])
        v = review.current_version(s, br)
        ids = lambda day, level: {c["id"] for c in brief_checks.age_checks(s, br, v, day) if c["status"] == level}  # noqa: E731
        soon, late = date.today() + timedelta(days=50), date.today() + timedelta(days=80)
        assert not ids(late, "fail")
        v.decision = v.decision | {"edition": "operational"}
        assert "evidence_age" in ids(soon, "warn") and "evidence_age" in ids(late, "fail")
        assert "reference_period" in ids(date.today() + timedelta(days=400), "fail")
        s.rollback()


def test_editions_and_formats_state_the_same_facts(client, db):
    _load()
    h = _users(client)
    b = create(client, h)
    judge(client, h, b["id"])
    get_ = lambda name: client.get(f"{API}/briefs/{b['id']}/export/{name}", headers=h["analyst"])  # noqa: E731
    import io
    from docx import Document
    from html import unescape
    for layer in ("L1-", "L2-", "L4-", ""):
        html = re.sub(r"\s+", " ", unescape(re.sub(r"<style>.*?</style>|<[^>]+>", " ", get_(f"{layer}html").text, flags=re.S)))
        docx = " ".join(p.text for p in Document(io.BytesIO(get_(f"{layer}docx").content)).paragraphs)
        assert get_(f"{layer}pdf").content[:4] == b"%PDF"
        with session_scope() as s:
            br = s.get(Brief, b["id"])
            doc = exports.build_document(s, br, review.current_version(s, br))
        doc = exports.one_page(doc) if layer == "L1-" else exports.edition(doc, layer.strip("-") or "L3")
        for body in (x["body"] for x in doc["sections"]):
            for line in body.splitlines():
                text = re.sub(r"\s?\[c\d+\]", "", line)
                assert text in re.sub(r"\s?\[c\d+\]", "", docx), (layer, text)
                norm = lambda t: re.sub(r"\s+", "", re.sub(r"\[c\d+\]", "", t))  # noqa: E731
                assert norm(line) in norm(html), (layer, line)
        assert "DRAFT" in html
    assert "Ministry of Agriculture and Food Security" not in get_("L4-html").text.split("<main>")[1]
    assert get_("L1-csv").status_code == 404 and get_("L9-pdf").status_code == 404
    with session_scope() as s:
        br = s.get(Brief, b["id"])
        doc = exports.build_document(s, br, review.current_version(s, br))
        assert exports._pdf(exports.one_page(doc)).pages_count == 1
        doc["policy"]["recommendations"] = [doc["policy"]["recommendations"][0] | {"action": "Act. " * 1500}]
        with pytest.raises(exports.DoesNotFit):
            exports.one_page(doc)


def test_checklist_answers_are_explained_and_an_author_cannot_clear(client, db):
    _load()
    h = _users(client)
    b = create(client, h)
    judge(client, h, b["id"])
    sign(client, h, b["id"])
    submit(client, h, b["id"])
    approve_all(client, h, b["id"])
    w = flow(client, h, b["id"])

    def refused(needle, **kw):
        r = clear(client, h, b["id"], **kw)
        assert r.status_code == 409 and needle in r.text, r.text
    ok = full_clearance(w)["answers"]
    refused("which source and when", answers=ok | {"official": {"answer": "acceptable"}})
    refused("changes required", answers=ok | {"gaps": {"answer": "changes_required", "reason": "Name the missing survey"}})
    refused("'not applicable' is not possible", answers=ok | {"question": {"answer": "not_applicable", "reason": "does not matter"}})
    refused("say why it does not apply", answers=ok | {"phases": {"answer": "not_applicable"}})
    refused("not answered", answers={k: v for k, v in ok.items() if k != "neutrality"})
    products = {p: {"verdict": "suitable"} for p in w["judged_products"]}
    refused("judged unsuitable", suitability=products | {"acute_fi_situation": {"verdict": "unsuitable", "reason": "out of date"}})
    refused("evidence not judged", suitability={})
    refused("reload", checklist_fingerprint="x")
    assert clear(client, h, b["id"], who="analyst").status_code == 403
    # an edit during review voids the sign-off and sends the brief back to its author, keeping other approvals
    judge(client, h, b["id"], implications="The 300 people [c1] in Phase 3 or above come first.")
    assert get(client, h, b["id"])["state"] == "draft" and flow(client, h, b["id"])["signoff"] is None
    sign(client, h, b["id"])
    assert submit(client, h, b["id"]).status_code == 200
    items = [i for i in client.get(f"{API}/briefs/{b['id']}/review", headers=h["analyst"]).json()["items"] if i["current"]]
    assert {i["target"] for i in items if i["status"] == "pending"} == {"implications"}


def test_self_clearance_is_printed_in_every_edition(client, db, monkeypatch):
    from app.config import get_settings
    _load()
    h = _users(client)
    h["analyst"] = h["reviewer"]  # one person writes and reviews
    monkeypatch.setattr(get_settings(), "allow_self_review", True)
    b = create(client, h)
    judge(client, h, b["id"])
    sign(client, h, b["id"])
    submit(client, h, b["id"])
    approve_all(client, h, b["id"])
    assert clear(client, h, b["id"]).status_code == 200
    import io
    from docx import Document
    for layer in ("L1-", "L2-", "L4-", ""):
        assert "not independently reviewed" in client.get(f"{API}/briefs/{b['id']}/export/{layer}html", headers=h["analyst"]).text
        d = client.get(f"{API}/briefs/{b['id']}/export/{layer}docx", headers=h["analyst"]).content
        assert "not independently reviewed" in " ".join(p.text for p in Document(io.BytesIO(d)).paragraphs)


def test_a_cleared_brief_says_which_newer_checks_it_fails(client, db, monkeypatch):
    _load()
    h = _users(client)
    bid, _ = publish(client, h)
    monkeypatch.setattr(brief_checks, "SUMMARY_WORDS", 3)  # a check tightened after the clearance
    b = client.get(f"{API}/briefs/{bid}").json()
    assert [c["id"] for c in b["checks_since_clearance"]] == ["summary_length"] and b["state"] == "published"
    calls = []
    real = brief_checks.content_checks
    monkeypatch.setattr(brief_checks, "content_checks", lambda *a: calls.append(1) or real(*a))
    html = client.get(f"{API}/briefs/{bid}/export/L2-html", headers=h["analyst"]).text
    assert "fails 1 added or tightened since: The summary is short" in html and len(calls) == 1


def test_rebuild_keeps_judgment_and_moves_citations(client, db):
    _load()
    h = _users(client)
    b = create(client, h)
    stunt = next(c for c in b["claims"] if (c["label"] or "") and c["refs"][0]["path"].endswith("latest.value"))
    text = f"The 300 people [c1] in Phase 3 or above come first; {stunt['label']} is {stunt['value']}{stunt['unit'] if stunt['unit'] == '%' else ' ' + stunt['unit']} [{stunt['id']}]."
    judge(client, h, b["id"], implications=text)
    base = get(client, h, b["id"])["version"]
    r = client.post(f"{API}/briefs/{b['id']}/evidence", headers=h["analyst"], json={
        "base_version": base, "tiers": {"acute_fi_situation": "excluded"}, "waivers": {"acute_fi_situation": "Nutrition decision only."}})
    assert r.status_code == 200, r.text
    after = get(client, h, b["id"])
    moved = sec(after, "implications")
    assert "[c1: no longer in the evidence]" in moved and not after["claim_check"]["passed"]
    new = re.search(r"\[(c\d+)\]\.", moved)[1]
    same = next(c for c in after["claims"] if c["id"] == new)
    assert (same["label"], same["value"]) == (stunt["label"], stunt["value"])
    assert after["recommendations"][0]["evidence"] == [] and "c1" in r.json()["note"]


def test_second_brief_compares_with_the_published_one(client, db):
    _load()
    h = _users(client)
    bid, _ = publish(client, h)
    with session_scope() as s:  # it was published on earlier evidence
        br = s.get(Brief, bid)
        br.period = {"as_of": (date.today() - timedelta(days=100)).isoformat()}
    b = create(client, h)
    text = sec(b, "changes")
    assert "both briefs use the same analysis" in text and "no newer figure" in text
    assert b["claim_check"]["passed"], b["claim_check"]["problems"]
    w = flow(client, h, b["id"])
    assert w["previous"]["brief_id"] == bid and w["previous"]["actions"][0]["id"] == "P1"
    r = client.put(f"{API}/briefs/{b['id']}/sections", headers=h["analyst"], json={"sections": {"changes": "Better."}})
    assert r.status_code == 422
    assert "changes" not in [x["key"] for x in create(client, h, domain="nutrition")["sections"]]  # another question


def _packs(client, h):
    b = create(client, h)
    with session_scope() as s:
        return b, copy.deepcopy(s.get(EvidencePack, b["evidence_pack_id"]).snapshot)


def test_change_rows_add_up_and_only_like_is_compared(client, db):
    _load()
    h = _users(client)
    b, new = _packs(client, h)
    old = copy.deepcopy(new)
    rows = next(r for r in old["runs"] if r["product_id"] == "nutrition_diet_profile")["outputs"]["rows"]
    newer = next(r for r in new["runs"] if r["product_id"] == "nutrition_diet_profile")["outputs"]["rows"]
    for x, y in zip(rows, newer):
        if y.get("latest"):
            kind = "survey_estimate" if y["indicator"] == "stunting_prevalence" else "modelled_estimate"
            x["latest"] |= {"period": "2010", "value": 6.55, "evidence_type": kind, "unit": "%", "flags": []}
            y["latest"] |= {"value": 10.04, "evidence_type": kind, "unit": "%", "flags": []}
    got, skipped = P.compare(old, new)
    assert [r["key"] for r in got] == ["stunting_prevalence"]
    for r in got:
        assert r["change"] == round(round(r["now"], r["decimals"]) - round(r["then"], r["decimals"]), r["decimals"])
    assert any("whole series again" in x["why"] for x in skipped)
    old2 = copy.deepcopy(new)
    cur = next(r for r in old2["runs"] if r["product_id"] == "acute_fi_situation")["outputs"]["current"]
    cur["phase3plus"] += 5
    assert any("revised by its source" in x["why"] for x in P.compare(old2, new)[1])
    cur["period_start"] = "2001-01-01"
    assert any("timeline" in x["why"] or "not comparable" in x["why"] for x in P.compare(old2, new)[1])


def test_ai_suggestions_are_checked_dropped_with_a_reason_and_never_stored(client, enabled):  # noqa: F811
    _load()
    h = _users(client)
    b = create(client, h)
    ask = lambda task: client.post(f"{API}/briefs/{b['id']}/ai", json={"task": task}, headers=h["analyst"]).json()  # noqa: E731
    good = {k: REC[k] for k in ("actor", "action", "horizon", "expected_effect", "evidence")}
    _use(FakeClient(lambda kw: {"implications": "The 300 people [c1] in Phase 3 or above come first."}))
    assert ask("implications")["proposal"] == {"implications": "The 300 people [c1] in Phase 3 or above come first.", "dropped": []}
    _use(FakeClient(lambda kw: {"recommendations": [
        good, good | {"action": "Feed 9000 people in the north now."}, good | {"action": "Act. " * 200}, good | {"evidence": ["c999"]}]}))
    r = ask("recommendations")
    assert r["status"] == "succeeded", r
    assert len(r["proposal"]["recommendations"]) == 1 and r["proposal"]["recommendations"][0]["ai_assisted"]
    assert len(r["proposal"]["dropped"]) == 3 and all(x["reasons"] for x in r["proposal"]["dropped"])
    _use(FakeClient(lambda kw: {"owner": "Ministry of Agriculture", "purpose": "Agree on the response", "why_now": "Some 9000 people need help."}))
    r = ask("framing")
    assert set(r["proposal"]) == {"owner", "purpose", "dropped"} and r["proposal"]["dropped"][0]["item"] == "why_now"
    after = get(client, h, b["id"])
    assert after["version"] == b["version"] and sec(after, "implications") == ""
    assert client.post(f"{API}/ai-requests/{r['id']}/apply", json={}, headers=h["analyst"]).status_code == 422
    with session_scope() as s:
        assert {x.task for x in s.scalars(select(AIRequest))} == {"framing", "implications", "recommendations"}  # logged all the same
    plain = client.post(f"{API}/food-security/NGA/brief", headers=h["analyst"]).json()
    assert client.post(f"{API}/briefs/{plain['id']}/ai", json={"task": "framing"}, headers=h["analyst"]).status_code == 422


def test_an_ended_analysis_may_be_used_when_the_text_says_so(client, db):
    from app.services.brief_checks import reference_check
    _load()
    h = _users(client)
    b = create(client, h, edition="operational")
    with session_scope() as s:
        v = s.scalar(select(BriefVersion).where(BriefVersion.brief_id == b["id"]))
        snap = s.get(EvidencePack, v.evidence_pack_id).snapshot
        out = next(r for r in snap["runs"] if r["product_id"] == "acute_fi_situation")["outputs"]
        last = max(date.fromisoformat(x["period_end"]) for x in (out["current"], out.get("projected")) if x)
        say = lambda text: P.as_version(v, s.get(EvidencePack, v.evidence_pack_id), [  # noqa: E731
            dict(x, body=text) if x["key"] == "implications" else x for x in v.sections], v.decision, [])
        soon, late = last + timedelta(days=60), last + timedelta(days=300)
        assert reference_check(snap, say("Support is needed."), last)["status"] == "pass"
        open_ = reference_check(snap, say("Support is needed."), soon)
        assert (open_["status"], open_["fix"], open_["section"]) == ("warn", "ai", "implications")
        for text in ("The period of the analysis has ended.", "No analysis covers today.", "La période de l'analyse est terminée."):
            assert reference_check(snap, say(text), soon)["status"] == "pass", text
        old = reference_check(snap, say("The period has ended."), late)  # too old: words do not help
        assert (old["status"], old["fix"], old["section"]) == ("fail", "rebuild", "decision")


def _fix(client, h, bid, checks, changes):
    _use(FakeClient(lambda kw: {"changes": [{"target": k, "text": x} for k, x in changes.items()], "explanation": "Corrected."}))
    r = client.post(f"{API}/briefs/{bid}/ai", json={"task": "fix", "checks": checks}, headers=h["analyst"])
    return r.json() if r.status_code == 200 else r


def test_implications_and_recommendations_are_saved_apart(client, db):
    _load()
    h = _users(client)
    b = create(client, h)
    put = lambda **k: client.put(f"{API}/briefs/{b['id']}/judgment", headers=h["analyst"], json=k)  # noqa: E731
    w = flow(client, h, b["id"])
    assert [s["key"] for s in w["steps"]] == ["decision", "plan", "evidence", "draft", "implications", "recommendations", "signoff", "review", "publish"]
    assert w["steps"][4]["blockers"] and w["steps"][5]["blockers"]
    r = put(base_version=b["version"], implications="Support is needed first in the north.")
    assert r.status_code == 200, r.text
    w = flow(client, h, b["id"])
    assert w["steps"][4]["done"] and not w["steps"][5]["done"]
    r = put(base_version=r.json()["version"], recommendations=[REC])
    assert r.status_code == 200, r.text
    w = flow(client, h, b["id"])
    assert w["implications"] == "Support is needed first in the north." and len(w["recommendations"]) == 1


def test_ai_corrects_a_failed_check_and_a_person_accepts_it(client, enabled):  # noqa: F811
    _load()
    h = _users(client)
    b = create(client, h)
    bid = b["id"]
    bad = "The 300 people [c1] are currently in Phase 3 or above.\nMost people, 15.0% [c2] of the population analysed, are in Phase 3 or above."
    good = "The 300 people [c1] were in Phase 3 or above.\nSome 15.0% [c2] of the population analysed were in Phase 3 or above."
    judge(client, h, bid, implications=bad, recs=[REC])
    checks = {c["id"]: c for c in flow(client, h, bid)["checks"]}
    assert checks["wording_most"]["fix"] == checks["wording_present"]["fix"] == "ai" and checks["claims"]["fix"] is None
    ids = ["wording_present", "wording_most"]  # in the order of the checks
    # one that settles both checks; one naming a part that does not exist
    r = _fix(client, h, bid, ids, {"implications": good, "P9.action": "x"})
    p = r["proposal"]
    assert r["status"] == "succeeded" and p["fixed"] == ids and p["open"] == [] and r["claim_check"]["passed"], r
    assert p["changes"] == [{"target": "implications", "text": good, "before": bad}] and p["dropped"][0]["item"] == "P9.action"
    assert flow(client, h, bid)["implications"] == bad  # nothing is saved before a person accepts
    # a correction that breaks a figure is left out, and the check is reported as still open
    worse = _fix(client, h, bid, ["wording_most"], {"implications": "All 999,999 people [c1] need help."})["proposal"]
    assert worse["changes"] == [] and worse["open"] == ["wording_most"] and "Every figure" in worse["dropped"][0]["reasons"][0]
    # only open checks that a text can settle are accepted
    assert _fix(client, h, bid, ["claims", "evidence_age"], {}).status_code == 422
    version = get(client, h, bid)["version"]
    body = {"base_version": version, "request_id": r["id"], "changes": [{"target": "implications", "text": good + "\nThe north comes first."},
                                                                       {"target": "P1.action", "text": "Extend food assistance in the north before June."}]}
    assert client.put(f"{API}/briefs/{bid}/fix", headers=h["analyst"], json=body | {"base_version": version - 1}).status_code == 409
    assert client.put(f"{API}/briefs/{bid}/fix", headers=h["analyst"], json=body | {"request_id": "nope"}).status_code == 404
    assert client.put(f"{API}/briefs/{bid}/fix", headers=h["analyst"], json=body | {"changes": [{"target": "changes", "text": "x"}]}).status_code == 422
    assert client.put(f"{API}/briefs/{bid}/fix", headers=h["analyst"], json=body | {"changes": [{"target": "summary", "text": " "}]}).status_code == 422
    s1 = client.put(f"{API}/briefs/{bid}/fix", headers=h["analyst"], json=body)
    assert s1.status_code == 200, s1.text
    w = flow(client, h, bid)
    assert not {"wording_most", "wording_present"} & failing(w) and w["implications"].endswith("The north comes first.")
    assert w["recommendations"][0]["ai_assisted"] and w["recommendations"][0]["action"].startswith("Extend food assistance")
    with session_scope() as s:
        v = s.scalar(select(BriefVersion).where(BriefVersion.brief_id == bid, BriefVersion.version == s1.json()["version"]))
        assert v.edit_kind == "ai_fix" and v.generation["ai_fixes"][0]["checks"] == ids
        assert s.get(AIRequest, r["id"]).applied_version == v.version


def test_unframed_briefs_keep_their_rules_and_hash(client, db):
    from app.services.briefs import _hash, content_hash
    assert content_hash([1], [2], [3], "p") == _hash({"sections": [1], "claims": [2], "assumptions": [3], "pack": "p"})
    _load()
    h = _users(client)
    b = client.post(f"{API}/food-security/NGA/brief", headers=h["analyst"]).json()
    assert "decision" not in b and client.get(f"{API}/briefs/{b['id']}/workflow", headers=h["analyst"]).status_code == 404
    assert client.get(f"{API}/briefs/{b['id']}/export/L1-pdf", headers=h["analyst"]).status_code == 404
    with session_scope() as s:
        assert s.scalars(select(BriefVersion)).one().decision is None


def test_contract_is_complete():
    keys = set(review.POLICY_KEYS)
    for i in R.CHECKLIST:
        assert i["label"]["en"] and i["label"]["fr"] and set(i["sections"]) <= keys
    for d in R.DOMAINS.values():
        assert set(d["plan"]) == set(R.PRODUCTS) and R.REQUIRED in d["plan"].values()
    assert ai.POLICY_TASKS == ("framing", "implications", "recommendations", "fix")


def test_every_listed_answer_can_be_used_as_it_is():
    used = {n for q in O.QUESTIONS for n in q["needs"]}
    assert used == set(O.EVIDENCE)
    for field, rows in O.OPTIONS.items():
        assert len({r["id"] for r in rows}) == len(rows), field
        lo, hi = {"title": (1, 200), "waiver": (P.REASON_MIN, 500)}.get(field) or P.LIMITS[field]
        for r in rows:
            for text in r["label"].values():
                assert max(lo, 1) <= len(text) <= hi, (field, r["id"])
                assert not re.search(r"\d", P.NAMING.sub("", text)), (field, r["id"])  # no option states a figure
                assert not brief_checks.CAUSE.search(text) or brief_checks.HEDGE.search(text)
            assert set(r["domains"] or ()) <= set(R.DOMAINS)
            assert set(r.get("editions", ())) <= set(R.EDITIONS)
        for d in R.DOMAINS:
            mine = [r for r in rows if r["domains"] is None or d in r["domains"]]
            assert len(mine) >= 3, (field, d)
            if field == "question":
                assert all(any(e in r["editions"] for r in mine) for e in R.EDITIONS), d


def test_evidence_held_tells_which_questions_can_be_answered(client, db):
    _load()
    h = _users(client)
    url = f"{API}/food-security/{{}}/policy-evidence"
    r = client.get(url.format("NGA"), headers=h["analyst"]).json()
    held = {x["id"]: x["period"] for x in r["held"]}
    assert {"acute", "stunting", "undernourishment"} <= set(held) <= set(O.EVIDENCE) and "acute_missing" not in held
    assert held["child_survey"] == "2023" and all(set(x) == {"id", "period"} for x in r["held"])  # never a figure
    assert [x["id"] for x in client.get(url.format("KEN"), headers=h["analyst"]).json()["held"]] == ["acute_missing"]
    assert client.get(url.format("NGA"), headers=h["viewer"]).status_code == 403
    with session_scope() as s:
        end = date.fromisoformat(fs.compute(s, "acute_fi_situation", "NGA")[1]["outputs"]["current"]["period_end"])
        late = {x["id"] for x in P.evidence_held(s, "NGA", end + timedelta(days=600))}
        soon = {x["id"] for x in P.evidence_held(s, "NGA", end)}
    assert "acute_recent" in soon and "acute" in late and not {"acute_recent", "projection"} & late


@pytest.mark.parametrize("edition", ["preparedness", "planning"])
def test_new_purposes_keep_the_strict_rules(client, db, edition):
    _load()
    h = _users(client)
    r = client.post(f"{API}/food-security/NGA/policy-brief", json=FRAME | {"edition": edition, "owner": ""}, headers=h["analyst"])
    assert r.status_code == 422
    b = create(client, h, edition=edition)
    with session_scope() as s:
        brief = s.get(Brief, b["id"])
        rows = brief_checks.age_checks(s, brief, review.current_version(s, brief), date.today() + timedelta(days=80))
    assert next(c for c in rows if c["id"] == "evidence_age")["status"] == "fail"
