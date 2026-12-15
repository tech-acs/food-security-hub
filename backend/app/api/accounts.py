"""Account lifecycle (public and self-service): request access, confirm the address, reset a forgotten password,
accept an invitation, edit one's profile, sign out (this browser) and sign out everywhere.

    register --> pending (unconfirmed) --confirm--> pending (confirmed) --admin approves--> active
    invitation link (secret token + the invited address) -------------------------------> active

No answer reveals whether an address has an account: registration, confirmation resend and reset requests answer
identically whatever the address's state, and email the owner instead. Emails go out from background tasks after
the response, built from plain values (never ORM rows).
"""
import re
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import AuditEvent, PasswordResetToken, RevokedSession, User, UserInvitation
from app.models.common import Role
from app.services import emails, login_limits, mailer, throttle
from app.security import (
    Principal, bearer, bump_session_version, current_principal, decode_token, hash_password, issue_token,
    mark_password_changed, new_secret, token_hash,
)

router = APIRouter(prefix="/api/v1", tags=["accounts"])
MIN_PASSWORD = 10
EMAIL_RE = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
GENDERS = ("female", "male", "other", "prefer_not_to_say")
ACCEPTED = {"ok": True, "message": "If this address can receive email, a message with the next step is on its way."}


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(d: datetime | None) -> datetime | None:
    return d.replace(tzinfo=UTC) if d is not None and d.tzinfo is None else d


def _norm_email(v: str) -> str:
    return v.strip().lower()


def _opt(v: str | None) -> str | None:
    """Profile fields: an empty string clears the field."""
    v = (v or "").strip()
    return v or None


class Profile(BaseModel):
    organization: str | None = Field(None, max_length=200)
    country: str | None = Field(None, max_length=3)
    gender: str | None = None

    @field_validator("country")
    @classmethod
    def _country(cls, v):
        v = _opt(v)
        if v is not None and not re.fullmatch(r"[A-Za-z]{3}", v):
            raise ValueError("country must be an ISO 3166 alpha-3 code")
        return v.upper() if v else None

    @field_validator("gender")
    @classmethod
    def _gender(cls, v):
        v = _opt(v)
        if v is not None and v not in GENDERS:
            raise ValueError(f"gender must be one of {', '.join(GENDERS)}")
        return v


def _profile_out(u: User) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role, "is_admin": u.is_admin,
            "status": u.status, "organization": u.organization, "country": u.country, "gender": u.gender,
            "language": u.language,
            "country_scope": u.country_scope, "can_access_restricted": u.can_access_restricted,
            "must_change_password": u.must_change_password, "created_at": u.created_at,
            "last_login_at": u.last_login_at, "password_changed_at": u.password_changed_at,
            "email_verified_at": u.email_verified_at, "approved_at": u.approved_at}


def _admin_emails(db: Session) -> list[str]:
    return list(db.scalars(select(User.email).where(User.role == Role.admin.value, User.status == "active")))


def _send(bg: BackgroundTasks, to: list[str], msg: tuple[str, str]) -> None:
    bg.add_task(mailer.send_quiet, to, msg[0], msg[1])


def _new_verification(u: User) -> str:
    raw = new_secret()
    u.email_verification_token_hash = token_hash(raw)
    u.email_verification_expires_at = _now() + timedelta(hours=get_settings().email_verification_hours)
    return emails.link(f"/verify-email?token={raw}")


# ---------------------------------------------------------------- registration
class RegisterIn(Profile):
    email: str = Field(min_length=3, max_length=200, pattern=EMAIL_RE)
    name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=MIN_PASSWORD, max_length=200)
    language: str = "en"
    website: str | None = None  # honeypot: people never see this field


@router.post("/auth/register", status_code=202)
def register(body: RegisterIn, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db)):
    if body.website:
        return ACCEPTED  # a bot filled the hidden field: store nothing, say nothing
    wait = throttle.hit(db, "register-ip", throttle.client_ip(request))
    if wait:
        raise HTTPException(429, "Too many requests from this address; try again later.",
                            headers={"Retry-After": str(wait)})
    email = _norm_email(body.email)
    lang = "fr" if body.language == "fr" else "en"
    hours = get_settings().email_verification_hours
    existing = db.scalar(select(User).where(func.lower(User.email) == email))
    if existing is not None:
        # Same answer as a new address; the owner gets an email, and the account is not touched -- except that a
        # pending, unconfirmed account gets a fresh confirmation link (the usual reason to register twice).
        confirm = _new_verification(existing) if existing.status == "pending" and not existing.email_verified_at else None
        db.commit()
        _send(bg, [existing.email], emails.already_registered(lang, existing.name, confirm))
        return ACCEPTED
    u = User(email=email, name=body.name.strip(), password_hash=hash_password(body.password), role=Role.viewer.value,
             status="pending", organization=body.organization, country=body.country, gender=body.gender,
             language=lang, password_changed_at=_now())
    url = _new_verification(u)
    db.add(u)
    db.flush()
    db.add(AuditEvent(actor_id=u.id, actor_role=None, action="account.registered", entity_type="user", entity_id=u.id))
    db.commit()
    _send(bg, [email], emails.verify_email(lang, u.name, url, hours))
    return ACCEPTED


class TokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)


@router.post("/auth/verify-email")
def verify_email(body: TokenIn, bg: BackgroundTasks, db: Session = Depends(get_db)):
    u = db.scalar(select(User).where(User.email_verification_token_hash == token_hash(body.token)))
    if u is None or (_aware(u.email_verification_expires_at) or _now()) < _now():
        raise HTTPException(400, "This confirmation link is invalid or has expired. Ask for a new one.")
    u.email_verified_at = _now()
    u.email_verification_token_hash = None
    u.email_verification_expires_at = None
    db.add(AuditEvent(actor_id=u.id, actor_role=None, action="account.email_verified", entity_type="user",
                      entity_id=u.id))
    db.commit()
    if u.status == "pending":
        # Administrators hear about an account only once someone has shown they control the address.
        _send(bg, _admin_emails(db), emails.admin_new_account(u.name, u.email, u.organization))
    return {"ok": True, "status": u.status}


class EmailIn(BaseModel):
    email: str = Field(min_length=3, max_length=200)
    language: str = "en"


@router.post("/auth/verify-email/resend", status_code=202)
def resend_verification(body: EmailIn, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db)):
    email = _norm_email(body.email)
    if throttle.hit(db, "verify-resend-ip", throttle.client_ip(request)) or \
            throttle.hit(db, "verify-resend-email", email):
        db.commit()
        return ACCEPTED  # same answer when throttled: the limit must not reveal anything either
    u = db.scalar(select(User).where(func.lower(User.email) == email))
    if u is not None and u.status == "pending" and not u.email_verified_at:
        url = _new_verification(u)
        db.commit()
        _send(bg, [u.email], emails.verify_email(body.language, u.name, url, get_settings().email_verification_hours))
    else:
        db.commit()
    return ACCEPTED


# ---------------------------------------------------------------- password reset by email
@router.post("/auth/password-reset/request", status_code=202)
def password_reset_request(body: EmailIn, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db)):
    email = _norm_email(body.email)
    if throttle.hit(db, "reset-ip", throttle.client_ip(request)) or throttle.hit(db, "reset-email", email):
        db.commit()
        return ACCEPTED
    u = db.scalar(select(User).where(func.lower(User.email) == email))
    if u is not None and u.status == "active":
        raw = new_secret()
        minutes = get_settings().password_reset_minutes
        db.add(PasswordResetToken(user_id=u.id, token_hash=token_hash(raw),
                                  expires_at=_now() + timedelta(minutes=minutes)))
        db.commit()
        _send(bg, [u.email], emails.password_reset(body.language, u.name,
                                                   emails.link(f"/reset-password?token={raw}"), minutes))
    else:
        db.commit()
    return ACCEPTED


class ResetConfirm(TokenIn):
    new_password: str = Field(min_length=MIN_PASSWORD, max_length=200)


@router.post("/auth/password-reset/confirm")
def password_reset_confirm(body: ResetConfirm, db: Session = Depends(get_db)):
    t = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash(body.token)))
    u = db.get(User, t.user_id) if t else None
    if t is None or t.used_at is not None or _aware(t.expires_at) < _now() or u is None or u.status != "active":
        raise HTTPException(400, "This reset link is invalid, already used or expired. Ask for a new one.")
    mark_password_changed(u, body.new_password, must_change=False)  # also ends every session
    # single use, and it retires every other unused link for this account
    db.execute(update(PasswordResetToken).where(PasswordResetToken.user_id == u.id,
                                                PasswordResetToken.used_at.is_(None)).values(used_at=_now()))
    login_limits.clear(db, u.email)
    db.add(AuditEvent(actor_id=u.id, actor_role=u.role, action="auth.password_reset_by_email", entity_type="user",
                      entity_id=u.id))
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- sessions
@router.post("/auth/logout")
def logout(creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)):
    """Revoke the presented token itself (this browser only); other sessions stay signed in."""
    if creds is None:
        return {"ok": True}
    try:
        payload = decode_token(creds.credentials)
    except Exception:  # noqa: BLE001 (an expired or foreign token is already unusable)
        return {"ok": True}
    jti, exp = payload.get("jti"), payload.get("exp")
    if jti and exp:
        db.execute(delete(RevokedSession).where(RevokedSession.expires_at < _now()))
        if db.get(RevokedSession, jti) is None:
            db.add(RevokedSession(jti=jti, user_id=payload.get("sub"), expires_at=datetime.fromtimestamp(exp, UTC)))
        db.add(AuditEvent(actor_id=payload.get("sub"), actor_role=payload.get("role"), action="auth.logout",
                          entity_type="user", entity_id=payload.get("sub")))
        db.commit()
    return {"ok": True}


