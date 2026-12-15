"""Administration console: account lifecycle without enumeration, revocable sessions, last-admin rule,
invitations, API keys, public data requests with two-step fulfilment, and the System Monitor."""
import re
import time

from sqlalchemy import select

from app.db import session_scope
from app.models import (
    ApiKey, AuditEvent, DataRequest, DataRequestEvent, Dataset, FulfilRun, PasswordResetToken, SystemEvent,
    SystemIssue, User, UserInvitation, UserReport,
)
from tests.test_api import make_user, token

API = "/api/v1"
PW = "a-long-password-1"


def _link(msg, path: str) -> str:
    body = msg.get_body(("plain",)).get_content()
    m = re.search(rf"{re.escape(path)}\?token=([A-Za-z0-9_\-]+)", body)
    assert m, body
    return m.group(1)


def _register(client, email="new.person@test.local", **kw):
    return client.post(f"{API}/auth/register", json={"email": email, "name": "New Person", "password": PW,
                                                      "organization": "Ministry of Agriculture", **kw})


def _bearer(t: str) -> dict:
    return {"Authorization": f"Bearer {t}"}


def _login(client, email, pw):
    return client.post(f"{API}/auth/login", json={"email": email, "password": pw})


# ---------------------------------------------------------------- accounts
def test_registration_confirmation_and_approval(client, outbox):
    make_user("admin")
    r = _register(client)
    assert r.status_code == 202
    accepted = r.json()
    with session_scope() as s:
        u = s.scalar(select(User).where(User.email == "new.person@test.local"))
        assert u.status == "pending" and u.email_verified_at is None and u.role == "viewer"
        uid = u.id
    assert [m["To"] for m in outbox] == ["new.person@test.local"]
    raw = _link(outbox[0], "/verify-email")

    # pending and unconfirmed: the right password is told to confirm first
    assert _login(client, "new.person@test.local", PW).status_code == 403
    h = token(client, "admin")
    # approval waits for the confirmation
    assert client.patch(f"{API}/users/{uid}", headers=h, json={"status": "active"}).status_code == 409

    outbox.clear()
    assert client.post(f"{API}/auth/verify-email", json={"token": raw}).json() == {"ok": True, "status": "pending"}
    assert [m["To"] for m in outbox] == ["admin@test.local"]  # admins hear only after the address is confirmed
    assert client.post(f"{API}/auth/verify-email", json={"token": raw}).status_code == 400  # single use
    assert "awaiting administrator approval" in _login(client, "new.person@test.local", PW).json()["detail"]

    outbox.clear()
    r = client.patch(f"{API}/users/{uid}", headers=h, json={"status": "active"})
    assert r.status_code == 200 and r.json()["status"] == "active"
    assert [m["To"] for m in outbox] == ["new.person@test.local"]
    assert _login(client, "new.person@test.local", PW).status_code == 200
    with session_scope() as s:
        actions = [a.action for a in s.scalars(select(AuditEvent).where(AuditEvent.entity_id == uid))]
    assert {"account.registered", "account.email_verified", "user.approved"} <= set(actions)

    # registering an existing address: identical answer, account untouched, owner emailed
    outbox.clear()
    again = _register(client, password="some-other-password")
    assert again.status_code == 202 and again.json() == accepted
    assert _login(client, "new.person@test.local", PW).status_code == 200  # password unchanged
    assert len(outbox) == 1 and "already have an account" in outbox[0]["Subject"]


def test_reregistering_unconfirmed_sends_fresh_link_and_honeypot_stores_nothing(client, outbox):
    _register(client, email="lost@test.local")
    first = _link(outbox[0], "/verify-email")
    outbox.clear()
    _register(client, email="lost@test.local")
    second = _link(outbox[0], "/verify-email")
    assert first != second
    assert client.post(f"{API}/auth/verify-email", json={"token": first}).status_code == 400
    assert client.post(f"{API}/auth/verify-email", json={"token": second}).status_code == 200

    r = _register(client, email="bot@test.local", website="http://spam")
    assert r.status_code == 202
    with session_scope() as s:
        assert s.scalar(select(User).where(User.email == "bot@test.local")) is None


def test_resend_and_reset_requests_never_reveal_an_account(client, outbox):
    make_user("analyst")
    answers = set()
    for email in ("analyst@test.local", "nobody@test.local"):
        for path in ("verify-email/resend", "password-reset/request"):
            r = client.post(f"{API}/auth/{path}", json={"email": email})
            answers.add((r.status_code, r.text))
    assert len(answers) == 1
    assert [m["To"] for m in outbox] == ["analyst@test.local"]  # only the real, active account got a reset link


