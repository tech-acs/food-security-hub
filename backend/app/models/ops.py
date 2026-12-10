"""Operational job history: scheduled and manual runs of refresh, watch, metrics, backup and restore-test jobs."""
from datetime import datetime

from sqlalchemy import DateTime, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.common import JSONType, created_at, pk


class JobRun(Base):
    __tablename__ = "job_runs"
    __table_args__ = (Index("ix_job_runs_job_started", "job", "started_at"),)
    id: Mapped[str] = pk()
    job: Mapped[str] = mapped_column(String(80))  # e.g. refresh:wfp-hdx-food-prices, watch, metrics, backup
    trigger: Mapped[str] = mapped_column(String(20), default="schedule")  # schedule|manual|cli
    # requested -> running -> succeeded|partial|failed; requested rows are picked up by the scheduler
    status: Mapped[str] = mapped_column(String(20), default="running")
    requested_by: Mapped[str | None] = mapped_column(String(64))
    started_at: Mapped[datetime] = created_at()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    detail: Mapped[dict] = mapped_column(JSONType, default=dict)
    error: Mapped[str | None] = mapped_column(Text)
    log_tail: Mapped[str | None] = mapped_column(Text)
