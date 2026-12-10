"""Sign-in rate limiting.

An account is locked for the rest of the window after `login_max_failures_per_account` failed attempts since its last
successful sign-in; while locked, even the right password is refused, so guessing cannot continue. A client address
gets a looser limit across all accounts. Attempts are kept as hashed emails and pruned by the daily metrics job.
"""
import hashlib
import math
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import LoginAttempt

KEEP_DAYS = 30


def email_hash(email: str) -> str:
    return hashlib.sha256(email.strip().lower().encode()).hexdigest()


def _retry_after(oldest: datetime, window: timedelta, now: datetime) -> int:
    if oldest.tzinfo is None:
        oldest = oldest.replace(tzinfo=UTC)
    return max(1, math.ceil((oldest + window - now).total_seconds()))


def blocked_for(s: Session, email: str, ip: str | None) -> int:
    """Seconds until another attempt is allowed (0 = allowed now)."""
    cfg = get_settings()
    now = datetime.now(UTC)
    window = timedelta(minutes=cfg.login_window_minutes)
    h = email_hash(email)
    last_ok = s.scalar(select(func.max(LoginAttempt.at)).where(LoginAttempt.email_hash == h,
                                                                 LoginAttempt.succeeded.is_(True)))
    since = max(now - window, last_ok) if last_ok else now - window
    n, oldest = s.execute(select(func.count(), func.min(LoginAttempt.at)).where(
        LoginAttempt.email_hash == h, LoginAttempt.succeeded.is_(False), LoginAttempt.at > since)).one()
    if n >= cfg.login_max_failures_per_account:
        return _retry_after(oldest, window, now)
    if ip:
        n, oldest = s.execute(select(func.count(), func.min(LoginAttempt.at)).where(
            LoginAttempt.ip == ip, LoginAttempt.succeeded.is_(False), LoginAttempt.at > now - window)).one()
        if n >= cfg.login_max_failures_per_ip:
            return _retry_after(oldest, window, now)
    return 0


def record(s: Session, email: str, ip: str | None, succeeded: bool) -> None:
    s.add(LoginAttempt(email_hash=email_hash(email), ip=(ip or "")[:64] or None, succeeded=succeeded))


def clear(s: Session, email: str) -> None:
    """Forget an account's failed attempts (after an administrator resets its password)."""
    s.execute(delete(LoginAttempt).where(LoginAttempt.email_hash == email_hash(email),
                                         LoginAttempt.succeeded.is_(False)))


def prune(s: Session) -> int:
    res = s.execute(delete(LoginAttempt).where(LoginAttempt.at < datetime.now(UTC) - timedelta(days=KEEP_DAYS)))
    return res.rowcount or 0
