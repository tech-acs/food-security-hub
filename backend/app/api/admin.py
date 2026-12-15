"""Administration console (admin session only): invitations, public-API keys and registered-user analytics.

Invitation links and API keys are shown once, in the response that creates them; only their SHA-256 is stored,
so a lost link is re-sent and a lost key is reissued, never recovered.
"""
import re
from collections import Counter
from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import ApiKey, AuditEvent, User, UserInvitation
from app.models.common import Role
from app.services import emails, mailer
from app.security import API_KEY_PREFIX, Principal, new_secret, require_role, token_hash

router = APIRouter(prefix="/api/v1/admin", tags=["administration"])
admin = require_role(Role.admin)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(d: datetime | None) -> datetime | None:
    return d.replace(tzinfo=UTC) if d is not None and d.tzinfo is None else d


def _audit(db: Session, p: Principal, action: str, entity_type: str, entity_id: str | None, detail: dict) -> None:
    db.add(AuditEvent(actor_id=p.id, actor_role=p.role, action=action, entity_type=entity_type, entity_id=entity_id,
                      detail=detail))


# ---------------------------------------------------------------- invitations
def _inv_out(i: UserInvitation, now: datetime) -> dict:
    state = "registered" if i.registered_at else "expired" if _aware(i.expires_at) < now else "awaiting"
    return {"id": i.id, "email": i.email, "role": i.role, "state": state, "created_at": i.created_at,
            "last_sent_at": i.last_sent_at, "send_count": i.send_count, "expires_at": i.expires_at,
            "registered_at": i.registered_at, "invited_by": i.invited_by}


@router.get("/invitations")
def list_invitations(db: Session = Depends(get_db), p: Principal = Depends(admin)):
    now = _now()
    return {"mail_configured": mailer.configured(),
            "invitations": [_inv_out(i, now) for i in db.scalars(select(UserInvitation)
                                                                 .order_by(UserInvitation.created_at.desc()))]}


def _split(raw: str) -> list[str]:
    seen, out = set(), []
    for e in re.split(r"[\s,;]+", raw or ""):
        e = e.strip().lower()
        if e and e not in seen:
            seen.add(e)
            out.append(e)
    return out


class InviteIn(BaseModel):
    emails: str = Field(min_length=3, max_length=20000)  # separated by spaces, commas, semicolons or new lines
    role: Role = Role.viewer
    subject: str | None = Field(None, max_length=200)
    message: str | None = Field(None, max_length=4000)


@router.post("/invitations", status_code=201)
def invite(body: InviteIn, bg: BackgroundTasks, db: Session = Depends(get_db), p: Principal = Depends(admin)):
    """Invite 1-100 addresses. The links come back once, so they can be handed over when email is not
    configured; they cannot be retrieved again."""
    addresses = _split(body.emails)
    bad = [e for e in addresses if not EMAIL_RE.match(e)]
    if bad:
        raise HTTPException(422, f"Not email addresses: {', '.join(bad[:10])}")
    if not 1 <= len(addresses) <= 100:
        raise HTTPException(422, "Invite between 1 and 100 addresses at a time")
    # An unconfirmed pending sign-up does not count: the invitation may take that address over (squatting fix).
    registered = set(db.scalars(select(func.lower(User.email)).where(
        func.lower(User.email).in_(addresses),
        ~((User.status == "pending") & User.email_verified_at.is_(None)))))
    cfg = get_settings()
    now = _now()
    inviter = p.name or "An administrator"
    links, skipped = [], sorted(registered)
    for e in addresses:
        if e in registered:
            continue
        raw = new_secret()
        inv = db.scalar(select(UserInvitation).where(UserInvitation.email == e))
        if inv is None:
            inv = UserInvitation(email=e, send_count=0)
            db.add(inv)
        inv.role, inv.subject, inv.message, inv.invited_by = body.role.value, body.subject, body.message, p.id
        inv.token_hash, inv.expires_at = token_hash(raw), now + timedelta(days=cfg.invitation_days)
        inv.used_at = inv.registered_at = None
        inv.send_count = (inv.send_count or 0) + 1
        inv.last_sent_at = now
        db.flush()
        _audit(db, p, "invitation.sent" if inv.send_count == 1 else "invitation.resent", "invitation", inv.id,
               {"email": e, "role": inv.role})
        url = emails.link(f"/invite?token={raw}")
        links.append({"email": e, "link": url})
        if mailer.configured():
            bg.add_task(mailer.send_quiet, [e], *emails.invitation(body.subject, body.message, url, inviter,
                                                                    cfg.invitation_days))
    db.commit()
    return {"invited": links, "skipped_registered": skipped, "mail_configured": mailer.configured(),
            "warning": "These links are shown once. Each works only for its own address."}


