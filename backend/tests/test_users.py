"""User administration: create/update/reset, last-admin protection, session revocation, self-service change."""
from sqlalchemy import select

from app.db import session_scope
from app.models import AuditEvent, User
from tests.test_api import make_user, token


def _login(client, email, password):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_users_api_is_admin_only(client):
    make_user("analyst")
    assert client.get("/api/v1/users").status_code == 401
    assert client.get("/api/v1/users", headers=token(client, "analyst")).status_code == 403
    assert client.post("/api/v1/users", json={"email": "x@test.local", "name": "x"},
                       headers=token(client, "analyst")).status_code == 403


def test_create_user_with_temporary_password_and_forced_change(client):
    make_user("admin")
    h = token(client, "admin")
    r = client.post("/api/v1/users", headers=h, json={
        "email": "New.Analyst@Test.local", "name": "New analyst", "role": "analyst",
        "country_scope": ["ken", "ETH"], "can_access_restricted": False})
    assert r.status_code == 201, r.text
    body = r.json()
    temp = body["temporary_password"]
    assert len(temp) >= 12
    u = body["user"]
    assert u["email"] == "new.analyst@test.local" and u["role"] == "analyst"
    assert u["country_scope"] == ["ETH", "KEN"] and u["must_change_password"] is True
    # duplicate (case-insensitive) and bad input
    assert client.post("/api/v1/users", headers=h, json={"email": "NEW.analyst@test.local", "name": "x"}).status_code == 409
    assert client.post("/api/v1/users", headers=h, json={"email": "z@test.local", "name": "z",
                                                         "country_scope": ["XXX"]}).status_code == 422
    assert client.post("/api/v1/users", headers=h, json={"email": "z@test.local", "name": "z",
                                                         "country_scope": []}).status_code == 422
    assert client.post("/api/v1/users", headers=h, json={"email": "z@test.local", "name": "z",
                                                         "role": "superuser"}).status_code == 422

    login = _login(client, "new.analyst@test.local", temp)
    assert login.status_code == 200 and login.json()["user"]["must_change_password"] is True
    uh = {"Authorization": f"Bearer {login.json()['token']}"}
    assert client.get("/api/v1/auth/me", headers=uh).json()["must_change_password"] is True

    # self-service change: wrong current password, too short, same password
    assert client.post("/api/v1/auth/password", headers=uh, json={"current_password": "nope",
                                                                  "new_password": "a-long-new-password"}).status_code == 403
    assert client.post("/api/v1/auth/password", headers=uh, json={"current_password": temp,
                                                                  "new_password": "short"}).status_code == 422
    ch = client.post("/api/v1/auth/password", headers=uh, json={"current_password": temp,
                                                                "new_password": "a-long-new-password"})
    assert ch.status_code == 200
    fresh = {"Authorization": f"Bearer {ch.json()['token']}"}
    me = client.get("/api/v1/auth/me", headers=fresh).json()
    assert me["authenticated"] and me["must_change_password"] is False
    assert _login(client, "new.analyst@test.local", temp).status_code == 401
    assert _login(client, "new.analyst@test.local", "a-long-new-password").status_code == 200

    listed = client.get("/api/v1/users", headers=h).json()
    assert {x["email"] for x in listed} == {"admin@test.local", "new.analyst@test.local"}
    assert all("password" not in k for x in listed for k in x if k not in ("must_change_password", "password_changed_at"))
    with session_scope() as s:
        actions = [a.action for a in s.scalars(select(AuditEvent).where(AuditEvent.entity_type == "user"))]
        assert "user.created" in actions and "auth.password_changed" in actions
        assert all("temp" not in str(a.detail or "") for a in s.scalars(select(AuditEvent)))


def test_update_scope_role_and_deactivate_take_effect_immediately(client):
    make_user("admin")
    make_user("analyst")
    h = token(client, "admin")
    ah = token(client, "analyst")
    uid = next(x["id"] for x in client.get("/api/v1/users", headers=h).json() if x["role"] == "analyst")

    r = client.patch(f"/api/v1/users/{uid}", headers=h, json={"role": "reviewer", "country_scope": ["KEN"],
                                                              "can_access_restricted": True})
    assert r.status_code == 200
    me = client.get("/api/v1/auth/me", headers=ah).json()  # same token, new rights
    assert me["role"] == "reviewer" and me["country_scope"] == ["KEN"] and me["can_access_restricted"] is True

    r = client.patch(f"/api/v1/users/{uid}", headers=h, json={"all_countries": True})
    assert r.json()["country_scope"] is None

    assert client.patch(f"/api/v1/users/{uid}", headers=h, json={"is_active": False}).status_code == 200
    assert client.get("/api/v1/auth/me", headers=ah).status_code == 401
    # the right password on a disabled account is told why (a wrong one still gets 401)
    assert _login(client, "analyst@test.local", "pw-analyst").status_code == 403
    assert _login(client, "analyst@test.local", "wrong-password").status_code == 401
    assert client.patch("/api/v1/users/nope", headers=h, json={"name": "x"}).status_code == 404

    with session_scope() as s:
        ev = s.scalars(select(AuditEvent).where(AuditEvent.action == "user.updated", AuditEvent.entity_id == uid)
                       .order_by(AuditEvent.at)).all()
        assert ev[0].detail["changes"]["role"] == {"from": "analyst", "to": "reviewer"}


