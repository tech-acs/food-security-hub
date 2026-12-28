"""commodity records summary view (every indicator, per commodity, country and market)

Revision ID: 0018
Revises: 0017

`/api/v1/commodities` counted the whole observations table on each call (about 27 s in production).
"""
from alembic import op

from app.services import coverage

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(coverage.RECORDS_CREATE_SQL)
    op.execute(coverage.RECORDS_INDEX_SQL)


def downgrade() -> None:
    op.execute(coverage.RECORDS_DROP_SQL)
