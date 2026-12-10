"""commodity coverage materialized view (market prices per commodity and country)

Revision ID: 0010
Revises: 0009
"""
from alembic import op

from app.services import coverage

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(coverage.COMMODITY_CREATE_SQL)
    op.execute(coverage.COMMODITY_INDEX_SQL)


def downgrade() -> None:
    op.execute(coverage.COMMODITY_DROP_SQL)