def test_admins_cannot_lock_themselves_out(client):
    """The acting admin is always an active admin, so refusing self-demotion also keeps one admin in place."""
    make_user("admin")
    h = token(client, "admin")
    with session_scope() as s:
        me_id = s.scalar(select(User.id).where(User.email == "admin@test.local"))
    assert client.patch(f"/api/v1/users/{me_id}", headers=h, json={"role": "analyst"}).status_code == 409
    assert client.patch(f"/api/v1/users/{me_id}", headers=h, json={"is_active": False}).status_code == 409
    assert client.patch(f"/api/v1/users/{me_id}", headers=h, json={"name": "Renamed"}).status_code == 200

    r = client.post("/api/v1/users", headers=h, json={"email": "admin2@test.local", "name": "a2", "role": "admin"})
    a2 = r.json()["user"]["id"]
    a2h = {"Authorization": f"Bearer {_login(client, 'admin2@test.local', r.json()['temporary_password']).json()['token']}"}
    assert client.patch(f"/api/v1/users/{me_id}", headers=a2h, json={"role": "viewer"}).status_code == 200
    assert client.patch(f"/api/v1/users/{a2}", headers=a2h, json={"is_active": False}).status_code == 409


def test_password_reset_ends_existing_sessions(client):
    make_user("admin")
    make_user("publisher")
    h = token(client, "admin")
    ph = token(client, "publisher")
    assert client.get("/api/v1/auth/me", headers=ph).json()["authenticated"]
    uid = next(x["id"] for x in client.get("/api/v1/users", headers=h).json() if x["role"] == "publisher")
    r = client.post(f"/api/v1/users/{uid}/reset-password", headers=h)
    assert r.status_code == 200 and r.json()["user"]["must_change_password"] is True
    old = client.get("/api/v1/auth/me", headers=ph)
    assert old.status_code == 401 and "password change" in old.json()["detail"]
    assert _login(client, "publisher@test.local", "pw-publisher").status_code == 401
    new = _login(client, "publisher@test.local", r.json()["temporary_password"])
    assert new.status_code == 200
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new.json()['token']}"}).status_code == 200


def test_token_without_iat_is_rejected_after_a_password_change(client):
    import jwt
    from datetime import UTC, datetime, timedelta
    from app.config import get_settings
    make_user("analyst")
    with session_scope() as s:
        u = s.scalar(select(User).where(User.email == "analyst@test.local"))
        uid, role = u.id, u.role
    legacy = jwt.encode({"sub": uid, "role": role, "exp": datetime.now(UTC) + timedelta(minutes=5)},
                        get_settings().require_secret(), algorithm="HS256")
    lh = {"Authorization": f"Bearer {legacy}"}
    assert client.get("/api/v1/auth/me", headers=lh).status_code == 200  # never changed: legacy tokens still work
    with session_scope() as s:
        from app.security import mark_password_changed
        mark_password_changed(s.get(User, uid), "another-password-1", must_change=False)
    assert client.get("/api/v1/auth/me", headers=lh).status_code == 401


def test_sign_in_is_rate_limited_per_account(client):
    make_user("analyst")
    make_user("admin")
    for _ in range(5):
        assert _login(client, "analyst@test.local", "wrong-password").status_code == 401
    locked = _login(client, "analyst@test.local", "pw-analyst")  # right password, still refused while locked
    assert locked.status_code == 429 and int(locked.headers["Retry-After"]) > 0
    assert "Try again" in locked.json()["detail"]
    # other accounts are unaffected
    assert _login(client, "admin@test.local", "pw-admin").status_code == 200
    with session_scope() as s:
        assert s.scalars(select(AuditEvent).where(AuditEvent.action == "auth.login_failed")).all()

    # an administrator's reset clears the lock
    h = token(client, "admin")
    uid = next(x["id"] for x in client.get("/api/v1/users", headers=h).json() if x["role"] == "analyst")
    temp = client.post(f"/api/v1/users/{uid}/reset-password", headers=h).json()["temporary_password"]
    assert _login(client, "analyst@test.local", temp).status_code == 200


def test_a_successful_sign_in_resets_the_account_count(client):
    make_user("reviewer")
    for _ in range(4):
        _login(client, "reviewer@test.local", "nope")
    assert _login(client, "Reviewer@Test.local ", "pw-reviewer").status_code == 200  # email normalised
    for _ in range(4):
        assert _login(client, "reviewer@test.local", "nope").status_code == 401
    assert _login(client, "reviewer@test.local", "pw-reviewer").status_code == 200


def test_one_address_trying_many_accounts_is_limited(client, monkeypatch):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "login_max_failures_per_ip", 6)
    for i in range(6):
        assert _login(client, f"guess{i}@test.local", "x").status_code == 401
    assert _login(client, "guess99@test.local", "x").status_code == 429


def test_old_attempts_are_pruned(client):
    from datetime import UTC, datetime, timedelta
    from app.models import LoginAttempt
    from app.services import login_limits
    with session_scope() as s:
        s.add(LoginAttempt(email_hash="a" * 64, ip="1.2.3.4", succeeded=False,
                           at=datetime.now(UTC) - timedelta(days=40)))
        s.add(LoginAttempt(email_hash="b" * 64, ip="1.2.3.4", succeeded=False))
    with session_scope() as s:
        assert login_limits.prune(s) == 1
