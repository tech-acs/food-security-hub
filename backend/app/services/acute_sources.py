"""One distributor per country and period for CH/IPC figures, applied wherever they are read.

The Cadre Harmonisé countries come from the FSNWG file only (the IPC adapter skips them). The Central African Republic
is an IPC country present in both files: IPC's own file is used from its first period on, the FSNWG file only for
periods that ended before it. Totals of the two are never combined."""
from collections.abc import Sequence

from app.models import Observation

CH_DATASET = "fsnwg-cadre-harmonise"
IPC_DATASET = "ipc-hdx-afi"
ACUTE_INDICATORS = ("acute_fi_phase3plus", "acute_fi_population_analysed")


def one_distributor(rows: Sequence[Observation]) -> list[Observation]:
    """The rows of one country and acute indicator, in the same order, without a second distributor's copy."""
    first = min((o.period_start for o in rows if o.dataset_id == IPC_DATASET), default=None)
    if first is None:
        return list(rows)
    return [o for o in rows if o.dataset_id == IPC_DATASET or o.period_end < first]
