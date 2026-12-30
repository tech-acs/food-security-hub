"""Policy workflow: decision question -> evidence pack -> brief -> review -> publication -> decision/action."""
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.common import JSONType, created_at, pk


class DecisionQuestion(Base):
    __tablename__ = "decision_questions"
    id: Mapped[str] = pk()
    question: Mapped[str] = mapped_column(Text)
    workflow: Mapped[str] = mapped_column(String(40))  # price_affordability | supply_import_risk | food_security_situation | other
    owner_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    owner_institution: Mapped[str | None] = mapped_column(String(200))
    deadline: Mapped[date | None] = mapped_column(Date)
    geography: Mapped[dict] = mapped_column(JSONType)  # {iso3:[...]} or {rec:...}
    period: Mapped[dict] = mapped_column(JSONType)
    evidence_requirements: Mapped[list] = mapped_column(JSONType, default=list)
    status: Mapped[str] = mapped_column(String(20), default="open")  # open|answered|closed
    history: Mapped[list] = mapped_column(JSONType, default=list)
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
    # draft | in_review | changes_requested | approved | published | superseded | corrected (see services/review.py)
    state: Mapped[str] = mapped_column(String(30), default="draft")
    current_version: Mapped[int] = mapped_column(Integer, default=1)
    published_version: Mapped[int | None] = mapped_column(Integer)
    review_stages: Mapped[list] = mapped_column(JSONType, default=lambda: ["technical"])
    superseded_by_id: Mapped[str | None] = mapped_column(String(64))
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
    # M1 policy briefs (services/policy_brief.py): the framed decision with its evidence plan, and the numbered
    # recommendations. Null for a brief that was not framed.
    decision: Mapped[dict | None] = mapped_column(JSONType)
    recommendations: Mapped[list | None] = mapped_column(JSONType)
    edit_kind: Mapped[str] = mapped_column(String(20), default="generated")  # generated|manual_edit|redraft|ai_draft|judgment|framing|ai_fix
    parent_version: Mapped[int | None] = mapped_column(Integer)
    changed_sections: Mapped[list] = mapped_column(JSONType, default=list)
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
    # approval carried from an identical section of the previous version (never from an automated check)
    carried_forward_from: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = created_at()


