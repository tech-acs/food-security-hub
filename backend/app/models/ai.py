"""AI assistance log: every external model call made from a brief, with its evidence pack, usage and checks."""
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.common import JSONType, created_at, pk


class AIRequest(Base):
    __tablename__ = "ai_requests"
    __table_args__ = (Index("ix_ai_requests_brief", "brief_id", "created_at"),
                      Index("ix_ai_requests_created", "created_at"))
    id: Mapped[str] = pk()
    task: Mapped[str] = mapped_column(String(20))  # draft|explain|translate|questions
    target_locale: Mapped[str | None] = mapped_column(String(8))
    brief_id: Mapped[str] = mapped_column(ForeignKey("briefs.id"))
    brief_version: Mapped[int] = mapped_column(Integer)
    evidence_pack_id: Mapped[str] = mapped_column(ForeignKey("evidence_packs.id"))
    evidence_pack_hash: Mapped[str | None] = mapped_column(String(64))
    provider: Mapped[str] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(80))  # requested model
    served_model: Mapped[str | None] = mapped_column(String(80))  # differs when a server-side fallback answered
    prompt_version: Mapped[str] = mapped_column(String(40))
    # succeeded (output passed or failed the checks: see claim_check) | refused | failed | blocked
    status: Mapped[str] = mapped_column(String(20))
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)  # estimate from the configured prices
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    provider_request_id: Mapped[str | None] = mapped_column(String(120))
    output: Mapped[dict | None] = mapped_column(JSONType)
    claim_check: Mapped[dict | None] = mapped_column(JSONType)
    error: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = created_at()
    applied_version: Mapped[int | None] = mapped_column(Integer)  # brief version created when a person applied it
    applied_by: Mapped[str | None] = mapped_column(String(64))
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
