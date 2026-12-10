"""newest-first index on observations for the evidence explorer

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-10

Built CONCURRENTLY and IF NOT EXISTS: on a large table the index can be created ahead of a deploy
(same statement over a direct connection), so the migration at container start is then a no-op.
"""
from alembic import op


revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_obs_period_start_id "
                   "ON observations (period_start DESC, id)")


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_obs_period_start_id")
