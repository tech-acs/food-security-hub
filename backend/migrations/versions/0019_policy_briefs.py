"""M1 policy briefs: decision and recommendations on a brief version, author sign-offs and reviewer clearances

Revision ID: 0019
Revises: 0018
"""
import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("brief_versions", sa.Column("decision", sa.JSON(), nullable=True))
    op.add_column("brief_versions", sa.Column("recommendations", sa.JSON(), nullable=True))
    op.create_table(
        "brief_signoffs",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("brief_id", sa.String(64), sa.ForeignKey("briefs.id"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("signed_by", sa.String(64), nullable=False),
        sa.Column("sections", sa.JSON(), nullable=False),
        sa.Column("checks", sa.JSON(), nullable=False),
        sa.Column("signed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_brief_signoffs_brief_id", "brief_signoffs", ["brief_id"])
    op.create_table(
        "brief_clearances",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("brief_id", sa.String(64), sa.ForeignKey("briefs.id"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("reviewer_id", sa.String(64), nullable=False),
        sa.Column("checklist_version", sa.String(40), nullable=False),
        sa.Column("checklist_fingerprint", sa.String(64), nullable=False),
        sa.Column("answers", sa.JSON(), nullable=False),
        sa.Column("suitability", sa.JSON(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("authorized", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("brief_id", "content_hash", "reviewer_id", name="uq_brief_clearances_reviewer"),
    )
    op.create_index("ix_brief_clearances_brief_id", "brief_clearances", ["brief_id"])


def downgrade() -> None:
    op.drop_table("brief_clearances")
    op.drop_table("brief_signoffs")
    op.drop_column("brief_versions", "recommendations")
    op.drop_column("brief_versions", "decision")
