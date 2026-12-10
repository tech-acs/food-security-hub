"""AI assistance: optional, evidence-bound, validated, logged and budgeted. Uses a fake client (no network)."""
import re
from types import SimpleNamespace

import pytest
from sqlalchemy import select, update

from app.config import get_settings
from app.db import session_scope
from app.models import AIRequest, Brief, BriefVersion, EvidencePack
from app.services import ai
from app.models import User
from tests.test_api import token
from tests.test_m5_review_publication import setup

API = "/api/v1"


class FakeClient:
    """Mimics `client.beta.messages.parse`: returns `make(kwargs)` as the parsed output."""

    def __init__(self, make, stop_reason="end_turn"):
        self.make, self.stop_reason, self.calls = make, stop_reason, []
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self._parse))

    def _parse(self, **kwargs):
        self.calls.append(kwargs)
        parsed = None if self.stop_reason == "refusal" else kwargs["output_format"](**self.make(kwargs))
        return SimpleNamespace(parsed_output=parsed, stop_reason=self.stop_reason, model=kwargs["model"],
                               _request_id="req_test",
                               usage=SimpleNamespace(input_tokens=1200, output_tokens=300, iterations=None,
                                                     cache_read_input_tokens=0, cache_creation_input_tokens=0))


@pytest.fixture()
def enabled(monkeypatch):
    cfg = get_settings()
    monkeypatch.setattr(cfg, "ai_provider", "anthropic")
    monkeypatch.setattr(cfg, "ai_api_key", "test-key")
    yield cfg
    ai.client_factory = None


def _use(fake):
    ai.client_factory = lambda: fake
    return fake


def _findings(bid):
    with session_scope() as s:
        b = s.get(Brief, bid)
        v = s.scalars(select(BriefVersion).where(BriefVersion.brief_id == bid,
                                                 BriefVersion.version == b.current_version)).one()
        return next(sec["body"] for sec in v.sections if sec["key"] == "findings"), v.sections


def _good_draft(bid):
    text, _ = _findings(bid)
    lines = text.splitlines()
    return {"findings": "Import exposure is the main point for the Ministry.\n" + "\n".join(reversed(lines)),
            "missing_evidence": ["No current stock data."], "conflicts": [], "reviewer_notes": ["Check order."]}


def test_disabled_by_default_and_workflow_still_manual(client):
    h, bid = setup(client)
    st = client.get(f"{API}/ai/status", headers=h["analyst"]).json()
    assert st["enabled"] is False and "FSH_AI_PROVIDER" in st["reason"]
    r = client.post(f"{API}/briefs/{bid}/ai", json={"task": "draft"}, headers=h["analyst"])
    assert r.status_code == 409
    # the manual path still works without AI
    e = client.put(f"{API}/briefs/{bid}/sections", json={"sections": {"gaps": "Manual edit."}}, headers=h["analyst"])
    assert e.status_code == 200, e.text
    assert client.get(f"{API}/ai/status", headers=h["viewer"]).status_code == 403


def test_draft_is_validated_logged_and_applied_by_a_person(client, enabled):
    h, bid = setup(client)
    fake = _use(FakeClient(lambda kw: _good_draft(bid)))
    r = client.post(f"{API}/briefs/{bid}/ai", json={"task": "draft"}, headers=h["analyst"])
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["status"] == "succeeded" and out["claim_check"]["passed"], out["claim_check"]
    assert out["model"] == enabled.ai_model and out["prompt_version"] == ai.PROMPT_VERSION
    assert out["usage"]["input_tokens"] == 1200 and out["usage"]["cost_usd"] > 0
    assert out["evidence_pack_hash"] and out["provider_request_id"] == "req_test"
    # the pack is data in the user turn, separate from the fixed system instructions
    call = fake.calls[0]
    assert call["system"] == ai.SYSTEM_PROMPT and "<evidence_pack>" in call["messages"][0]["content"]
    assert call["fallbacks"] == "default" and call["output_config"] == {"effort": enabled.ai_effort}
    assert out["evidence_pack_hash"] not in call["system"] and out["evidence_pack_hash"] in call["messages"][0]["content"]

    a = client.post(f"{API}/ai-requests/{out['id']}/apply", json={}, headers=h["analyst"])
    assert a.status_code == 200, a.text
    assert a.json()["version"] == 2 and a.json()["changed_sections"] == ["findings"]
    with session_scope() as s:
        v = s.scalars(select(BriefVersion).where(BriefVersion.brief_id == bid, BriefVersion.version == 2)).one()
        assert v.edit_kind == "ai_draft" and v.generation["ai"]["request_id"] == out["id"]
        assert v.generation["ai"]["model"] == enabled.ai_model and v.claim_check["passed"]
    assert client.post(f"{API}/ai-requests/{out['id']}/apply", json={}, headers=h["analyst"]).status_code == 409
    # the applied draft goes through normal human review
    assert client.post(f"{API}/briefs/{bid}/submit", json={}, headers=h["analyst"]).json()["state"] == "in_review"
    hist = client.get(f"{API}/briefs/{bid}/ai", headers=h["analyst"]).json()
    assert hist[0]["applied_version"] == 2