@router.post("/invitations/preview")
def preview_invitation(body: InviteIn, db: Session = Depends(get_db), p: Principal = Depends(admin)):
    """Send the exact text to the signed-in administrator, with a dead link. Creates nothing."""
    me = db.get(User, p.id)
    subject, text = emails.invitation(body.subject, body.message, emails.link("/invite?token=PREVIEW-LINK-NOT-VALID"),
                                      p.name or "An administrator", get_settings().invitation_days)
    try:
        mailer.send([me.email], f"[PREVIEW] {subject}", text)
    except mailer.MailNotConfigured as e:
        raise HTTPException(503, str(e)) from None
    except mailer.MailRefused as e:
        raise HTTPException(502, f"The mail server refused the message: {e}") from None
    return {"ok": True, "sent_to": me.email}


@router.delete("/invitations/{inv_id}")
def withdraw_invitation(inv_id: str, db: Session = Depends(get_db), p: Principal = Depends(admin)):
    inv = db.get(UserInvitation, inv_id)
    if inv is None:
        raise HTTPException(404, "Invitation not found")
    _audit(db, p, "invitation.withdrawn", "invitation", inv.id, {"email": inv.email})
    db.delete(inv)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- API keys
def _key_out(k: ApiKey) -> dict:
    return {"id": k.id, "prefix": k.prefix, "label": k.label, "organization": k.organization,
            "contact_email": k.contact_email, "rate_limit_per_hour": k.rate_limit_per_hour,
            "effective_rate_limit_per_hour": k.rate_limit_per_hour or get_settings().api_key_default_rate_per_hour,
            "notes": k.notes, "created_at": k.created_at, "last_used_at": k.last_used_at, "revoked_at": k.revoked_at}


@router.get("/api-keys")
def list_keys(db: Session = Depends(get_db), p: Principal = Depends(admin)):
    keys = db.scalars(select(ApiKey).order_by(ApiKey.revoked_at.is_not(None), ApiKey.created_at.desc()))
    return {"api_keys": [_key_out(k) for k in keys],
            "default_rate_limit_per_hour": get_settings().api_key_default_rate_per_hour}


class KeyIn(BaseModel):
    label: str = Field(min_length=2, max_length=200)
    organization: str | None = Field(None, max_length=200)
    contact_email: str | None = Field(None, max_length=200)
    rate_limit_per_hour: int | None = Field(None, ge=1, le=1_000_000)
    notes: str | None = Field(None, max_length=4000)


@router.post("/api-keys", status_code=201)
def issue_key(body: KeyIn, db: Session = Depends(get_db), p: Principal = Depends(admin)):
    if body.contact_email and not EMAIL_RE.match(body.contact_email.strip()):
        raise HTTPException(422, "contact_email is not an email address")
    raw = API_KEY_PREFIX + new_secret()
    k = ApiKey(key_hash=token_hash(raw), prefix=raw[:16], label=body.label.strip(),
               organization=(body.organization or "").strip() or None,
               contact_email=(body.contact_email or "").strip().lower() or None,
               rate_limit_per_hour=body.rate_limit_per_hour, notes=body.notes, created_by=p.id)
    db.add(k)
    db.flush()
    _audit(db, p, "api_key.issued", "api_key", k.id, {"prefix": k.prefix, "label": k.label,
                                                      "target": k.contact_email or f"key:{k.prefix}"})
    db.commit()
    return {"api_key": _key_out(k), "key": raw,
            "warning": "Copy this key now. It is shown once and cannot be recovered; a lost key is reissued."}


