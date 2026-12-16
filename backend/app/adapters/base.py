"""Adapter contract. Adapters acquire and parse; the shared pipeline stores, validates and harmonizes."""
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
    rows: list[dict]
    issues: list[Issue]
    structural_error: str | None = None  # set => whole release quarantined
    total_rows: int = 0


class Adapter(Protocol):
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
    from app.adapters import (cadre_harmonise, chirps3, climate, comtrade, era5_land, faostat_fs,  # noqa: F401
                              faostat_qcl, ilostat, iom_dtm, ucdp, unicef_unhcr, wfp_hdx, worldbank)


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
