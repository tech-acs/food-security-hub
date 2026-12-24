"""Source registry, releases (immutable snapshots), ingestion runs and quarantine."""
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.common import JSONType, created_at, pk


class SourceFamily(Base):
    """One of the 12 reviewed platform families (P01-P12) or nine additional source groups (A01-A09)."""

    __tablename__ = "source_families"
    id: Mapped[str] = mapped_column(String(8), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    group: Mapped[str] = mapped_column(String(20))  # reviewed | additional
    entry_url: Mapped[str | None] = mapped_column(String(400))
    modules: Mapped[list] = mapped_column(JSONType, default=list)
    role: Mapped[str] = mapped_column(Text)
    priority: Mapped[str | None] = mapped_column(Text)


class Dataset(Base):
    """A concrete dataset with its own adapter state. A family is never 'operational'; datasets are."""

    __tablename__ = "datasets"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    family_id: Mapped[str] = mapped_column(ForeignKey("source_families.id"), index=True)
    name: Mapped[str] = mapped_column(String(240))
    description: Mapped[str | None] = mapped_column(Text)
    original_provider: Mapped[str] = mapped_column(String(240))
    distributing_platform: Mapped[str] = mapped_column(String(240))
    docs_url: Mapped[str | None] = mapped_column(String(400))
    modules: Mapped[list] = mapped_column(JSONType, default=list)
    adapter_status: Mapped[str] = mapped_column(String(20), default="planned")
    access_mode: Mapped[str] = mapped_column(String(40), default="not_yet_determined")
    auth_required: Mapped[bool] = mapped_column(Boolean, default=False)
    auth_note: Mapped[str | None] = mapped_column(Text)
    license: Mapped[str | None] = mapped_column(String(200))
    redistribution: Mapped[str] = mapped_column(String(40), default="unknown")  # allowed|attribution|restricted|unknown
    restricted: Mapped[bool] = mapped_column(Boolean, default=False)
    cadence: Mapped[str | None] = mapped_column(String(80))
    expected_cadence_days: Mapped[int | None] = mapped_column(Integer)
    blocked_reason: Mapped[str | None] = mapped_column(Text)
    next_step: Mapped[str | None] = mapped_column(Text)
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verification_evidence: Mapped[str | None] = mapped_column(Text)


class SourceRelease(Base):
    """An immutable, checksummed snapshot of what a provider published."""

    __tablename__ = "source_releases"
    __table_args__ = (UniqueConstraint("dataset_id", "scope", "checksum_sha256"),)
    id: Mapped[str] = pk()
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id"), index=True)
    scope: Mapped[str] = mapped_column(String(80))  # e.g. ISO3 or 'global'
    release_label: Mapped[str | None] = mapped_column(String(200))
    provider_modified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retrieved_at: Mapped[datetime] = created_at()
    source_url: Mapped[str] = mapped_column(String(800))
    checksum_sha256: Mapped[str] = mapped_column(String(64))
    byte_size: Mapped[int] = mapped_column(BigInteger)
    object_key: Mapped[str] = mapped_column(String(400))
    content_type: Mapped[str | None] = mapped_column(String(120))
    license: Mapped[str | None] = mapped_column(String(200))
    provider_metadata: Mapped[dict | None] = mapped_column(JSONType)
    status: Mapped[str] = mapped_column(String(20), default="received")  # received|accepted|quarantined|rejected
    row_count: Mapped[int | None] = mapped_column(Integer)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class IngestionRun(Base):
    __tablename__ = "ingestion_runs"
    id: Mapped[str] = pk()
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id"), index=True)
    scope: Mapped[str] = mapped_column(String(80))
    trigger: Mapped[str] = mapped_column(String(40), default="manual")
    started_at: Mapped[datetime] = created_at()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="running")  # running|succeeded|no_change|quarantined|failed
    release_id: Mapped[str | None] = mapped_column(ForeignKey("source_releases.id"))
    stats: Mapped[dict] = mapped_column(JSONType, default=dict)
    error: Mapped[str | None] = mapped_column(Text)
    next_step: Mapped[str | None] = mapped_column(Text)
    log: Mapped[list] = mapped_column(JSONType, default=list)


class QuarantineItem(Base):
    __tablename__ = "quarantine_items"
    id: Mapped[str] = pk()
    run_id: Mapped[str] = mapped_column(ForeignKey("ingestion_runs.id"), index=True)
    release_id: Mapped[str | None] = mapped_column(ForeignKey("source_releases.id"))
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id"))
    severity: Mapped[str] = mapped_column(String(10))  # error|warning
    rule: Mapped[str] = mapped_column(String(80))
    message: Mapped[str] = mapped_column(Text)
    row_ref: Mapped[str | None] = mapped_column(String(80))
    payload: Mapped[dict | None] = mapped_column(JSONType)
    status: Mapped[str] = mapped_column(String(20), default="open")
    resolved_by: Mapped[str | None] = mapped_column(String(64))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at()


class SourceNoticeReview(Base):
    """A reviewer's decision on one entry of the source-notice register (app.registry.source_notices), tied to the
    entry's content by its fingerprint. Decisions are appended, never edited; the newest one applies."""
    __tablename__ = "source_notice_reviews"
    __table_args__ = (CheckConstraint("decision in ('approved', 'withdrawn')",
                                      name="ck_source_notice_reviews_decision"),)
    id: Mapped[str] = pk()
    notice_id: Mapped[str] = mapped_column(String(80), index=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    decision: Mapped[str] = mapped_column(String(20))
    note: Mapped[str | None] = mapped_column(Text)
    reviewer_id: Mapped[str] = mapped_column(String(64))
    decided_at: Mapped[datetime] = created_at()
