"""Authentication (signed bearer tokens) and role/scope authorization.

Anonymous callers are public viewers. Authorization is enforced server-side in every router via
`require_role` and the scope helpers; the UI only mirrors it.

Sessions are revocable three ways: `sv` (the user's session_version; bumped by a status change, a password reset
or "sign out everywhere"), `auth_ms` against password_changed_at, and `jti` (one token, listed in
revoked_sessions by sign-out until the token would have expired anyway).
"""
import base64
import hashlib
import hmac
import os
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import User
from app.models.common import ROLE_RANK, Role

_PBKDF2_ITER = 390_000
API_KEY_PREFIX = "fsh_live_"
bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _PBKDF2_ITER)
    return f"pbkdf2_sha256${_PBKDF2_ITER}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, it, salt, dk = stored.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt), int(it))
        return hmac.compare_digest(calc, base64.b64decode(dk))
    except ValueError:
        return False


_DUMMY_HASH: str | None = None


def verify_dummy(password: str) -> None:
    """Spend the same time as a real password check, so an unknown address cannot be told apart by timing."""
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password(secrets.token_urlsafe(32))
    verify_password(password, _DUMMY_HASH)


def new_secret() -> str:
    """A token for an emailed link (confirmation, invitation, reset): 256 bits, URL-safe."""
    return secrets.token_urlsafe(32)


def token_hash(raw: str) -> str:
    """SHA-256 of an emailed secret or API key; only this is stored."""
    return hashlib.sha256(raw.encode()).hexdigest()


def issue_token(user: User) -> str:
    cfg = get_settings()
    now = datetime.now(UTC)
    # `auth_ms` (issue time in milliseconds) lets a password change end every earlier session; `iat` is whole seconds.
    payload = {"sub": user.id, "role": user.role, "iat": int(now.timestamp()), "auth_ms": int(now.timestamp() * 1000),
               "sv": user.session_version or 1, "jti": uuid.uuid4().hex,
               "exp": now + timedelta(minutes=cfg.token_ttl_minutes)}
    return jwt.encode(payload, cfg.require_secret(), algorithm="HS256")


def decode_token(raw: str) -> dict:
    return jwt.decode(raw, get_settings().require_secret(), algorithms=["HS256"])


def bump_session_version(user: User) -> None:
    """End every session of this account (each token carries the version it was issued under)."""
    user.session_version = (user.session_version or 1) + 1


def mark_password_changed(user: User, password: str, *, must_change: bool) -> None:
    """Set a new password and end every session issued before now."""
    user.password_hash = hash_password(password)
    user.password_changed_at = datetime.now(UTC)
    user.must_change_password = must_change
    bump_session_version(user)


def token_still_valid(user: User, payload: dict) -> bool:
    if user.password_changed_at is None:
        return True
    issued = payload.get("auth_ms")
    changed = user.password_changed_at
    if changed.tzinfo is None:
        changed = changed.replace(tzinfo=UTC)
    return isinstance(issued, int) and issued >= int(changed.timestamp() * 1000)


@dataclass
class Principal:
    id: str | None
    role: Role
    name: str = "Public viewer"
    email: str | None = None
    country_scope: list[str] | None = None
    can_access_restricted: bool = False

    @property
    def is_authenticated(self) -> bool:
        return self.id is not None

    def at_least(self, role: Role) -> bool:
        return ROLE_RANK[self.role] >= ROLE_RANK[role]

    def can_see_country(self, iso3: str) -> bool:
        return self.country_scope is None or iso3 in self.country_scope


PUBLIC = Principal(id=None, role=Role.viewer)


def current_principal(creds: HTTPAuthorizationCredentials | None = Depends(bearer),
                      db: Session = Depends(get_db)) -> Principal:
    if creds is None or creds.credentials.startswith(API_KEY_PREFIX):
        return PUBLIC  # a public-API key is checked by the API-key middleware, not here
    try:
        payload = decode_token(creds.credentials)
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    user = db.get(User, payload.get("sub"))
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account inactive")
    if not token_still_valid(user, payload):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session ended by a password change; sign in again")
    if int(payload.get("sv") or 1) != (user.session_version or 1):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session ended; sign in again")
    jti = payload.get("jti")
    if jti:
        from app.models import RevokedSession
        if db.get(RevokedSession, jti) is not None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Signed out; sign in again")
    return Principal(id=user.id, role=Role(user.role), name=user.name, email=user.email,
                     country_scope=user.country_scope, can_access_restricted=user.can_access_restricted)


def require_role(role: Role):
    def dep(p: Principal = Depends(current_principal)) -> Principal:
        if not p.is_authenticated:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign-in required")
        if not p.at_least(role):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Requires role '{role.value}' or higher")
        return p
    return dep