def test_password_reset_is_single_use_and_ends_sessions(client, outbox):
    make_user("analyst")
    old = token(client, "analyst")
    for _ in range(2):
        client.post(f"{API}/auth/password-reset/request", json={"email": "analyst@test.local"})
    first, second = _link(outbox[0], "/reset-password"), _link(outbox[1], "/reset-password")
    r = client.post(f"{API}/auth/password-reset/confirm", json={"token": second, "new_password": "brand-new-pass-1"})
    assert r.status_code == 200
    assert client.get(f"{API}/auth/me", headers=old).status_code == 401
    # the same link again, and the other unused link, are both dead
    for t in (second, first):
        assert client.post(f"{API}/auth/password-reset/confirm",
                           json={"token": t, "new_password": "another-pass-12"}).status_code == 400
    assert _login(client, "analyst@test.local", "brand-new-pass-1").status_code == 200
    with session_scope() as s:
        assert all(t.used_at for t in s.scalars(select(PasswordResetToken)))


def test_logout_revokes_this_token_only_and_logout_all_ends_every_session(client):
    make_user("analyst")
    a, b = token(client, "analyst"), token(client, "analyst")
    assert client.post(f"{API}/auth/logout", headers=a).json() == {"ok": True}
    assert client.get(f"{API}/auth/profile", headers=a).status_code == 401  # a copied token is dead too
    assert client.get(f"{API}/auth/profile", headers=b).status_code == 200  # the other browser stays signed in

    c = token(client, "analyst")
    r = client.post(f"{API}/auth/logout-all", headers=b)
    fresh = _bearer(r.json()["token"])
    assert client.get(f"{API}/auth/profile", headers=b).status_code == 401
    assert client.get(f"{API}/auth/profile", headers=c).status_code == 401
    assert client.get(f"{API}/auth/profile", headers=fresh).status_code == 200


def test_status_changes_end_sessions_and_last_admin_is_protected(client):
    make_user("admin")
    make_user("analyst")
    h = token(client, "admin")
    ah = token(client, "analyst")
    with session_scope() as s:
        admin_id = s.scalar(select(User.id).where(User.email == "admin@test.local"))
        analyst_id = s.scalar(select(User.id).where(User.email == "analyst@test.local"))
    assert client.patch(f"{API}/users/{analyst_id}", headers=h, json={"status": "disabled"}).status_code == 200
    assert client.get(f"{API}/auth/me", headers=ah).status_code == 401
    assert client.patch(f"{API}/users/{analyst_id}", headers=h, json={"status": "active"}).status_code == 200
    assert client.get(f"{API}/auth/me", headers=ah).status_code == 401  # reactivation does not revive old tokens

    # an admin cannot demote or disable themself; the last admin cannot be demoted by anyone
    assert client.patch(f"{API}/users/{admin_id}", headers=h, json={"role": "analyst"}).status_code == 409
    assert client.patch(f"{API}/users/{admin_id}", headers=h, json={"status": "disabled"}).status_code == 409
    client.patch(f"{API}/users/{analyst_id}", headers=h, json={"role": "admin"})
    h2 = token(client, "analyst")
    assert client.patch(f"{API}/users/{admin_id}", headers=h2, json={"role": "viewer"}).status_code == 200
    assert client.patch(f"{API}/users/{analyst_id}", headers=h2, json={"status": "disabled"}).status_code == 409
    audit = client.get(f"{API}/admin/audit", headers=h2).json()
    admin_rows = [a for a in audit if a["action"].endswith("_admin")]
    assert [a["action"] for a in admin_rows] == ["user.revoked_admin", "user.granted_admin"]  # newest first
    assert admin_rows[0]["target"] == "admin@test.local" and admin_rows[0]["actor"] == "analyst@test.local"


def test_profile_edit_cannot_touch_role_or_email(client):
    make_user("viewer")
    h = token(client, "viewer")
    r = client.patch(f"{API}/auth/profile", headers=h, json={"organization": "  FAO ", "country": "ken",
                                                            "gender": "female", "role": "admin",
                                                            "email": "x@y.z"})
    assert r.status_code == 200
    body = r.json()
    assert (body["organization"], body["country"], body["gender"], body["role"], body["email"]) == \
        ("FAO", "KEN", "female", "viewer", "viewer@test.local")
    assert client.patch(f"{API}/auth/profile", headers=h, json={"organization": ""}).json()["organization"] is None
    assert client.patch(f"{API}/auth/profile", headers=h, json={"gender": "unknown"}).status_code == 422


