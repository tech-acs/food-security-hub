"""Administration console: sessions, invitations, password resets, API keys, public data requests, throttling and
the system monitor (events grouped into issues, deployments, user reports).

Every emailed secret and every API key is stored only as a SHA-256 hash.
"""
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Sequence, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.common import JSONType, created_at, pk


class RevokedSession(Base):
    """A signed-out token (by its jti), kept until the token's own expiry."""
    __tablename__ = "revoked_sessions"
    jti: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str | None] = mapped_column(String(64))
    revoked_at: Mapped[datetime] = created_at()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"
    id: Mapped[str] = pk()
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = created_at()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class UserInvitation(Base):
    """One row per invited address. Re-inviting mints a fresh token; the link is shown once and never stored."""
    __tablename__ = "user_invitations"
    id: Mapped[str] = pk()
    email: Mapped[str] = mapped_column(String(200), unique=True)
    role: Mapped[str] = mapped_column(String(20), default="viewer")
    invited_by: Mapped[str | None] = mapped_column(String(64))
    subject: Mapped[str | None] = mapped_column(String(200))
    message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at()
    last_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    send_count: Mapped[int] = mapped_column(Integer, default=1)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    registered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ApiKey(Base):
    __tablename__ = "api_keys"
    id: Mapped[str] = pk()
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    prefix: Mapped[str] = mapped_column(String(24), index=True)
    label: Mapped[str] = mapped_column(String(200))
    organization: Mapped[str | None] = mapped_column(String(200))
    contact_email: Mapped[str | None] = mapped_column(String(200))
    rate_limit_per_hour: Mapped[int | None] = mapped_column(Integer)  # None = the configured default
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = created_at()
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class ApiKeyUsage(Base):
    """Requests per key per clock hour (fixed window)."""
    __tablename__ = "api_key_usage"
    key_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    hour: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, default=0)


class ThrottleHit(Base):
    """One hit against a public form's rate limit. The key (address or email) is stored only as a hash."""
    __tablename__ = "throttle_hits"
    __table_args__ = (Index("ix_throttle_bucket_key_at", "bucket", "key_hash", "at"),)
    id: Mapped[str] = pk()
    bucket: Mapped[str] = mapped_column(String(40))
    key_hash: Mapped[str] = mapped_column(String(64))
    at: Mapped[datetime] = created_at()


class DataRequest(Base):
    __tablename__ = "data_requests"
    __table_args__ = (
        Index("ix_data_requests_status_created", "status", "created_at"),
        CheckConstraint("status IN ('new','in_review','awaiting_clarification','in_progress','closed')",
                        name="ck_data_requests_status"),
        CheckConstraint("resolution IS NULL OR resolution IN ('fulfilled','already_available','unavailable',"
                        "'out_of_scope','withdrawn','duplicate','spam')", name="ck_data_requests_resolution"),
        CheckConstraint("priority IN ('low','normal','high','urgent')", name="ck_data_requests_priority"),
        # closing needs a resolution, and only a closed request has one
        CheckConstraint("(status = 'closed') = (resolution IS NOT NULL)", name="ck_data_requests_closed_has_resolution"),
    )
    id: Mapped[str] = pk()
    # Global sequence, so the reference REQ-{year}-{number:06d} is unique without a second counter per year.
    number: Mapped[int] = mapped_column(Integer, Sequence("data_request_number_seq"), unique=True)
    reference: Mapped[str] = mapped_column(String(24), unique=True)
    created_at: Mapped[datetime] = created_at()
    # requester
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(200), index=True)
    organization: Mapped[str | None] = mapped_column(String(200))
    role_title: Mapped[str | None] = mapped_column(String(200))
    country: Mapped[str | None] = mapped_column(String(3))  # where the requester is based (optional)
    contact_ok: Mapped[bool] = mapped_column(default=True)
    language: Mapped[str] = mapped_column(String(2), default="en")
    # what they want
    topic: Mapped[str | None] = mapped_column(String(80))  # a module id (M1..M9) or "other"
    indicator_ids: Mapped[list] = mapped_column(JSONType, default=list)
    country_codes: Mapped[list] = mapped_column(JSONType, default=list)  # empty = "did not say"
    spatial_scope: Mapped[str | None] = mapped_column(String(20))  # country|subnational|regional|continental
    time_period: Mapped[str | None] = mapped_column(String(120))
    period_start: Mapped[date | None] = mapped_column(Date)
    period_end: Mapped[date | None] = mapped_column(Date)
    format_preferred: Mapped[str | None] = mapped_column(String(20))
    description: Mapped[str] = mapped_column(Text)
    seen_on_platform: Mapped[str | None] = mapped_column(String(10))  # yes|no|not_sure
    seen_link: Mapped[str | None] = mapped_column(String(500))
    reason: Mapped[str | None] = mapped_column(Text)
    needed_by: Mapped[str | None] = mapped_column(String(20))  # ISO date or "no_deadline"
    # workflow (internal)
    status: Mapped[str] = mapped_column(String(30), default="new")
    resolution: Mapped[str | None] = mapped_column(String(30))
    assigned_to: Mapped[str | None] = mapped_column(String(200))
    priority: Mapped[str] = mapped_column(String(10), default="normal")
    target_date: Mapped[date | None] = mapped_column(Date)
    admin_note: Mapped[str | None] = mapped_column(Text)  # internal only, never emailed
    message_to_requester: Mapped[str | None] = mapped_column(Text)  # sent with the closing email
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DataRequestEvent(Base):
    """Append-only history of a data request. Rows are never updated or deleted."""
    __tablename__ = "data_request_events"
    id: Mapped[str] = pk()
    request_id: Mapped[str] = mapped_column(ForeignKey("data_requests.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = created_at()
    actor: Mapped[str] = mapped_column(String(200))  # admin email or "system"
    event_type: Mapped[str] = mapped_column(String(40))
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)


class FulfilRun(Base):
    """One "Collect" run for a data request. Persisted, so a restart cannot make a partial set look sendable."""
    __tablename__ = "fulfil_runs"
    id: Mapped[str] = pk()
    request_id: Mapped[str] = mapped_column(ForeignKey("data_requests.id", ondelete="CASCADE"), index=True)
    run_key: Mapped[str] = mapped_column(String(24))  # UTC timestamp to the microsecond; the folder name
    owner: Mapped[str] = mapped_column(String(80))  # web:<process token> | cli:<user>
    requested_by: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="running")  # running|succeeded|failed
    started_at: Mapped[datetime] = created_at()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)
    params: Mapped[dict] = mapped_column(JSONType, default=dict)
    files: Mapped[list] = mapped_column(JSONType, default=list)  # [{name, bytes, rows, indicator_id, ...}]
    withheld: Mapped[list] = mapped_column(JSONType, default=list)