def test_changed_or_uncited_numbers_are_exposed_and_cannot_be_applied(client, enabled):
    h, bid = setup(client)
    text, _ = _findings(bid)
    cited = re.search(r"(\d[\d,]*(?:\.\d+)?)(%?) \[(c\d+)\]", text)
    wrong = text.replace(cited.group(0), f"999{cited.group(2)} [{cited.group(3)}]", 1)
    _use(FakeClient(lambda kw: {"findings": wrong + "\nPrices rose 40% last year.", "missing_evidence": [],
                                "conflicts": [], "reviewer_notes": []}))
    out = client.post(f"{API}/briefs/{bid}/ai", json={"task": "draft"}, headers=h["analyst"]).json()
    assert out["status"] == "succeeded" and not out["claim_check"]["passed"]
    problems = " | ".join(p["problem"] for p in out["claim_check"]["problems"])
    assert "but the pack value is" in problems and "uncited number" in problems
    r = client.post(f"{API}/ai-requests/{out['id']}/apply", json={}, headers=h["analyst"])
    assert r.status_code == 409 and "claim check" in r.json()["detail"]


def test_translation_keeps_citations_and_questions_use_known_claims(client, enabled):
    h, bid = setup(client)
    _, sections = _findings(bid)
    src = {s["key"]: s["body"] for s in sections}
    _use(FakeClient(lambda kw: {k: f"[FR] {src[k]}" for k in ("findings", "gaps", "assumptions", "methods")}))
    out = client.post(f"{API}/briefs/{bid}/ai", json={"task": "translate", "locale": "fr"}, headers=h["analyst"]).json()
    assert out["claim_check"]["passed"], out["claim_check"]
    assert out["proposal"]["sections"][0]["heading"] == "Constats"
    assert client.post(f"{API}/ai-requests/{out['id']}/apply", json={}, headers=h["analyst"]).status_code == 422

    _use(FakeClient(lambda kw: {"questions": [{"question": "Is the 2023 trade year representative?",
                                               "claim_ids": ["c1", "c99"], "why": "Annual flows vary."}],
                                "missing_evidence": []}))
    out = client.post(f"{API}/briefs/{bid}/ai", json={"task": "questions"}, headers=h["analyst"]).json()
    assert [p["claim"] for p in out["claim_check"]["problems"]] == ["c99"]


def test_restricted_packs_budget_and_refusals(client, enabled, monkeypatch):
    h, bid = setup(client)
    fake = _use(FakeClient(lambda kw: _good_draft(bid)))
    with session_scope() as s:
        pack_id = s.scalars(select(BriefVersion.evidence_pack_id).where(BriefVersion.brief_id == bid)).first()
        s.execute(update(EvidencePack).where(EvidencePack.id == pack_id).values(restricted=True))
    # analysts without restricted access cannot even see the brief; with access, the external call is blocked
    r = client.post(f"{API}/briefs/{bid}/ai", json={"task": "draft"}, headers=h["analyst"])
    assert r.status_code == 404
    with session_scope() as s:
        s.execute(update(User).values(can_access_restricted=True))
    r = client.post(f"{API}/briefs/{bid}/ai", json={"task": "draft"}, headers=token(client, "analyst"))
    assert r.status_code == 403 and "restricted" in r.json()["detail"] and not fake.calls
    with session_scope() as s:
        assert s.scalars(select(AIRequest.status)).all() == ["blocked"]
        s.execute(update(EvidencePack).where(EvidencePack.id == pack_id).values(restricted=False))

    assert client.post(f"{API}/briefs/{bid}/ai", json={"task": "draft"}, headers=h["analyst"]).status_code == 200
    monkeypatch.setattr(enabled, "ai_monthly_token_limit", 1000)
    r = client.post(f"{API}/briefs/{bid}/ai", json={"task": "draft"}, headers=h["analyst"])
    assert r.status_code == 429 and "budget" in r.json()["detail"] and len(fake.calls) == 1
    monkeypatch.setattr(enabled, "ai_monthly_token_limit", 10_000_000)

    _use(FakeClient(lambda kw: {}, stop_reason="refusal"))
    out = client.post(f"{API}/briefs/{bid}/ai", json={"task": "explain"}, headers=h["analyst"]).json()
    assert out["status"] == "refused" and out["proposal"] is None
    assert client.get(f"{API}/ai/status", headers=h["analyst"]).json()["usage"]["requests"] == 2