def test_non_admin_gets_403_on_every_admin_endpoint(client):
    make_user("publisher")
    h = token(client, "publisher")
    for path in ("/admin/audit", "/admin/invitations", "/admin/api-keys", "/admin/analytics/users",
                 "/admin/data-requests", "/admin/system/summary", "/admin/system/health", "/admin/system/issues",
                 "/admin/system/events", "/admin/system/deployments", "/admin/system/reports"):
        assert client.get(API + path, headers=h).status_code == 403, path
        assert client.get(API + path).status_code == 401, path


# ---------------------------------------------------------------- invitations
def test_invitations_need_token_and_matching_address(client, outbox):
    make_user("admin")
    h = token(client, "admin")
    r = client.post(f"{API}/admin/invitations", headers=h,
                    json={"emails": "Guest@Test.local; guest@test.local, admin@test.local", "role": "analyst"})
    assert r.status_code == 201
    body = r.json()
    assert [i["email"] for i in body["invited"]] == ["guest@test.local"]
    assert body["skipped_registered"] == ["admin@test.local"]
    raw = body["invited"][0]["link"].split("token=")[1]
    assert "token" not in client.get(f"{API}/admin/invitations", headers=h).text  # links are never listed again
    assert len(outbox) == 1

    payload = {"token": raw, "email": "other@test.local", "name": "G", "password": PW}
    assert client.post(f"{API}/auth/register-invited", json=payload).status_code == 400  # wrong address
    assert client.post(f"{API}/auth/register-invited", json={**payload, "token": "x" * 40,
                                                             "email": "guest@test.local"}).status_code == 400
    r = client.post(f"{API}/auth/register-invited", json={**payload, "email": "guest@test.local"})
    assert r.status_code == 201 and r.json()["user"]["role"] == "analyst"
    assert client.post(f"{API}/auth/register-invited", json={**payload, "email": "guest@test.local"}).status_code == 400
    state = client.get(f"{API}/admin/invitations", headers=h).json()["invitations"][0]["state"]
    assert state == "registered"


def test_invitation_takes_over_an_unconfirmed_squatted_address(client, outbox):
    make_user("admin")
    _register(client, email="target@test.local")  # someone squats the address without confirming it
    h = token(client, "admin")
    raw = client.post(f"{API}/admin/invitations", headers=h,
                      json={"emails": "target@test.local"}).json()["invited"][0]["link"].split("token=")[1]
    r = client.post(f"{API}/auth/register-invited",
                    json={"token": raw, "email": "target@test.local", "name": "Real Owner", "password": "owner-pass-123"})
    assert r.status_code == 201
    assert _login(client, "target@test.local", PW).status_code == 401
    assert _login(client, "target@test.local", "owner-pass-123").status_code == 200


def test_invitation_preview_creates_nothing_and_reports_unconfigured_mail(client):
    make_user("admin")
    h = token(client, "admin")
    assert client.post(f"{API}/admin/invitations/preview", headers=h, json={"emails": "a@test.local"}).status_code == 503
    with session_scope() as s:
        assert s.scalar(select(UserInvitation)) is None


