"""reviews of source notices (published releases the Hub does not hold as data)

Revision ID: 0017
Revises: 0016
"""
import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "source_notice_reviews",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("notice_id", sa.String(80), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("decision", sa.String(20), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("reviewer_id", sa.String(64), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("decision in ('approved', 'withdrawn')", name="ck_source_notice_reviews_decision"),
    )
    op.create_index("ix_source_notice_reviews_notice_id", "source_notice_reviews", ["notice_id"])


def downgrade() -> None:
    op.drop_table("source_notice_reviews")
