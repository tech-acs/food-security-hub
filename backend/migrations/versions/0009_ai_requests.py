"""ai requests

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-10 14:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('ai_requests',
    sa.Column('id', sa.String(length=64), nullable=False),
    sa.Column('task', sa.String(length=20), nullable=False),
    sa.Column('target_locale', sa.String(length=8), nullable=True),
    sa.Column('brief_id', sa.String(length=64), nullable=False),
    sa.Column('brief_version', sa.Integer(), nullable=False),
    sa.Column('evidence_pack_id', sa.String(length=64), nullable=False),
    sa.Column('evidence_pack_hash', sa.String(length=64), nullable=True),
    sa.Column('provider', sa.String(length=40), nullable=False),
    sa.Column('model', sa.String(length=80), nullable=False),
    sa.Column('served_model', sa.String(length=80), nullable=True),
    sa.Column('prompt_version', sa.String(length=40), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('input_tokens', sa.Integer(), nullable=False),
    sa.Column('output_tokens', sa.Integer(), nullable=False),
    sa.Column('cost_usd', sa.Float(), nullable=False),
    sa.Column('duration_ms', sa.Integer(), nullable=True),
    sa.Column('provider_request_id', sa.String(length=120), nullable=True),
    sa.Column('output', sa.JSON(), nullable=True),
    sa.Column('claim_check', sa.JSON(), nullable=True),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('created_by', sa.String(length=64), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('applied_version', sa.Integer(), nullable=True),
    sa.Column('applied_by', sa.String(length=64), nullable=True),
    sa.Column('applied_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['brief_id'], ['briefs.id'], ),
    sa.ForeignKeyConstraint(['evidence_pack_id'], ['evidence_packs.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_ai_requests_brief', 'ai_requests', ['brief_id', 'created_at'], unique=False)
    op.create_index('ix_ai_requests_created', 'ai_requests', ['created_at'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_ai_requests_created', table_name='ai_requests')
    op.drop_index('ix_ai_requests_brief', table_name='ai_requests')
    op.drop_table('ai_requests')
