"""Rate limits for public forms (registration, confirmation resend, password reset, data requests, problem
reports, frontend telemetry).

Hits live in the database, so every API worker shares one count. The key (a client address or an email) is
stored only as a hash. Old hits are pruned by the daily metrics job.
"""
import hashlib
import math
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import ThrottleHit

LIMITS = {  # bucket: (hits allowed, window in seconds)
    "register-ip": (10, 3600),
    "verify-resend-email": (3, 3600),
    "verify-resend-ip": (20, 3600),
    "reset-email": (3, 3600),
    "reset-ip": (20, 3600),
    "data-request-ip": (5, 3600),
    "report-ip": (10, 3600),
    "telemetry-ip": (60, 3600),
    "invite-check-ip": (30, 3600),
}


def _hash(bucket: str, key: str) -> str:
    return hashlib.sha256(f"{bucket}|{key.strip().lower()}".encode()).hexdigest()


def hit(s: Session, bucket: str, key: str | None) -> int:
    """Record a hit and return 0, or return the seconds to wait (nothing recorded) when over the limit."""
    if not key:
        return 0
    limit, window = LIMITS[bucket]
    now = datetime.now(UTC)
    h = _hash(bucket, key)
    n, oldest = s.execute(select(func.count(), func.min(ThrottleHit.at)).where(
        ThrottleHit.bucket == bucket, ThrottleHit.key_hash == h,
        ThrottleHit.at > now - timedelta(seconds=window))).one()
    if n >= limit:
        if oldest.tzinfo is None:
            oldest = oldest.replace(tzinfo=UTC)
        return max(1, math.ceil((oldest + timedelta(seconds=window) - now).total_seconds()))
    s.add(ThrottleHit(bucket=bucket, key_hash=h))
    s.flush()
    return 0


def client_ip(request) -> str | None:
    return request.client.host if request.client else None
