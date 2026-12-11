"""review assignments (who is expected to clear each stage of a brief)

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-11 16:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0013'
down_revision = '0012'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('review_assignments',
    sa.Column('id', sa.String(length=64), nullable=False),
    sa.Column('brief_id', sa.String(length=64), nullable=False),
    sa.Column('stage', sa.String(length=20), nullable=False),
    sa.Column('reviewer_id', sa.String(length=64), nullable=False),
    sa.Column('assigned_by', sa.String(length=64), nullable=True),
    sa.Column('assigned_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['brief_id'], ['briefs.id']),
    sa.ForeignKeyConstraint(['reviewer_id'], ['users.id']),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('brief_id', 'stage', name='uq_review_assignment_stage')
    )
    op.create_index('ix_review_assignments_reviewer', 'review_assignments', ['reviewer_id'])


def downgrade() -> None:
    op.drop_index('ix_review_assignments_reviewer', table_name='review_assignments')
    op.drop_table('review_assignments')
