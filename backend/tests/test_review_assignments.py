"""Review assignments: who may assign whom, the "assigned to me" queue, and that assignment stays advisory."""
from sqlalchemy import select

from app.db import session_scope
from app.models import AuditEvent, User
from app.security import hash_password
from tests.test_m5_review_publication import API, approve_all, setup


def _uid(email):
    with session_scope() as s:
        return s.scalar(select(User.id).where(User.email == email))


def _second_reviewer(client):
    with session_scope() as s:
        s.add(User(email="reviewer2@test.local", name="Second Reviewer", role="reviewer",
                   password_hash=hash_password("pw-reviewer2")))
    r = client.post(f"{API}/auth/login", json={"email": "reviewer2@test.local", "password": "pw-reviewer2"})
    return {"Authorization": f"Bearer {r.json()['token']}"}, _uid("reviewer2@test.local")


def test_assign_at_submit_routes_brief_to_assigned_queue(client):
    h, bid = setup(client, stages=["technical", "statistical"])
    h2, r2 = _second_reviewer(client)
    r1 = _uid("reviewer@test.local")
    names = {x["name"] for x in client.get(f"{API}/reviewers", headers=h["analyst"]).json()}
    assert {"reviewer", "Second Reviewer", "publisher"} <= names and "analyst" not in names
    assert client.get(f"{API}/reviewers", headers=h["viewer"]).status_code == 403

    r = client.post(f"{API}/briefs/{bid}/submit", json={"assignees": {"technical": r1}}, headers=h["analyst"])
    assert r.status_code == 200, r.text
    assert r.json()["assignments"] == [{"stage": "technical", "reviewer_id": r1, "reviewer_name": "reviewer"}]

    mine = client.get(f"{API}/review/queue?assigned=me", headers=h["reviewer"]).json()
    assert [q["brief_id"] for q in mine] == [bid]
    assert mine[0]["assigned_to_me"] == ["technical"] and mine[0]["my_pending"] == 5
    assert client.get(f"{API}/review/queue?assigned=me", headers=h2).json() == []
    # statistical still has nobody
    assert [q["brief_id"] for q in client.get(f"{API}/review/queue?assigned=unassigned", headers=h2).json()] == [bid]
    assert client.get(f"{API}/review/queue?assigned=unassigned&stage=technical", headers=h2).json() == []

    # any reviewer (not only the author) can take the open stage
    r = client.put(f"{API}/briefs/{bid}/assignments/statistical", json={"reviewer_id": r2}, headers=h2)
    assert r.status_code == 200 and {a["stage"] for a in r.json()["assignments"]} == {"technical", "statistical"}
    assert client.get(f"{API}/review/queue?assigned=unassigned", headers=h2).json() == []
    assert client.get(f"{API}/review/queue?assigned=me&stage=statistical", headers=h2).json()[0]["brief_id"] == bid
    review = client.get(f"{API}/briefs/{bid}/review", headers=h["analyst"]).json()
    assert review["can_assign"] and {a["reviewer_name"] for a in review["assignments"]} == {"reviewer", "Second Reviewer"}

    # unassign, and the change is audited
    r = client.put(f"{API}/briefs/{bid}/assignments/statistical", json={"reviewer_id": None}, headers=h["reviewer"])
    assert [a["stage"] for a in r.json()["assignments"]] == ["technical"]
    with session_scope() as s:
        acts = [(e.detail["stage"], e.detail["to"]) for e in s.scalars(
            select(AuditEvent).where(AuditEvent.action == "brief.assignment").order_by(AuditEvent.at))]
    assert acts == [("technical", r1), ("statistical", r2), ("statistical", None)]


def test_assignment_is_advisory_and_validated(client):
    h, bid = setup(client)
    h2, r2 = _second_reviewer(client)
    analyst = _uid("analyst@test.local")
    viewer = _uid("viewer@test.local")
    put = lambda stage, rid, who: client.put(f"{API}/briefs/{bid}/assignments/{stage}", json={"reviewer_id": rid}, headers=who)
    assert put("technical", analyst, h["analyst"]).status_code == 422  # authors and analysts cannot be assignees
    assert put("technical", viewer, h["analyst"]).status_code == 422
    assert put("policy", r2, h["analyst"]).status_code == 422  # not one of this brief's stages
    assert put("bogus", r2, h["analyst"]).status_code == 422
    assert put("technical", r2, h["viewer"]).status_code == 403
    assert put("technical", r2, h["analyst"]).status_code == 200  # the author assigns while still a draft

    # a failing assignment rolls back the whole submission
    r = client.post(f"{API}/briefs/{bid}/submit", json={"assignees": {"technical": viewer}}, headers=h["analyst"])
    assert r.status_code == 422
    assert client.get(f"{API}/briefs/{bid}", headers=h["analyst"]).json()["state"] == "draft"

    assert client.post(f"{API}/briefs/{bid}/submit", json={}, headers=h["analyst"]).status_code == 200
    # someone other than the assignee may still clear the items
    approve_all(client, h, bid, who="reviewer")
    assert client.get(f"{API}/briefs/{bid}", headers=h["analyst"]).json()["state"] == "approved"
    assert put("technical", None, h["reviewer"]).status_code == 409  # no reassignment once approved
    assert client.get(f"{API}/review/queue?assigned=me", headers=h2).json() == []  # approved briefs leave the queue


def test_dropping_a_stage_on_resubmit_drops_its_assignment(client):
    h, bid = setup(client, stages=["technical", "statistical"])
    h2, r2 = _second_reviewer(client)
    assert client.put(f"{API}/briefs/{bid}/assignments/statistical", json={"reviewer_id": r2}, headers=h["analyst"]).status_code == 200
    r = client.post(f"{API}/briefs/{bid}/submit", json={"stages": ["technical"]}, headers=h["analyst"])
    assert r.status_code == 200 and r.json()["assignments"] == []
