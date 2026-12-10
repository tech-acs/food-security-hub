"""User and permission administration (admin), plus self-service password change.

Temporary passwords are generated server-side, returned once in the response and never stored or logged in clear.
Every password change or reset ends the account's existing sessions (see `security.token_still_valid`).
"""
import secrets
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import AuditEvent, User
from app.models.common import Role
from app.registry.countries import ISO3
from app.services import login_limits
from app.security import (
    Principal, current_principal, issue_token, mark_password_changed, require_role, verify_password,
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
    must_change_password: bool
    created_at: datetime | None
    last_login_at: datetime | None
    password_changed_at: datetime | None


def _out(u: User) -> UserOut:
    return UserOut(id=u.id, email=u.email, name=u.name, role=Role(u.role), country_scope=u.country_scope,
                   can_access_restricted=u.can_access_restricted, is_active=u.is_active,
                   must_change_password=u.must_change_password, created_at=u.created_at,
                   last_login_at=u.last_login_at, password_changed_at=u.password_changed_at)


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
        User.role == Role.admin.value, User.is_active.is_(True), User.id != user_id)) or 0


def _audit(db: Session, p: Principal, action: str, u: User, detail: dict | None = None) -> None:
    db.add(AuditEvent(actor_id=p.id, actor_role=p.role, action=action, entity_type="user", entity_id=u.id,
                      detail=detail))


@router.get("/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), p: Principal = Depends(admin)):
    return [_out(u) for u in db.scalars(select(User).order_by(User.is_active.desc(), User.email))]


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
    u = User(email=email, name=body.name.strip(), role=body.role.value, country_scope=_scope(body.country_scope),
             can_access_restricted=body.can_access_restricted, is_active=True, password_hash="")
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
    is_active: bool | None = None


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: str, body: UserUpdate, db: Session = Depends(get_db), p: Principal = Depends(admin)):
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(404, "User not found")
    before = {"name": u.name, "role": u.role, "country_scope": u.country_scope,
              "can_access_restricted": u.can_access_restricted, "is_active": u.is_active}
    new_role = body.role.value if body.role is not None else u.role
    new_active = body.is_active if body.is_active is not None else u.is_active
    if u.id == p.id and (new_role != Role.admin.value or not new_active):
        raise HTTPException(409, "You cannot remove your own admin role or deactivate your own account")
    if (u.role == Role.admin.value and u.is_active and (new_role != Role.admin.value or not new_active)
            and _other_active_admins(db, u.id) == 0):
        raise HTTPException(409, "This is the last active administrator")
    if body.name is not None:
        u.name = body.name.strip()
    u.role = new_role
    u.is_active = new_active
    if body.all_countries:
        u.country_scope = None
    elif body.country_scope is not None:
        u.country_scope = _scope(body.country_scope)
    if body.can_access_restricted is not None:
        u.can_access_restricted = body.can_access_restricted
    after = {"name": u.name, "role": u.role, "country_scope": u.country_scope,
             "can_access_restricted": u.can_access_restricted, "is_active": u.is_active}
    changes = {k: {"from": before[k], "to": after[k]} for k in before if before[k] != after[k]}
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
