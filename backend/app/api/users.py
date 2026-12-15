"""User and permission administration (admin), plus self-service password change.

Temporary passwords are generated server-side, returned once in the response and never stored or logged in clear.
Every password change or reset ends the account's existing sessions (see `security.token_still_valid`), and so does
every status change (approve, disable, reactivate), through the session version.

Rules: approval needs a confirmed address; nobody can demote or disable the last active administrator; an
administrator cannot remove their own admin role or disable their own account. Every change is audited.
"""
import secrets
from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import AuditEvent, User
from app.models.common import Role
from app.registry.countries import ISO3
from app.services import emails, login_limits, mailer
from app.security import (
    Principal, bump_session_version, current_principal, issue_token, mark_password_changed, new_secret,
    require_role, token_hash, verify_password,
)

router = APIRouter(prefix="/api/v1", tags=["users"])
admin = require_role(Role.admin)
MIN_PASSWORD = 10


class UserOut(BaseModel):
    id: str
    email: str
    name: str
    role: Role
    country_scope: list[str] | None
    can_access_restricted: bool
    is_active: bool
    status: str
    organization: str | None
    country: str | None
    must_change_password: bool
    created_at: datetime | None
    last_login_at: datetime | None
    password_changed_at: datetime | None
    email_verified: bool
    approved_at: datetime | None


def _out(u: User) -> UserOut:
    return UserOut(id=u.id, email=u.email, name=u.name, role=Role(u.role), country_scope=u.country_scope,
                   can_access_restricted=u.can_access_restricted, is_active=u.is_active, status=u.status,
                   organization=u.organization, country=u.country,
                   must_change_password=u.must_change_password, created_at=u.created_at,
                   last_login_at=u.last_login_at, password_changed_at=u.password_changed_at,
                   email_verified=u.email_verified_at is not None, approved_at=u.approved_at)


def _scope(value: list[str] | None) -> list[str] | None:
    """`None` = all countries. A list must name at least one known ISO3 code."""
    if value is None:
        return None
    codes = sorted({c.strip().upper() for c in value if c and c.strip()})
    if not codes:
        raise HTTPException(422, "country_scope must list at least one country, or be null for all countries")
    unknown = [c for c in codes if c not in ISO3]
    if unknown:
        raise HTTPException(422, f"Unknown country codes: {', '.join(unknown)}")
    return codes


def _temp_password() -> str:
    return secrets.token_urlsafe(12)


def _other_active_admins(db: Session, user_id: str) -> int:
    return db.scalar(select(func.count()).select_from(User).where(
        User.role == Role.admin.value, User.status == "active", User.id != user_id)) or 0


def _audit(db: Session, p: Principal, action: str, u: User, detail: dict | None = None) -> None:
    db.add(AuditEvent(actor_id=p.id, actor_role=p.role, action=action, entity_type="user", entity_id=u.id,
                      detail=detail))


@router.get("/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), p: Principal = Depends(admin)):
    order = {"pending": 0, "active": 1, "disabled": 2}
    return sorted((_out(u) for u in db.scalars(select(User).order_by(User.email))), key=lambda o: order.get(o.status, 3))


class UserCreate(BaseModel):
    email: str = Field(min_length=3, max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    name: str = Field(min_length=1, max_length=200)
    role: Role = Role.viewer
    country_scope: list[str] | None = None
    can_access_restricted: bool = False


@router.post("/users", status_code=201)
def create_user(body: UserCreate, db: Session = Depends(get_db), p: Principal = Depends(admin)):
    email = body.email.strip().lower()
    if db.scalar(select(User).where(func.lower(User.email) == email)) is not None:
        raise HTTPException(409, "A user with this email already exists")
    temp = _temp_password()
    now = datetime.now(UTC)
    u = User(email=email, name=body.name.strip(), role=body.role.value, country_scope=_scope(body.country_scope),
             can_access_restricted=body.can_access_restricted, status="active", password_hash="",
             email_verified_at=now, approved_at=now)  # an administrator vouches for the address
    mark_password_changed(u, temp, must_change=True)
    db.add(u)
    db.flush()
    _audit(db, p, "user.created", u, {"role": u.role, "country_scope": u.country_scope,
                                      "can_access_restricted": u.can_access_restricted})
    db.commit()
    return {"user": _out(u), "temporary_password": temp}


class UserUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    role: Role | None = None
    country_scope: list[str] | None = None
    all_countries: bool = False  # explicit switch to "all countries", since null means "unchanged"
    can_access_restricted: bool | None = None
    # "active" approves a pending account or reactivates a disabled one; "disabled" disables. (`is_active` is
    # the older spelling of the same switch.)
    status: str | None = Field(None, pattern="^(active|disabled)$")
    is_active: bool | None = None


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: str, body: UserUpdate, bg: BackgroundTasks, db: Session = Depends(get_db),
                p: Principal = Depends(admin)):
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(404, "User not found")
    before = {"name": u.name, "role": u.role, "country_scope": u.country_scope,
              "can_access_restricted": u.can_access_restricted, "status": u.status}
    new_role = body.role.value if body.role is not None else u.role
    new_status = body.status or ({True: "active", False: "disabled"}[body.is_active] if body.is_active is not None
                                 else u.status)
    if u.id == p.id and (new_role != Role.admin.value or new_status != "active"):
        raise HTTPException(409, "You cannot remove your own admin role or deactivate your own account")
    if (u.role == Role.admin.value and u.status == "active" and (new_role != Role.admin.value or new_status != "active")
            and _other_active_admins(db, u.id) == 0):
        raise HTTPException(409, "This is the last active administrator")
    if u.status == "pending" and new_status == "active" and u.email_verified_at is None:
        raise HTTPException(409, "This address is not confirmed yet; approval waits until its owner confirms it")
    approving = u.status == "pending" and new_status == "active"
    if new_status != u.status:
        action = ("user.approved" if approving else "user.disabled" if new_status == "disabled"
                  else "user.reactivated")
        _audit(db, p, action, u, {"from": u.status, "to": new_status})
        u.status = new_status
        bump_session_version(u)  # every status change ends the account's sessions
        if approving:
            u.approved_at = datetime.now(UTC)
            bg.add_task(mailer.send_quiet, [u.email], *emails.account_approved(u.language, u.name))
    if new_role != u.role and Role.admin.value in (new_role, u.role):
        _audit(db, p, "user.granted_admin" if new_role == Role.admin.value else "user.revoked_admin", u,
               {"from": u.role, "to": new_role})
    if body.name is not None:
        u.name = body.name.strip()
    u.role = new_role
    if body.all_countries:
        u.country_scope = None
    elif body.country_scope is not None:
        u.country_scope = _scope(body.country_scope)
    if body.can_access_restricted is not None:
        u.can_access_restricted = body.can_access_restricted
    after = {"name": u.name, "role": u.role, "country_scope": u.country_scope,
             "can_access_restricted": u.can_access_restricted, "status": u.status}
    # status and admin-role changes have their own audit rows above
    skip = {"status"} | ({"role"} if Role.admin.value in (before["role"], after["role"]) else set())
    changes = {k: {"from": before[k], "to": after[k]} for k in before if before[k] != after[k] and k not in skip}
    if changes:
        _audit(db, p, "user.updated", u, {"changes": changes})
    db.commit()
    return _out(u)


@router.post("/users/{user_id}/reset-password")
def reset_password(user_id: str, db: Session = Depends(get_db), p: Principal = Depends(admin)):
    """Issue a temporary password, end the user's sessions and require a change at next sign-in."""
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(404, "User not found")
    temp = _temp_password()
    mark_password_changed(u, temp, must_change=True)
    login_limits.clear(db, u.email)  # a locked-out person can sign in with the new password straight away
    _audit(db, p, "user.password_reset", u)
    db.commit()
    return {"user": _out(u), "temporary_password": temp}


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=MIN_PASSWORD, max_length=200)


