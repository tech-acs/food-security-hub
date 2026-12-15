"""Event capture for the System Monitor: unhandled exceptions and 5xx responses, failed jobs, frontend API
failures and outgoing-mail failures.

Deliberate refusals (4xx: validation, "sign-in required", "no data") are correct behaviour and are never captured.
Warning and above group into issues by fingerprint; info events never do. Capture opens its own session and
swallows its own failures: monitoring must never break a request.

Nothing here records request headers, cookies, bodies, tokens or form contents.
"""
from __future__ import annotations

import hashlib
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.config import get_settings

log = logging.getLogger(__name__)
SEVERITY = {"warning": "low", "error": "medium", "critical": "critical"}
RANK = {"low": 0, "medium": 1, "critical": 2}
RETENTION_DAYS = 90


def fingerprint(source: str, exception_type: str | None, route: str | None) -> str:
    return hashlib.sha256(f"{source}|{exception_type or ''}|{route or ''}".encode()).hexdigest()[:32]


def capture_event(source: str, level: str, message: str, *, route: str | None = None, status_code: int | None = None,
                  request_id: str | None = None, exception_type: str | None = None, stack: str | None = None,
                  frontend_sha: str | None = None, issue_id: str | None = None) -> str | None:
    """Store one event; upsert its issue when level >= warning. Returns the issue id (or None)."""
    try:
        from app.db import session_scope
        from app.models import SystemEvent, SystemIssue
        now = datetime.now(UTC)
        with session_scope() as s:
            issue = s.get(SystemIssue, issue_id) if issue_id else None
            if issue is None and level in SEVERITY:
                fp = fingerprint(source, exception_type, route)
                issue = s.scalar(select(SystemIssue).where(SystemIssue.fingerprint == fp))
                if issue is None:
                    title = (f"{exception_type}: " if exception_type else "") + message
                    issue = SystemIssue(fingerprint=fp, title=title[:300], source=source, route=route,
                                        exception_type=exception_type, severity=SEVERITY[level], status="open",
                                        first_seen=now, last_seen=now, count=0)
                    s.add(issue)
            if issue is not None:
                issue.count = (issue.count or 0) + 1
                issue.last_seen = now
                if level in SEVERITY and RANK[SEVERITY[level]] > RANK.get(issue.severity, 0):
                    issue.severity = SEVERITY[level]  # severity only escalates
                if issue.status in ("resolved", "ignored"):
                    issue.status = "regression"  # set by the system only, never offered in the status selector
                s.flush()
            s.add(SystemEvent(at=now, source=source, level=level, message=message[:4000], route=route,
                              status_code=status_code, request_id=request_id, exception_type=exception_type,
                              stack=(stack or None) and stack[-8000:], release_sha=get_settings().running_sha or None,
                              frontend_sha=frontend_sha, issue_id=issue.id if issue else None))
            return issue.id if issue else None
    except Exception:  # noqa: BLE001
        log.exception("could not record a monitoring event")
        return None


def record_deployment() -> None:
    """One row the first time a release boots."""
    cfg = get_settings()
    sha = cfg.running_sha
    if not sha:
        return
    try:
        from app import __version__
        from app.db import session_scope
        from app.models import Deployment
        with session_scope() as s:
            if s.scalar(select(Deployment.id).where(Deployment.sha == sha)) is None:
                s.add(Deployment(sha=sha, environment=cfg.env, version=__version__))
    except Exception:  # noqa: BLE001
        log.exception("could not record the deployment")


def purge(s, now: datetime | None = None) -> dict:
    """Retention: events 90 days; expired session revocations, reset tokens, throttle hits and API-key usage.
    Issues, deployments, user reports and data requests are kept."""
    from sqlalchemy import delete

    from app.models import ApiKeyUsage, PasswordResetToken, RevokedSession, SystemEvent, ThrottleHit
    now = now or datetime.now(UTC)
    out = {}
    for name, stmt in (
        ("system_events", delete(SystemEvent).where(SystemEvent.at < now - timedelta(days=RETENTION_DAYS))),
        ("revoked_sessions", delete(RevokedSession).where(RevokedSession.expires_at < now)),
        ("password_reset_tokens", delete(PasswordResetToken).where(PasswordResetToken.expires_at < now - timedelta(days=7))),
        ("throttle_hits", delete(ThrottleHit).where(ThrottleHit.at < now - timedelta(days=2))),
        ("api_key_usage", delete(ApiKeyUsage).where(ApiKeyUsage.hour < now - timedelta(days=35))),
    ):
        out[name] = s.execute(stmt).rowcount or 0
    return out
