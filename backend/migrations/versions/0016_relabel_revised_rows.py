"""relabel provider revisions that kept an earlier adapter method version

Revision ID: 0016
Revises: 0015

Until 2026-12-18 the pipeline updated a revised observation's value but not its `method_version`. After an adapter
method upgrade, every row whose value changed therefore still named the earlier method. For UCDP (ucdp-ged 1.0.0
to 1.1.0) that matters: M1 shows nothing for a country while any of its rows names 1.0.0, so after the 2026-12-18
reload 32 member States, among them Nigeria, Sudan, DR Congo, Somalia and Ethiopia, still read "being reloaded".
The Cadre Harmonisé rows revised by adapter 1.1.0 carry the same wrong label (nothing reads it there).

The repair (`app.pipeline.runner.relabel_revised_rows`) gives such a row the method of the unrevised rows of the
release it points at. Values are not touched. Downgrade is a no-op: the earlier labels were wrong.
"""
from alembic import op
from sqlalchemy.orm import Session

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

DATASETS = ["ucdp-ged", "fsnwg-cadre-harmonise"]  # the only adapters past method 1.0.0 on 2026-12-18


def upgrade() -> None:
    from app.pipeline.runner import relabel_revised_rows
    s = Session(bind=op.get_bind())
    n = relabel_revised_rows(s, DATASETS)
    s.flush()
    print(f"0016: relabelled {n} revised observations")


def downgrade() -> None:
    pass