@router.delete("/api-keys/{key_id}")
def revoke_key(key_id: str, db: Session = Depends(get_db), p: Principal = Depends(admin)):
    k = db.get(ApiKey, key_id)
    if k is None:
        raise HTTPException(404, "API key not found")
    if k.revoked_at is None:  # revoking twice keeps the first timestamp
        k.revoked_at = _now()
        _audit(db, p, "api_key.revoked", "api_key", k.id, {"prefix": k.prefix, "label": k.label,
                                                           "target": k.contact_email or f"key:{k.prefix}"})
        db.commit()
    return {"ok": True, "key": _key_out(k)}


# ---------------------------------------------------------------- registered-user analytics
def _bars(values: list[str | None], top: int | None = None) -> list[dict]:
    """Counts with "Not stated" always its own bar (never dropped, never guessed)."""
    c = Counter(v for v in values if v)
    rows = [{"key": k, "count": n} for k, n in c.most_common(top)]
    rows.append({"key": None, "count": sum(1 for v in values if not v)})
    return rows


@router.get("/analytics/users")
def user_analytics(db: Session = Depends(get_db), p: Principal = Depends(admin)):
    """Aggregates over registered accounts. Demographics are optional and self-stated; nothing is inferred."""
    users = list(db.scalars(select(User)))
    now = _now()
    today = now.date()
    tiles = {"registered": len(users), "active_status": sum(u.status == "active" for u in users),
             "pending": sum(u.status == "pending" for u in users),
             "pending_confirmed": sum(u.status == "pending" and u.email_verified_at is not None for u in users),
             "disabled": sum(u.status == "disabled" for u in users), "admins": sum(u.is_admin for u in users),
             "signed_in_30d": sum(1 for u in users if u.last_login_at and now - _aware(u.last_login_at) <= timedelta(days=30))}
    months = []
    y, m = today.year, today.month
    for _ in range(12):
        months.append((y, m))
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    per_month = Counter((_aware(u.created_at).year, _aware(u.created_at).month) for u in users if u.created_at)
    registrations = [{"month": f"{yy}-{mm:02d}", "count": per_month.get((yy, mm), 0)} for yy, mm in reversed(months)]
    buckets = Counter()
    for u in users:
        if not u.last_login_at:
            buckets["never"] += 1
            continue
        d = (now - _aware(u.last_login_at)).days
        buckets["7" if d <= 7 else "30" if d <= 30 else "90" if d <= 90 else "older"] += 1
    recency = [{"key": k, "count": buckets.get(k, 0)} for k in ("7", "30", "90", "older", "never")]
    n = len(users) or 1
    completeness = [{"field": f, "stated": sum(1 for u in users if getattr(u, f)),
                     "share": round(sum(1 for u in users if getattr(u, f)) / n, 3)}
                    for f in ("country", "gender", "organization")]
    # organisations: fold case and spacing, show the most common spelling
    spellings: dict[str, Counter] = {}
    for u in users:
        if u.organization:
            spellings.setdefault(" ".join(u.organization.lower().split()), Counter())[u.organization.strip()] += 1
    orgs = sorted(({"key": sp.most_common(1)[0][0], "count": sum(sp.values())} for sp in spellings.values()),
                  key=lambda r: -r["count"])[:10]
    orgs.append({"key": None, "count": sum(1 for u in users if not u.organization)})
    return {"as_of": date.today(), "tiles": tiles, "registrations_by_month": registrations,
            "sign_in_recency": recency, "profile_completeness": completeness,
            "countries": _bars([u.country for u in users]), "gender": _bars([u.gender for u in users]),
            "roles": _bars([u.role for u in users]), "organizations": orgs}