def _signed_in(p: Principal, db: Session) -> User:
    if not p.is_authenticated:
        raise HTTPException(401, "Sign-in required")
    u = db.get(User, p.id)
    if u is None:
        raise HTTPException(401, "Sign-in required")
    return u


@router.post("/auth/logout-all")
def logout_all(db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    """End every session of this account, then hand this browser a fresh token so it stays signed in."""
    u = _signed_in(p, db)
    bump_session_version(u)
    db.add(AuditEvent(actor_id=u.id, actor_role=u.role, action="auth.logout_all", entity_type="user", entity_id=u.id))
    db.commit()
    return {"token": issue_token(u), "user": {"id": u.id, "name": u.name, "email": u.email, "role": u.role,
                                              "must_change_password": u.must_change_password}}


@router.get("/auth/profile")
def get_profile(db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    return _profile_out(_signed_in(p, db))


class ProfileUpdate(Profile):
    name: str | None = Field(None, min_length=1, max_length=200)
    language: str | None = Field(None, pattern="^(en|fr)$")


@router.patch("/auth/profile")
def update_profile(body: ProfileUpdate, db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    """Name, organisation, country and gender. Never email, status, role or permissions."""
    u = _signed_in(p, db)
    sent = body.model_fields_set
    if "name" in sent and body.name is not None:
        u.name = body.name.strip()
    for f in ("organization", "country", "gender"):
        if f in sent:
            setattr(u, f, _opt(getattr(body, f)))
    if body.language:
        u.language = body.language
    db.add(AuditEvent(actor_id=u.id, actor_role=u.role, action="account.profile_updated", entity_type="user",
                      entity_id=u.id, detail={"fields": sorted(sent)}))
    db.commit()
    return _profile_out(u)


# ---------------------------------------------------------------- invitations (invitee side)
def _invitation(db: Session, raw: str) -> UserInvitation | None:
    inv = db.scalar(select(UserInvitation).where(UserInvitation.token_hash == token_hash(raw)))
    if inv is None or inv.used_at is not None or _aware(inv.expires_at) < _now():
        return None
    return inv


@router.post("/auth/invitation")
def check_invitation(body: TokenIn, request: Request, db: Session = Depends(get_db)):
    wait = throttle.hit(db, "invite-check-ip", throttle.client_ip(request))
    db.commit()
    if wait:
        raise HTTPException(429, "Too many requests; try again later.", headers={"Retry-After": str(wait)})
    inv = _invitation(db, body.token)
    if inv is None:
        raise HTTPException(400, "This invitation link is invalid, already used or expired.")
    return {"email": inv.email, "role": inv.role, "expires_at": inv.expires_at}


class InvitedRegister(RegisterIn):
    token: str = Field(min_length=10, max_length=200)


@router.post("/auth/register-invited", status_code=201)
def register_invited(body: InvitedRegister, db: Session = Depends(get_db)):
    """Needs the secret token *and* the invited address: the address alone never activates an account."""
    inv = _invitation(db, body.token)
    email = _norm_email(body.email)
    if inv is None or inv.email != email:
        raise HTTPException(400, "This invitation link is invalid, already used, expired, or for another address.")
    u = db.scalar(select(User).where(func.lower(User.email) == email))
    if u is not None and not (u.status == "pending" and not u.email_verified_at):
        raise HTTPException(409, "This address already has an account. Sign in, or reset the password.")
    now = _now()
    if u is None:
        u = User(email=email, name=body.name.strip(), password_hash="", role=inv.role)
        db.add(u)
    else:
        # Someone registered this address without confirming it: the invitee, who proved control of the
        # mailbox, takes the account over. Every session of the squatter ends.
        u.name, u.role = body.name.strip(), inv.role
        bump_session_version(u)
    mark_password_changed(u, body.password, must_change=False)
    u.status, u.email_verified_at, u.approved_at = "active", now, now
    u.organization, u.country, u.gender = body.organization, body.country, body.gender
    u.language = "fr" if body.language == "fr" else "en"
    u.email_verification_token_hash = u.email_verification_expires_at = None
    inv.used_at = inv.registered_at = now
    db.flush()
    db.add(AuditEvent(actor_id=u.id, actor_role=u.role, action="invitation.accepted", entity_type="user",
                      entity_id=u.id, detail={"invitation_id": inv.id, "invited_by": inv.invited_by}))
    u.last_login_at = now
    db.commit()
    return {"token": issue_token(u), "user": {"id": u.id, "name": u.name, "email": u.email, "role": u.role,
                                              "must_change_password": False}}