class BriefSignoff(Base):
    """The author's confirmation of every section of one exact content (its hash), with the check report they saw."""

    __tablename__ = "brief_signoffs"
    id: Mapped[str] = pk()
    brief_id: Mapped[str] = mapped_column(ForeignKey("briefs.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    content_hash: Mapped[str] = mapped_column(String(64))
    signed_by: Mapped[str] = mapped_column(String(64))
    sections: Mapped[list] = mapped_column(JSONType)
    checks: Mapped[list] = mapped_column(JSONType)
    signed_at: Mapped[datetime] = created_at()


class BriefClearance(Base):
    """One reviewer's checklist answers and verdict on each evidence product for one exact content. `authorized` is the
    separate release authorization."""

    __tablename__ = "brief_clearances"
    __table_args__ = (UniqueConstraint("brief_id", "content_hash", "reviewer_id", name="uq_brief_clearances_reviewer"),)
    id: Mapped[str] = pk()
    brief_id: Mapped[str] = mapped_column(ForeignKey("briefs.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    content_hash: Mapped[str] = mapped_column(String(64))
    reviewer_id: Mapped[str] = mapped_column(String(64))
    checklist_version: Mapped[str] = mapped_column(String(40))
    checklist_fingerprint: Mapped[str] = mapped_column(String(64))
    answers: Mapped[dict] = mapped_column(JSONType, default=dict)
    suitability: Mapped[dict] = mapped_column(JSONType, default=dict)
    note: Mapped[str | None] = mapped_column(Text)
    authorized: Mapped[bool] = mapped_column(default=False)
    updated_at: Mapped[datetime] = created_at()


class ReviewAssignment(Base):
    """Who is expected to clear one stage of a brief. Advisory: it routes work to a reviewer's queue but never
    grants or limits the right to respond (the review rules in services/review.py still decide that)."""

    __tablename__ = "review_assignments"
    __table_args__ = (UniqueConstraint("brief_id", "stage", name="uq_review_assignment_stage"),
                      Index("ix_review_assignments_reviewer", "reviewer_id"))
    id: Mapped[str] = pk()
    brief_id: Mapped[str] = mapped_column(ForeignKey("briefs.id"))
    stage: Mapped[str] = mapped_column(String(20))  # technical|statistical|policy
    reviewer_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    assigned_by: Mapped[str | None] = mapped_column(String(64))
    assigned_at: Mapped[datetime] = created_at()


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
    kind: Mapped[str] = mapped_column(String(20), default="original")  # original|correction|update
    status: Mapped[str] = mapped_column(String(20), default="current")  # current|corrected|superseded|withdrawn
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
    status: Mapped[str] = mapped_column(String(20), default="recorded")  # recorded|revised|rescinded
    history: Mapped[list] = mapped_column(JSONType, default=list)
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


class VerificationRequest(Base):
    """A request to a data owner (e.g. a national statistical office) to verify values used in a brief.
    The Hub records the request and response; it never sends external communications by itself."""

    __tablename__ = "verification_requests"
    id: Mapped[str] = pk()
    brief_id: Mapped[str | None] = mapped_column(ForeignKey("briefs.id"), index=True)
    claim_ids: Mapped[list] = mapped_column(JSONType, default=list)
    observation_ids: Mapped[list] = mapped_column(JSONType, default=list)
    addressed_to: Mapped[str] = mapped_column(String(200))  # institution
    contact: Mapped[str | None] = mapped_column(String(200))
    question: Mapped[str] = mapped_column(Text)
    blocking: Mapped[bool] = mapped_column(default=True)  # an open blocking request prevents publication
    due_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="open")  # open|confirmed|disputed|withdrawn
    response: Mapped[str | None] = mapped_column(Text)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    history: Mapped[list] = mapped_column(JSONType, default=list)
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = created_at()


class WatchAlert(Base):
    """An analyst-review prompt produced by a documented watch rule (M7). Never a published alert by itself.

    One row per rule version x geography x commodity x period (`alert_key`); re-evaluation updates the values
    and keeps the analyst's review status and history."""

    __tablename__ = "watch_alerts"
    id: Mapped[str] = pk()
    alert_key: Mapped[str] = mapped_column(String(64), unique=True)
    rule_id: Mapped[str] = mapped_column(String(40), index=True)
    rule_version: Mapped[str] = mapped_column(String(20))
    rule_status: Mapped[str] = mapped_column(String(20))  # experimental | evaluated
    module_id: Mapped[str] = mapped_column(String(4))
    iso3: Mapped[str] = mapped_column(String(3), index=True)
    geography_label: Mapped[str | None] = mapped_column(Text)
    commodity_id: Mapped[str | None] = mapped_column(String(64))
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    severity: Mapped[str] = mapped_column(String(20), default="watch")  # watch | warning (rule-defined bands)
    summary: Mapped[str] = mapped_column(Text)
    values: Mapped[dict] = mapped_column(JSONType, default=dict)
    evidence: Mapped[dict] = mapped_column(JSONType, default=dict)  # observation_ids, run_ids, sources
    trigger_mode: Mapped[str] = mapped_column(String(20), default="analyst_review")
    automated_trigger_allowed: Mapped[bool] = mapped_column(default=False)
    status: Mapped[str] = mapped_column(String(20), default="open")  # open|dismissed|escalated|resolved
    review_note: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[str | None] = mapped_column(String(64))
    linked_question_id: Mapped[str | None] = mapped_column(String(64))
    history: Mapped[list] = mapped_column(JSONType, default=list)
    first_seen_at: Mapped[datetime] = created_at()
    last_evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
