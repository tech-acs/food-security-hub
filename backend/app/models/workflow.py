"""Policy workflow: decision question -> evidence pack -> brief -> review -> publication -> decision/action."""
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.common import JSONType, created_at, pk


class DecisionQuestion(Base):
    __tablename__ = "decision_questions"
    id: Mapped[str] = pk()
    question: Mapped[str] = mapped_column(Text)
    workflow: Mapped[str] = mapped_column(String(40))  # price_affordability | supply_import_risk | other
    owner_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    owner_institution: Mapped[str | None] = mapped_column(String(200))
    deadline: Mapped[date | None] = mapped_column(Date)
    geography: Mapped[dict] = mapped_column(JSONType)  # {iso3:[...]} or {rec:...}
    period: Mapped[dict] = mapped_column(JSONType)
    evidence_requirements: Mapped[list] = mapped_column(JSONType, default=list)
    status: Mapped[str] = mapped_column(String(20), default="open")
    created_at: Mapped[datetime] = created_at()


class EvidencePack(Base):
    """A fixed, versioned snapshot of evidence and product runs. Content never changes after freezing."""

    __tablename__ = "evidence_packs"
    __table_args__ = (UniqueConstraint("pack_key", "version"),)
    id: Mapped[str] = pk()
    pack_key: Mapped[str] = mapped_column(String(64), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    question_id: Mapped[str | None] = mapped_column(ForeignKey("decision_questions.id"))
    title: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(20), default="open")  # open|frozen
    product_run_ids: Mapped[list] = mapped_column(JSONType, default=list)
    snapshot: Mapped[dict | None] = mapped_column(JSONType)  # frozen copy of values, sources and eligibility
    snapshot_hash: Mapped[str | None] = mapped_column(String(64))
    restricted: Mapped[bool] = mapped_column(default=False)
    created_by: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = created_at()
    frozen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Brief(Base):
    __tablename__ = "briefs"
    id: Mapped[str] = pk()
    question_id: Mapped[str | None] = mapped_column(ForeignKey("decision_questions.id"))
    workflow: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(300))
    audience: Mapped[str | None] = mapped_column(String(200))
    geography: Mapped[dict] = mapped_column(JSONType)
    period: Mapped[dict] = mapped_column(JSONType)
    state: Mapped[str] = mapped_column(String(30), default="draft")
    current_version: Mapped[int] = mapped_column(Integer, default=1)
    published_version: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class BriefVersion(Base):
    __tablename__ = "brief_versions"
    __table_args__ = (UniqueConstraint("brief_id", "version"),)
    id: Mapped[str] = pk()
    brief_id: Mapped[str] = mapped_column(ForeignKey("briefs.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    evidence_pack_id: Mapped[str] = mapped_column(ForeignKey("evidence_packs.id"))
    sections: Mapped[list] = mapped_column(JSONType)  # [{key, heading, body, claim_ids}]
    claims: Mapped[list] = mapped_column(JSONType)  # [{id, text, value, unit, refs:[...], kind}]
    assumptions: Mapped[list] = mapped_column(JSONType, default=list)
    figures: Mapped[list] = mapped_column(JSONType, default=list)
    content_hash: Mapped[str] = mapped_column(String(64))
    generation: Mapped[dict | None] = mapped_column(JSONType)  # AI provenance or 'deterministic template'
    claim_check: Mapped[dict | None] = mapped_column(JSONType)
    created_by: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = created_at()
    note: Mapped[str | None] = mapped_column(Text)


class ReviewItem(Base):
    """A human clearance item. Automated validation writes to `automated_checks`, never to `status`."""

    __tablename__ = "review_items"
    id: Mapped[str] = pk()
    brief_id: Mapped[str] = mapped_column(ForeignKey("briefs.id"), index=True)
    brief_version: Mapped[int] = mapped_column(Integer)
    content_hash: Mapped[str] = mapped_column(String(64))
    stage: Mapped[str] = mapped_column(String(20))  # technical|statistical|policy
    target: Mapped[str] = mapped_column(String(80))  # section key, claim id or 'whole'
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|approved|changes_requested|invalidated
    reviewer_id: Mapped[str | None] = mapped_column(String(64))
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at()


class ReviewComment(Base):
    __tablename__ = "review_comments"
    id: Mapped[str] = pk()
    review_item_id: Mapped[str] = mapped_column(ForeignKey("review_items.id"), index=True)
    author_id: Mapped[str] = mapped_column(String(64))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at()


class Publication(Base):
    __tablename__ = "publications"
    __table_args__ = (UniqueConstraint("brief_id", "brief_version"),)
    id: Mapped[str] = pk()
    brief_id: Mapped[str] = mapped_column(ForeignKey("briefs.id"), index=True)
    brief_version: Mapped[int] = mapped_column(Integer)
    evidence_pack_id: Mapped[str] = mapped_column(ForeignKey("evidence_packs.id"))
    content_hash: Mapped[str] = mapped_column(String(64))
    published_by: Mapped[str] = mapped_column(String(64))
    published_at: Mapped[datetime] = created_at()
    kind: Mapped[str] = mapped_column(String(20), default="original")  # original|correction|supersession
    supersedes_id: Mapped[str | None] = mapped_column(String(64))
    note: Mapped[str | None] = mapped_column(Text)
    artifacts: Mapped[dict] = mapped_column(JSONType, default=dict)  # format -> object key + checksum


class DecisionRecord(Base):
    __tablename__ = "decision_records"
    id: Mapped[str] = pk()
    question_id: Mapped[str | None] = mapped_column(ForeignKey("decision_questions.id"))
    publication_id: Mapped[str | None] = mapped_column(ForeignKey("publications.id"))
    decided_by_institution: Mapped[str] = mapped_column(String(200))
    decision_date: Mapped[date] = mapped_column(Date)
    summary: Mapped[str] = mapped_column(Text)
    recorded_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = created_at()


class ActionItem(Base):
    __tablename__ = "action_items"
    id: Mapped[str] = pk()
    decision_id: Mapped[str] = mapped_column(ForeignKey("decision_records.id"), index=True)
    description: Mapped[str] = mapped_column(Text)
    responsible_institution: Mapped[str] = mapped_column(String(200))
    responsible_person: Mapped[str | None] = mapped_column(String(200))
    deadline: Mapped[date | None] = mapped_column(Date)
    follow_up_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="planned")  # planned|in_progress|done|blocked|cancelled
    supporting_evidence: Mapped[list] = mapped_column(JSONType, default=list)
    history: Mapped[list] = mapped_column(JSONType, default=list)
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