# ---------------------------------------------------------------- API keys
def test_api_keys_shown_once_revocable_and_rate_limited(client):
    make_user("admin")
    h = token(client, "admin")
    r = client.post(f"{API}/admin/api-keys", headers=h, json={"label": "Partner dashboard", "rate_limit_per_hour": 2,
                                                               "contact_email": "dev@partner.org"})
    assert r.status_code == 201
    key, kid = r.json()["key"], r.json()["api_key"]["id"]
    assert key.startswith("fsh_live_")
    listing = client.get(f"{API}/admin/api-keys", headers=h).text
    assert key not in listing and "key_hash" not in listing
    with session_scope() as s:
        assert s.get(ApiKey, kid).key_hash != key

    assert client.get(f"{API}/countries", headers={"X-API-Key": "fsh_live_nope"}).status_code == 401
    assert client.get(f"{API}/countries", headers={"X-API-Key": key}).status_code == 200
    assert client.get(f"{API}/countries", headers=_bearer(key)).status_code == 200
    r = client.get(f"{API}/countries", headers={"X-API-Key": key})
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0
    assert client.get(f"{API}/countries").status_code == 200  # anonymous reads stay open
    with session_scope() as s:
        first_use = s.get(ApiKey, kid).last_used_at
    assert first_use is not None

    assert client.delete(f"{API}/admin/api-keys/{kid}", headers=h).status_code == 200
    revoked_at = client.get(f"{API}/admin/api-keys", headers=h).json()["api_keys"][0]["revoked_at"]
    client.delete(f"{API}/admin/api-keys/{kid}", headers=h)
    assert client.get(f"{API}/admin/api-keys", headers=h).json()["api_keys"][0]["revoked_at"] == revoked_at
    r = client.get(f"{API}/countries", headers={"X-API-Key": key})
    assert r.status_code == 403 and "revoked" in r.json()["detail"]
    with session_scope() as s:
        actions = [a.action for a in s.scalars(select(AuditEvent).where(AuditEvent.entity_type == "api_key"))]
    assert sorted(actions) == ["api_key.issued", "api_key.revoked"]


# ---------------------------------------------------------------- data requests
REQ = {"name": "Amina Researcher", "email": "Amina@Uni.example", "organization": "University",
       "indicator_ids": ["poverty_headcount"], "country_codes": ["eth"], "spatial_scope": "country",
       "description": "Poverty headcount for Ethiopia over the last decade, for a thesis chapter.",
       "needed_by": "no_deadline"}


def test_public_request_validation_honeypot_and_throttle(client, outbox):
    make_user("admin")
    r = client.post(f"{API}/data-requests", json=REQ)
    assert r.status_code == 201, r.text
    ref = r.json()["reference"]
    assert re.fullmatch(r"REQ-\d{4}-\d{6}", ref)
    assert sorted(m["To"] for m in outbox) == ["admin@test.local", "amina@uni.example"]
    assert client.post(f"{API}/data-requests", json={**REQ, "country_codes": [], "spatial_scope": "country"}).status_code == 422
    assert client.post(f"{API}/data-requests", json={**REQ, "indicator_ids": ["nope"]}).status_code == 422
    assert client.post(f"{API}/data-requests", json={**REQ, "description": "too short"}).status_code == 422
    assert client.post(f"{API}/data-requests", json={**REQ, "website": "x"}).json()["reference"] is None
    for _ in range(4):
        assert client.post(f"{API}/data-requests", json=REQ).status_code == 201
    assert client.post(f"{API}/data-requests", json=REQ).status_code == 429
    with session_scope() as s:
        assert len(list(s.scalars(select(DataRequest)))) == 5
        refs = {d.reference for d in s.scalars(select(DataRequest))}
    assert len(refs) == 5


def test_closing_needs_resolution_and_never_emails_the_internal_note(client, outbox):
    make_user("admin")
    h = token(client, "admin")
    rid = client.post(f"{API}/data-requests", json=REQ).json()["id"]
    outbox.clear()
    assert client.patch(f"{API}/admin/data-requests/{rid}", headers=h, json={"status": "closed"}).status_code == 422
    r = client.patch(f"{API}/admin/data-requests/{rid}", headers=h, json={
        "admin_note": "INTERNAL: requester is a known reseller", "message_to_requester": "The files are attached.",
        "priority": "high", "assigned_to": "Data team"})
    assert r.status_code == 200 and r.json()["priority"] == "high"
    r = client.patch(f"{API}/admin/data-requests/{rid}", headers=h, json={"status": "closed", "resolution": "fulfilled"})
    assert r.status_code == 200
    assert len(outbox) == 1
    text = outbox[0].get_body(("plain",)).get_content()
    assert "The files are attached." in text and "INTERNAL" not in text and "reseller" not in text
    types = [e["type"] for e in r.json()["events"]]
    assert types[0] == "submitted" and {"note_updated", "message_updated", "priority_changed", "assigned",
                                        "status_changed", "resolution_set", "email_queued"} <= set(types)
    with session_scope() as s:
        assert s.scalar(select(DataRequestEvent).where(DataRequestEvent.event_type == "email_sent")) is not None
    # reopening clears the resolution
    r = client.patch(f"{API}/admin/data-requests/{rid}", headers=h, json={"status": "in_review"})
    assert r.json()["resolution"] is None
    listing = client.get(f"{API}/admin/data-requests", headers=h, params={"status": "closed"}).json()
    assert listing["requests"] == [] and listing["counts"]["in_review"] == 1  # counts cover the whole queue


