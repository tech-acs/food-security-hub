"""Adapter contract. Adapters acquire and parse; the shared pipeline stores, validates and harmonizes."""
import csv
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
    """(line, record) pairs of a CSV release, read row by row: one Python string per cell of a whole file does not
    fit the API host (WFP's rainfall file for Algeria, 270,000 rows, needed about 470 MB). Every value is a string,
    empty and absent cells are "", blank lines are skipped and an HXL hashtag row after the header is dropped.
    Raises ValueError on an unreadable file: cut off inside a quoted cell, not UTF-8, or with more cells in a row than
    in the header (unless `usecols` picks the columns). Read with the standard library: pandas alone costs a job
    process tens of MB beside the API."""

    def __init__(self, content: bytes, usecols: Callable[[str], bool] | None = None):
        self._content, self._check_width = content, usecols is None
        try:
            header = next(self._rows(), None)
        except csv.Error as e:
            raise ValueError(f"line 1: {e}") from e
        if not header:
            raise ValueError("No columns to parse from file")
        self._width = len(header)
        first: dict[str, int] = {}
        for i, name in enumerate(header):
            if usecols is None or usecols(name):
                first.setdefault(name, i)
        self.columns, self._at = list(first), list(first.values())

    def _rows(self) -> Iterator[list[str]]:
        # utf-8-sig: a byte order mark is not part of the first column's name
        text = io.TextIOWrapper(io.BytesIO(self._content), encoding="utf-8-sig", newline="")
        return (r for r in csv.reader(text, strict=True) if r and (len(r) > 1 or r[0].strip()))

    def __iter__(self) -> Iterator[tuple[int, dict]]:
        rows, width, line = self._rows(), self._width, 2
        try:
            next(rows)
            for n, r in enumerate(rows):
                if len(r) < width:
                    r += [""] * (width - len(r))
                elif len(r) > width and self._check_width:
                    raise ValueError(f"line {line}: {len(r)} cells, the header has {width}")
                if n == 0 and self._at and r[self._at[0]].startswith("#"):
                    continue
                yield line, {name: r[i] for name, i in zip(self.columns, self._at)}
                line += 1
        except csv.Error as e:
            raise ValueError(f"line {line}: {e}") from e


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
                              faostat_qcl, fews_net, ilostat, iom_dtm, ipc_hdx, nmme, ucdp, unicef_feeding, unicef_unhcr, vhi,
                              wb_rtfp, wfp_hdx, worldbank, zone_rasters)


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
