"""Analytical product runs and their lineage to input observations."""
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.common import JSONType, created_at, pk


class ProductRun(Base):
    __tablename__ = "product_runs"
    id: Mapped[str] = pk()
    product_id: Mapped[str] = mapped_column(String(80), index=True)
    product_version: Mapped[str] = mapped_column(String(20))
    module_id: Mapped[str] = mapped_column(ForeignKey("modules.id"))
    params: Mapped[dict] = mapped_column(JSONType)
    params_hash: Mapped[str] = mapped_column(String(64), index=True)
    inputs_hash: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20))  # accepted|ineligible|stale|failed
    eligibility: Mapped[dict] = mapped_column(JSONType)  # {eligible, checks:[...], gaps:[...]}
    outputs: Mapped[dict | None] = mapped_column(JSONType)
    stale_reason: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = created_at()
    superseded_by: Mapped[str | None] = mapped_column(String(64))


class ProductRunInput(Base):
    __tablename__ = "product_run_inputs"
    id: Mapped[str] = pk()
    run_id: Mapped[str] = mapped_column(ForeignKey("product_runs.id"), index=True)
    observation_id: Mapped[str] = mapped_column(ForeignKey("observations.id"), index=True)
    role: Mapped[str] = mapped_column(String(40))  # e.g. current|reference|basket_item|resource
    value_used: Mapped[float | None] = mapped_column(Float)
    release_id: Mapped[str] = mapped_column(String(64))
    used_at: Mapped[datetime] = created_at()


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[str] = pk()
    at: Mapped[datetime] = created_at()
    actor_id: Mapped[str | None] = mapped_column(String(64))
    actor_role: Mapped[str | None] = mapped_column(String(20))
    action: Mapped[str] = mapped_column(String(80), index=True)
    entity_type: Mapped[str] = mapped_column(String(60))
    entity_id: Mapped[str | None] = mapped_column(String(64), index=True)
    detail: Mapped[dict | None] = mapped_column(JSONType)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = pk()
    email: Mapped[str] = mapped_column(String(200), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(300))
    role: Mapped[str] = mapped_column(String(20))
    country_scope: Mapped[list | None] = mapped_column(JSONType)  # None = all countries
    can_access_restricted: Mapped[bool] = mapped_column(default=False)
    # pending (registered, awaiting email confirmation and/or approval) | active | disabled.
    # The old boolean `is_active` column stays in the database (unmapped) until a later migration drops it.
    status: Mapped[str] = mapped_column(String(20), default="active", index=True)
    organization: Mapped[str | None] = mapped_column(String(200))
    country: Mapped[str | None] = mapped_column(String(3))  # where the person is based; optional, never inferred
    gender: Mapped[str | None] = mapped_column(String(20))  # optional, self-stated, never inferred
    language: Mapped[str] = mapped_column(String(2), default="en")  # for the emails this person receives
    created_at: Mapped[datetime] = created_at()
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Tokens issued before this instant are rejected (password change/reset ends every session).
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    must_change_password: Mapped[bool] = mapped_column(default=False)
    # Every token carries `sv`; bumping this ends every session (status change, reset, "sign out everywhere").
    session_version: Mapped[int] = mapped_column(Integer, default=1)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    email_verification_token_hash: Mapped[str | None] = mapped_column(String(64))
    email_verification_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def is_active(self) -> bool:
        return self.status == "active"

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


class LoginAttempt(Base):
    """One sign-in attempt, for rate limiting. The email is stored only as a SHA-256 hash."""
    __tablename__ = "login_attempts"
    id: Mapped[str] = pk()
    at: Mapped[datetime] = created_at()
    email_hash: Mapped[str] = mapped_column(String(64))
    ip: Mapped[str | None] = mapped_column(String(64))
    succeeded: Mapped[bool] = mapped_column(default=False)

    __table_args__ = (Index("ix_login_attempts_email_at", "email_hash", "at"),
                      Index("ix_login_attempts_ip_at", "ip", "at"))
