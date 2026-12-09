"""observation coverage materialized view

Revision ID: 0003
Revises: 0002
"""
from alembic import op

from app.services import coverage

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(coverage.CREATE_SQL)
    op.execute(coverage.INDEX_SQL)


def downgrade() -> None:
    op.execute(coverage.DROP_SQL)