def _load_poverty():
    from tests.test_landing import pip_csv
    from tests.test_m6_baseline_climate import fixture
    from app.adapters.worldbank import PipPoverty
    from app.pipeline.runner import run_ingestion
    assert run_ingestion("wb-pip-poverty", "AFRICA", adapter=fixture(PipPoverty, pip_csv()))["status"] == "succeeded"


def _wait_run(client, h, rid):
    for _ in range(50):
        f = client.get(f"{API}/admin/data-requests/{rid}/fulfil", headers=h).json()["fulfilment"]
        if f["state"] != "running":
            return f
        time.sleep(0.1)
    raise AssertionError("collection did not finish")


def test_fulfilment_collect_then_send(client, outbox):
    make_user("admin")
    _load_poverty()
    h = token(client, "admin")
    rid = client.post(f"{API}/data-requests", json={**REQ, "contact_ok": False}).json()["id"]
    assert client.post(f"{API}/admin/data-requests/{rid}/fulfil/send", headers=h, json={}).status_code == 409
    assert client.post(f"{API}/admin/data-requests/{rid}/fulfil", headers=h,
                       json={"country_codes": [], "indicator_ids": ["nope"]}).status_code == 422

    # reuse terms not confirmed: nothing redistributed, the rows are listed as withheld
    client.post(f"{API}/admin/data-requests/{rid}/fulfil", headers=h, json={})
    run = _wait_run(client, h, rid)
    assert run["state"] == "succeeded" and run["files"][0]["rows"] == 0 and run["withheld"][0]["rows"] > 0

    with session_scope() as s:
        s.get(Dataset, "wb-pip-poverty").redistribution = "attribution"
    client.post(f"{API}/admin/data-requests/{rid}/fulfil", headers=h, json={"start": "2016-01-01"})
    run = _wait_run(client, h, rid)
    f = run["files"][0]
    assert run["sendable"] and f["rows"] > 0 and f["countries"] == ["ETH"]
    csv_text = client.get(f"{API}/admin/data-requests/{rid}/fulfil/files/{f['name']}", headers=h).text
    assert csv_text.splitlines()[0].startswith("iso3,country,indicator_id")
    assert all(",2015-" not in line for line in csv_text.splitlines()[1:])  # period honoured
    assert client.get(f"{API}/admin/data-requests/{rid}/fulfil/files/..%2F..%2Fsecret.csv", headers=h).status_code == 404

    outbox.clear()
    # no consent: the real send is blocked, a test send to an administrator is not
    assert client.post(f"{API}/admin/data-requests/{rid}/fulfil/send", headers=h, json={}).status_code == 403
    assert client.post(f"{API}/admin/data-requests/{rid}/fulfil/send", headers=h,
                       json={"to": "someone@else.org"}).status_code == 422
    r = client.post(f"{API}/admin/data-requests/{rid}/fulfil/send", headers=h,
                    json={"to": "admin@test.local", "message": "Here you are."})
    assert r.status_code == 200
    msg = outbox[0]
    assert msg["Subject"].startswith("[TEST]") and msg["To"] == "admin@test.local"
    assert [p.get_filename() for p in msg.iter_attachments()] == [f["name"]]

    # a failed run is never sendable, even though an earlier run succeeded
    with session_scope() as s:
        s.add(FulfilRun(request_id=rid, run_key="20990101T000000Z", owner="web:x", status="failed", error="boom",
                        params={}, files=[], withheld=[]))
    assert client.post(f"{API}/admin/data-requests/{rid}/fulfil/send", headers=h,
                       json={"to": "admin@test.local"}).status_code == 409