class SystemIssue(Base):
    __tablename__ = "system_issues"
    id: Mapped[str] = pk()
    fingerprint: Mapped[str] = mapped_column(String(32), unique=True)
    title: Mapped[str] = mapped_column(String(300))
    source: Mapped[str] = mapped_column(String(20))  # backend|frontend|job
    route: Mapped[str | None] = mapped_column(String(300))
    exception_type: Mapped[str | None] = mapped_column(String(120))
    severity: Mapped[str] = mapped_column(String(10), default="low")  # low|medium|critical
    status: Mapped[str] = mapped_column(String(20), default="open")  # open|investigating|resolved|ignored|regression
    first_seen: Mapped[datetime] = created_at()
    last_seen: Mapped[datetime] = created_at()
    count: Mapped[int] = mapped_column(Integer, default=1)
    assignee: Mapped[str | None] = mapped_column(String(200))
    resolution_note: Mapped[str | None] = mapped_column(Text)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SystemEvent(Base):
    __tablename__ = "system_events"
    __table_args__ = (Index("ix_system_events_at", "at"), Index("ix_system_events_level_at", "level", "at"))
    id: Mapped[str] = pk()
    at: Mapped[datetime] = created_at()
    source: Mapped[str] = mapped_column(String(20))
    level: Mapped[str] = mapped_column(String(10))  # info|warning|error|critical
    message: Mapped[str] = mapped_column(Text)
    route: Mapped[str | None] = mapped_column(String(300))
    status_code: Mapped[int | None] = mapped_column(Integer)
    request_id: Mapped[str | None] = mapped_column(String(64), index=True)
    exception_type: Mapped[str | None] = mapped_column(String(120))
    stack: Mapped[str | None] = mapped_column(Text)
    release_sha: Mapped[str | None] = mapped_column(String(40))
    frontend_sha: Mapped[str | None] = mapped_column(String(40))
    issue_id: Mapped[str | None] = mapped_column(String(64), index=True)


class Deployment(Base):
    __tablename__ = "deployments"
    id: Mapped[str] = pk()
    sha: Mapped[str] = mapped_column(String(40), unique=True)
    environment: Mapped[str] = mapped_column(String(20))
    version: Mapped[str | None] = mapped_column(String(40))
    booted_at: Mapped[datetime] = created_at()


class UserReport(Base):
    __tablename__ = "user_reports"
    id: Mapped[str] = pk()
    created_at: Mapped[datetime] = created_at()
    kind: Mapped[str] = mapped_column(String(10))  # defect|feedback
    category: Mapped[str | None] = mapped_column(String(40))
    message: Mapped[str] = mapped_column(Text)
    page: Mapped[str | None] = mapped_column(String(500))
    email: Mapped[str | None] = mapped_column(String(200))
    user_id: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(10), default="new")  # new|reviewing|resolved
    issue_id: Mapped[str | None] = mapped_column(String(64))
    request_id: Mapped[str | None] = mapped_column(String(64))