@router.post("/auth/password")
def change_password(body: PasswordChange, db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    """Change one's own password. Other sessions end; the response carries a fresh token for this one."""
    if not p.is_authenticated:
        raise HTTPException(401, "Sign-in required")
    u = db.get(User, p.id)
    if u is None or not verify_password(body.current_password, u.password_hash):
        raise HTTPException(403, "Current password is incorrect")
    if body.new_password == body.current_password:
        raise HTTPException(422, "The new password must differ from the current one")
    mark_password_changed(u, body.new_password, must_change=False)
    db.add(AuditEvent(actor_id=u.id, actor_role=u.role, action="auth.password_changed", entity_type="user",
                      entity_id=u.id))
    db.commit()
    return {"token": issue_token(u), "user": {"id": u.id, "name": u.name, "email": u.email, "role": u.role,
                                              "must_change_password": False}}


@router.post("/users/{user_id}/resend-verification")
def resend_verification(user_id: str, bg: BackgroundTasks, db: Session = Depends(get_db),
                        p: Principal = Depends(admin)):
    from datetime import timedelta

    from app.config import get_settings
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(404, "User not found")
    if u.email_verified_at is not None:
        raise HTTPException(409, "This address is already confirmed")
    if not mailer.configured():
        raise HTTPException(503, "Outgoing email is not configured on this deployment")
    raw = new_secret()
    hours = get_settings().email_verification_hours
    u.email_verification_token_hash = token_hash(raw)
    u.email_verification_expires_at = datetime.now(UTC) + timedelta(hours=hours)
    _audit(db, p, "user.verification_resent", u)
    db.commit()
    bg.add_task(mailer.send_quiet, [u.email], *emails.verify_email(u.language, u.name, emails.link(f"/verify-email?token={raw}"),
                                                                    hours))
    return {"ok": True}


@router.get("/admin/audit")
def audit_log(limit: int = Query(200, ge=1, le=500), action: str | None = None, db: Session = Depends(get_db),
              p: Principal = Depends(admin)):
    """Newest first; the order is part of the content. Rows are never updated or deleted."""
    q = select(AuditEvent)
    if action:
        q = q.where(AuditEvent.action.like(f"{action}%"))
    rows = list(db.scalars(q.order_by(AuditEvent.at.desc(), AuditEvent.id.desc()).limit(limit)))
    ids = {r.actor_id for r in rows} | {r.entity_id for r in rows if r.entity_type == "user"}
    emails_by_id = dict(db.execute(select(User.id, User.email).where(User.id.in_({i for i in ids if i}))).all())
    return [{"id": r.id, "at": r.at, "action": r.action, "actor_id": r.actor_id,
             "actor": emails_by_id.get(r.actor_id) or r.actor_id or "system", "actor_role": r.actor_role,
             "entity_type": r.entity_type, "entity_id": r.entity_id,
             "target": emails_by_id.get(r.entity_id) if r.entity_type == "user" else None,
             "detail": {k: v for k, v in (r.detail or {}).items() if k != "ip"}} for r in rows]