# ---------------------------------------------------------------- System Monitor
def test_unhandled_errors_are_captured_grouped_and_regress(client, monkeypatch):
    make_user("admin")
    h = token(client, "admin")
    from app.services import landing

    def boom(db):
        raise RuntimeError("map layer exploded")
    monkeypatch.setattr(landing, "map_layers", boom)
    r = client.get(f"{API}/landing/map", headers={"X-Request-ID": "req-test-000001"})
    assert r.status_code == 500 and r.headers["X-Request-ID"] == "req-test-000001"
    assert r.json()["request_id"] == "req-test-000001"
    client.get(f"{API}/landing/map")
    assert client.get(f"{API}/observations/does-not-exist").status_code == 404  # refusals are not captured
    with session_scope() as s:
        issues = list(s.scalars(select(SystemIssue)))
        assert len(issues) == 1 and issues[0].count == 2 and issues[0].exception_type == "RuntimeError"
        assert s.scalar(select(SystemEvent).where(SystemEvent.status_code == 404)) is None
        iid = issues[0].id
    assert client.patch(f"{API}/admin/system/issues/{iid}", headers=h, json={"status": "regression"}).status_code == 422
    assert client.patch(f"{API}/admin/system/issues/{iid}", headers=h, json={"status": "resolved"}).status_code == 200
    client.get(f"{API}/landing/map")
    detail = client.get(f"{API}/admin/system/issues/{iid}", headers=h).json()
    assert detail["status"] == "regression" and "map layer exploded" in detail["latest_stack"]
    summary = client.get(f"{API}/admin/system/summary", headers=h).json()
    assert summary["technical"] == "degraded" and summary["kpis"]["errors_1h"] == 3


def test_telemetry_and_user_reports(client):
    make_user("admin")
    h = token(client, "admin")
    assert client.post(f"{API}/telemetry/frontend-error", json={"message": "x", "route": "/api/v1/countries",
                                                                 "status_code": 404}).status_code == 202
    client.post(f"{API}/telemetry/frontend-error", json={"message": "Failed to fetch", "route": "/api/v1/x?y=1",
                                                          "status_code": None, "page": "/overview"})
    events = client.get(f"{API}/admin/system/events", headers=h).json()
    assert len(events) == 1 and events[0]["route"] == "/api/v1/x" and events[0]["level"] == "warning"

    assert client.post(f"{API}/issues/report", json={"kind": "feedback", "message": "Lovely maps",
                                                      "website": "spam"}).status_code == 201
    assert client.post(f"{API}/issues/report", json={"kind": "defect", "message": "Chart is blank on KEN",
                                                      "page": "/countries/KEN"}).status_code == 201
    client.post(f"{API}/issues/report", json={"kind": "feedback", "message": "Please add Sudan prices"})
    with session_scope() as s:
        assert len(list(s.scalars(select(UserReport)))) == 2
    assert client.get(f"{API}/admin/system/summary", headers=h).json()["kpis"]["new_defect_reports"] == 1


def test_analytics_never_drops_not_stated(client):
    make_user("admin")
    make_user("viewer")
    h = token(client, "admin")
    client.patch(f"{API}/auth/profile", headers=h, json={"country": "ETH", "gender": "female"})
    a = client.get(f"{API}/admin/analytics/users", headers=h).json()
    assert a["tiles"]["registered"] == 2 and a["tiles"]["admins"] == 1
    assert {"key": None, "count": 1} in a["gender"] and {"key": "female", "count": 1} in a["gender"]
    assert len(a["registrations_by_month"]) == 12


def test_cli_approval_obeys_console_rules_and_audits(client, outbox):
    from app import cli
    make_user("admin")
    _register(client, email="cli@test.local")
    assert cli.main(["approve-user", "--email", "cli@test.local"]) == 2  # unconfirmed
    assert cli.main(["approve-user", "--email", "cli@test.local", "--force"]) == 0
    assert cli.main(["set-user-status", "--email", "admin@test.local", "--status", "disabled"]) == 2  # last admin
    with session_scope() as s:
        a = s.scalar(select(AuditEvent).where(AuditEvent.action == "user.approved"))
        assert a.actor_id.startswith("cli:") and a.detail["forced"] is True
        assert s.scalar(select(User).where(User.email == "cli@test.local")).status == "active"


def test_indicator_list_and_approval_email_in_the_registrants_language(client, outbox):
    inds = client.get(f"{API}/indicators").json()
    assert any(i["id"] == "market_price" and i["module_id"] == "M3" for i in inds)
    make_user("admin")
    _register(client, email="fr@test.local", language="fr")
    assert "Confirmez" in outbox[0]["Subject"]
    client.post(f"{API}/auth/verify-email", json={"token": _link(outbox[0], "/verify-email")})
    with session_scope() as s:
        uid = s.scalar(select(User.id).where(User.email == "fr@test.local"))
    outbox.clear()
    client.patch(f"{API}/users/{uid}", headers=token(client, "admin"), json={"status": "active"})
    assert outbox[0]["Subject"].startswith("Votre compte est activé")
