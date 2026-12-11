"""filtered newest-first listing indexes; quality-flag summary view

Revision ID: 0014
Revises: 0013

The evidence explorer filtered by one dataset took ~30 s in production: ordering by period_start walked the
newest-first index past millions of newer rows from other sources. Composite (filter, period_start DESC, id)
indexes make the first page and every keyset page an index range scan.

`observation_flags` summarises the quality flags carried by available records so profiles, cards and exports can
repeat provisional-basis warnings without reading observations.
"""
from alembic import op

from app.services import coverage

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

INDEXES = (("ix_obs_dataset_period", "dataset_id"), ("ix_obs_indicator_period", "indicator_id"),
           ("ix_obs_iso3_period", "iso3"))


def upgrade() -> None:
    for name, col in INDEXES:
        op.execute(f"CREATE INDEX IF NOT EXISTS {name} ON observations ({col}, period_start DESC, id)")
    op.execute(coverage.FLAGS_CREATE_SQL)
    op.execute(coverage.FLAGS_INDEX_SQL)


def downgrade() -> None:
    op.execute(coverage.FLAGS_DROP_SQL)
    for name, _ in INDEXES:
        op.execute(f"DROP INDEX IF EXISTS {name}")
