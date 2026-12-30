"""Adapter contract. Adapters acquire and parse; the shared pipeline stores, validates and harmonizes."""
import io
from collections.abc import Callable, Collection, Iterator
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

from sqlalchemy.orm import Session


@dataclass
class Acquired:
    content: bytes
    source_url: str
    content_type: str | None
    release_label: str | None
    provider_modified_at: datetime | None
    license: str | None
    provider_metadata: dict = field(default_factory=dict)
    suffix: str = ""


@dataclass
class Issue:
    severity: str  # error | warning
    rule: str
    message: str
    row_ref: str | None = None
    payload: dict | None = None


@dataclass
class ParseResult:
    rows: Collection[dict]  # a list, or a sized view that reads the release again on each iteration
    issues: list[Issue]
    structural_error: str | None = None  # set => whole release quarantined
    total_rows: int = 0


class CsvRecords:
    """(line, record) pairs of a CSV release, read in chunks: one Python string per cell of a whole file does not
    fit the API host (WFP's rainfall file for Algeria, 270,000 rows, needed about 470 MB). Every value is a string,
    empty cells are "" and an HXL hashtag row after the header is dropped. Raises on an unreadable file."""

    def __init__(self, content: bytes, usecols: Callable[[str], bool] | None = None, chunksize: int = 10_000):
        self._content, self._usecols, self._chunksize = content, usecols, chunksize
        self.columns = list(self._read(nrows=0).columns)

    def _read(self, **kw):
        import pandas as pd  # imported where it is used, here and in the adapters: the API never needs it
        return pd.read_csv(io.BytesIO(self._content), dtype=str, keep_default_na=False, usecols=self._usecols, **kw)

    def __iter__(self) -> Iterator[tuple[int, dict]]:
        line = 2
        with self._read(chunksize=self._chunksize) as reader:
            for n, df in enumerate(reader):
                if n == 0 and len(df) and str(df.iloc[0, 0]).startswith("#"):
                    df = df.iloc[1:]
                for r in df.to_dict("records"):
                    yield line, r
                    line += 1


class Adapter(Protocol):
    """Optional: `harmonize_batch` (int), for an adapter whose `harmonize` can be called on consecutive parts of the
    release instead of on all its rows at once."""
    dataset_id: str
    method_version: str

    def acquire(self, scope: str) -> Acquired: ...

    def parse(self, content: bytes, scope: str) -> ParseResult: ...

    def harmonize(self, s: Session, rows: list[dict], scope: str, release, run) -> list[dict]:
        """Upsert reference entities and return observation dicts keyed by `record_key`."""
        ...


_REGISTRY: dict[str, type] = {}


def register(cls):
    _REGISTRY[cls.dataset_id] = cls
    return cls


def _load_all() -> None:
    from app.adapters import (c3s_seasonal, cadre_harmonise, chirps3, climate, comtrade, era5_land, fao_diem, faostat_fs,  # noqa: F401
                              faostat_qcl, fews_net, ilostat, iom_dtm, ipc_hdx, nmme, ucdp, unicef_unhcr, vhi, wb_rtfp,
                              wfp_hdx, worldbank, zone_rasters)


def get_adapter(dataset_id: str) -> Adapter:
    _load_all()
    if dataset_id not in _REGISTRY:
        raise KeyError(f"No adapter implemented for dataset '{dataset_id}'")
    return _REGISTRY[dataset_id]()


def implemented_adapters() -> list[str]:
    _load_all()
    return sorted(_REGISTRY)


def uses_africa_scope(dataset_id: str) -> bool:
    """True when one acquisition covers every member State (scope 'AFRICA') instead of one country."""
    _load_all()
    return getattr(_REGISTRY.get(dataset_id), "scope_kind", None) == "AFRICA"
