"""Overview: insight cards from published briefs (public) and escalated alerts, review backlog and deadlines
(analysts only)."""
from datetime import UTC, date, datetime, timedelta

from app.db import session_scope
from app.models import WatchAlert
from tests.test_m5_review_publication import API, approve_all, setup


def test_overview_cards_and_deadlines_respect_roles(client):
    h, bid = setup(client)
    public = client.get(f"{API}/overview").json()
    assert public == {"insights": [], "alerts": None, "deadlines": None}  # nothing published yet
    client.post(f"{API}/briefs/{bid}/submit", json={}, headers=h["analyst"])
    approve_all(client, h, bid)
    pub = client.post(f"{API}/briefs/{bid}/publish", json={}, headers=h["publisher"]).json()
    d = client.post(f"{API}/decisions", json={"publication_id": pub["id"], "decided_by_institution": "Ministry of Trade",
                                              "decision_date": "2026-12-01", "summary": "Diversify wheat origins."},
                    headers=h["analyst"]).json()
    client.post(f"{API}/decisions/{d['id']}/actions", json={
        "description": "Open tender to two additional origins", "responsible_institution": "Grain board",
        "deadline": str(date.today() - timedelta(days=2))}, headers=h["analyst"])
    with session_scope() as s:
        s.add(WatchAlert(alert_key="k1", rule_id="W-PRICE-01", rule_version="1.1.0", rule_status="experimental",
                         module_id="M3", iso3="ETH", geography_label="Arba Minch", status="escalated",
                         trigger_mode="analyst_review", automated_trigger_allowed=False, severity="warning",
                         summary="Maize price 36% above the seasonal mean", values={}, evidence={"observation_ids": ["a", "b"]},
                         history=[], first_seen_at=datetime.now(UTC), period_start=date(2026, 9, 1),
                         period_end=date(2026, 9, 30)))
        s.add(WatchAlert(alert_key="k2", rule_id="W-PRICE-01", rule_version="1.1.0", rule_status="experimental",
                         module_id="M3", iso3="KEN", status="open", trigger_mode="analyst_review",
                         automated_trigger_allowed=False, severity="watch", summary="x", values={}, evidence={},
                         history=[], first_seen_at=datetime.now(UTC), period_start=date(2026, 9, 1),
                         period_end=date(2026, 9, 30)))

    public = client.get(f"{API}/overview").json()
    assert [c["kind"] for c in public["insights"]] == ["publication"]
    card = public["insights"][0]
    assert card["where"] == "Ethiopia" and card["review_status"] == "approved" and card["publication_status"] == "current"
    assert card["what_changed"] and "[c" not in card["what_changed"]  # claim markers stripped
    assert card["evidence"]["href"] == f"/briefs/{bid}" and card["evidence"]["claims"] > 0
    assert public["alerts"] is None and public["deadlines"] is None  # internal detail hidden from the public
    assert client.get(f"{API}/overview", headers=h["viewer"]).json()["deadlines"] is None

    fr = client.get(f"{API}/overview?locale=fr").json()
    assert fr["insights"][0]["where"] == "Éthiopie"

    inner = client.get(f"{API}/overview", headers=h["analyst"]).json()
    kinds = [c["kind"] for c in inner["insights"]]
    assert kinds == ["publication", "alert"]
    alert = inner["insights"][1]
    assert alert["publication_status"] == "not_published" and "Experimental" in alert["limitations"]
    assert alert["where"] == "Arba Minch (Ethiopia)" and alert["evidence"]["observations"] == 2
    assert inner["alerts"]["open"] == 1 and inner["alerts"]["escalated"] == 1
    dl = inner["deadlines"]
    assert dl[0]["kind"] == "action_deadline" and dl[0]["overdue"] is True and dl[0]["owner"] == "Grain board"
