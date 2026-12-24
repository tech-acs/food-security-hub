"""Shared ingestion pipeline:

registry -> authorized acquisition -> immutable snapshot -> automated validation -> harmonization
-> idempotent upsert with revision history -> dependent-product invalidation.

Guarantees
- Re-running with an identical provider file is a no-op (`no_change`), so retries never duplicate observations.
- Any failure leaves previously accepted observations untouched; the run records an actionable next step.
- Structural/schema problems or an excessive row-error ratio quarantine the release instead of loading it.
- Provider-side value changes are recorded as ObservationRevision rows; product runs using the old value are
  marked `stale` so they are recalculated or reviewed. Frozen evidence packs and publications never change.
"""
import logging
import traceback
from collections.abc import Iterable
from datetime import UTC, datetime
from itertools import batched

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.adapters import comtrade, faostat_qcl, wfp_hdx  # noqa: F401  (registers adapters)
from app.adapters.base import get_adapter
from app.adapters.http import AcquisitionError
from app.db import session_factory
from app.models import (
    AuditEvent, Dataset, IngestionRun, Observation, ObservationRevision, ProductRun, ProductRunInput,
    QuarantineItem, SourceRelease,
)
from app.pipeline import object_store

log = logging.getLogger("fsh.pipeline")
MAX_QUARANTINE_ITEMS = 500
UPSERT_BATCH = 2000  # rows held as ORM objects at once: the API host has 512 MB for the API and the job together
COMPARE_FIELDS = ("original_value", "original_unit", "value", "unit", "evidence_type", "price_type", "currency")
# Metadata a provider can change without changing the value (preliminary -> final, candidate -> yearly release):
# refreshed in place, without recording a revision or marking products stale.
# `restricted` is refreshed only when an adapter sets it (IOM DTM: it follows the recorded licence); adapters that
# leave it out never change it.
META_FIELDS = ("quality_flags", "attrs", "validation_status", "transformation", "method_version", "restricted")
REVISED_FLAG = "revised_by_provider"


def _now():
    return datetime.now(UTC)


def run_ingestion(dataset_id: str, scope: str, trigger: str = "manual", actor_id: str | None = None,
                  adapter=None, refresh_coverage: bool = True) -> dict:
    """Run one acquisition. A batch caller (scheduled refresh) may pass refresh_coverage=False and refresh the
    coverage summary once at the end instead of after every successful scope."""
    Session_ = session_factory()
    adapter = adapter or get_adapter(dataset_id)
    with Session_() as bk:  # bookkeeping session: committed independently of the data transaction
        ds = bk.get(Dataset, dataset_id)
        if ds is None:
            raise KeyError(f"Unknown dataset {dataset_id}")
        run = IngestionRun(dataset_id=dataset_id, scope=scope, trigger=trigger, status="running", stats={}, log=[])
        bk.add(run)
        ds.last_attempt_at = _now()
        bk.commit()
        run_id = run.id

    def finish(**fields):
        with Session_() as bk2:
            r = bk2.get(IngestionRun, run_id)
            for k, v in fields.items():
                setattr(r, k, v)
            r.finished_at = _now()
            bk2.add(AuditEvent(actor_id=actor_id, action=f"ingestion.{r.status}", entity_type="ingestion_run",
                               entity_id=run_id, detail={"dataset": dataset_id, "scope": scope, **(r.stats or {})}))
            bk2.commit()
            return {"run_id": run_id, "status": r.status, "stats": r.stats, "error": r.error,
                    "next_step": r.next_step, "release_id": r.release_id}

    # 1. Acquisition
    try:
        acq = adapter.acquire(scope)
    except AcquisitionError as e:
        if e.unavailable:
            return finish(status="unavailable", error=str(e), next_step=e.next_step, stats={"stage": "acquisition"})
        if e.quota:
            return finish(status="failed", error=str(e), next_step=e.next_step,
                          stats={"stage": "acquisition", "quota_exhausted": True, "retry_after_seconds": e.retry_after})
        return finish(status="failed", error=str(e), next_step=e.next_step or "Retry later.",
                      stats={"stage": "acquisition"})
    except Exception as e:  # noqa: BLE001
        return finish(status="failed", error=f"{type(e).__name__}: {e}", next_step="Inspect adapter logs.",
                      stats={"stage": "acquisition", "trace": traceback.format_exc()[-2000:]})

    # 2. Immutable snapshot + release identity
    checksum = object_store.sha256(acq.content)
    with Session_() as s:
        existing = s.scalar(select(SourceRelease).where(
            SourceRelease.dataset_id == dataset_id, SourceRelease.scope == scope,
            SourceRelease.checksum_sha256 == checksum))
        # An accepted snapshot is skipped, unless it was harmonized by an earlier method version: then the same
        # content is processed again (values unchanged keep their keys; new attributes are refreshed).
        method = getattr(adapter, "method_version", None)
        outdated = existing is not None and existing.status == "accepted" and method is not None and s.scalar(
            select(Observation.id).where(Observation.dataset_id == dataset_id, Observation.release_id == existing.id,
                                         Observation.method_version != method).limit(1)) is not None
        if existing is not None and existing.status == "accepted" and not outdated:
            ds = s.get(Dataset, dataset_id)
            ds.last_success_at = _now()
            s.commit()
            return finish(status="no_change", release_id=existing.id,
                          stats={"stage": "snapshot", "checksum": checksum, "message": "Identical release already accepted"})
        key, _ = object_store.put_immutable(f"sources/{dataset_id}/{scope}", acq.content, acq.suffix)
        if existing is None:
            release = SourceRelease(
                dataset_id=dataset_id, scope=scope, release_label=acq.release_label,
                provider_modified_at=acq.provider_modified_at, source_url=acq.source_url, checksum_sha256=checksum,
                byte_size=len(acq.content), object_key=key, content_type=acq.content_type, license=acq.license,
                provider_metadata=acq.provider_metadata, status="received")
            s.add(release)
        else:
            release = existing  # previously quarantined/rejected snapshot re-evaluated
        s.commit()
        release_id = release.id

    # 3. Validation
    content, acq = acq.content, None
    parsed = adapter.parse(content, scope)
    del content  # an adapter that streams its rows keeps its own reference
    errors = [i for i in parsed.issues if i.severity == "error"]
    warnings = [i for i in parsed.issues if i.severity == "warning"]
    stats = {"rows_in_file": parsed.total_rows, "rows_valid": len(parsed.rows), "row_errors": len(errors),
             "warnings": len(warnings), "checksum": checksum}
    ratio = len(errors) / parsed.total_rows if parsed.total_rows else 0
    quarantine_release = parsed.structural_error is not None or ratio > getattr(adapter, "row_error_ratio", 0.05)

    with Session_() as s:
        for i in (errors + warnings)[:MAX_QUARANTINE_ITEMS]:
            s.add(QuarantineItem(run_id=run_id, release_id=release_id, dataset_id=dataset_id, severity=i.severity,
                                 rule=i.rule, message=i.message, row_ref=i.row_ref,
                                 payload={k: v for k, v in (i.payload or {}).items() if not k.startswith("_")}))
        if parsed.structural_error:
            s.add(QuarantineItem(run_id=run_id, release_id=release_id, dataset_id=dataset_id, severity="error",
                                 rule="structural", message=parsed.structural_error))
        if quarantine_release:
            s.get(SourceRelease, release_id).status = "quarantined"
            s.commit()
            reason = parsed.structural_error or f"Row error ratio {ratio:.1%} exceeds threshold"
            return finish(status="quarantined", release_id=release_id, error=reason,
                          next_step="Review the quarantine queue; previously accepted data remains in service.",
                          stats=stats | {"stage": "validation"})
        s.commit()

    # 4. Harmonize + idempotent upsert (single transaction)
    try:
        with Session_() as s:
            release = s.get(SourceRelease, release_id)
            run = s.get(IngestionRun, run_id)
            result = _upsert_observations(s, dataset_id, scope, release_id, run_id,
                                          _harmonized(adapter, s, parsed.rows, scope, release, run))
            release.status = "accepted"
            release.row_count = result.pop("rows")
            ds = s.get(Dataset, dataset_id)
            ds.last_success_at = _now()
            if ds.adapter_status in ("planned", "sample-verified"):
                ds.adapter_status = "operational"
                ds.verification_evidence = (ds.verification_evidence or "") + \
                    f"\nPromoted to operational after successful run {run_id} ({_now():%Y-%m-%d})."
            ds.blocked_reason = None
            s.commit()
    except Exception as e:  # noqa: BLE001
        return finish(status="failed", release_id=release_id, error=f"{type(e).__name__}: {e}",
                      next_step="Harmonization failed; accepted data unchanged. Inspect the error and re-run.",
                      stats=stats | {"stage": "harmonize", "trace": traceback.format_exc()[-2000:]})
    if not refresh_coverage:
        result["coverage_refreshed"] = "deferred"
        return finish(status="succeeded", release_id=release_id, stats=stats | result | {"stage": "complete"})
    try:  # keep the coverage summary current, off the request path
        from app.services import coverage
        from app.db import get_engine
        with get_engine().begin() as conn:
            coverage.refresh(conn)
        result["coverage_refreshed"] = True
    except Exception as e:  # noqa: BLE001  (summary staleness must not fail an accepted load)
        result["coverage_refreshed"] = f"failed: {type(e).__name__}"
    return finish(status="succeeded", release_id=release_id, stats=stats | result | {"stage": "complete"})


def _harmonized(adapter, s: Session, rows, scope: str, release, run) -> Iterable[dict]:
    """Observation dicts, one at a time. An adapter that sets `harmonize_batch` harmonizes that many rows per call,
    so a large release is never held whole; the others harmonize the release in one call."""
    size = getattr(adapter, "harmonize_batch", None)
    if size is None:
        yield from adapter.harmonize(s, rows, scope, release, run)
        return
    for part in batched(rows, size):
        yield from adapter.harmonize(s, list(part), scope, release, run)


def _upsert_observations(s: Session, dataset_id: str, scope: str, release_id: str, run_id: str,
                         rows: Iterable[dict]) -> dict:
    """Upsert in batches inside the caller's transaction, so memory follows the batch and not the release."""
    now = _now()
    incoming_keys: set[str] = set()
    inserted_keys: set[str] = set()
    revised_ids: list[str] = []
    n = {"rows": 0, "unchanged": 0, "metadata_refreshed": 0}
    for part in batched(rows, UPSERT_BATCH):
        n["rows"] += len(part)
        incoming_keys.update(r["record_key"] for r in part)
        _upsert_batch(s, dataset_id, release_id, run_id, part, now, inserted_keys, revised_ids, n)
    in_scope = s.scalar(select(func.count()).select_from(Observation).where(
        Observation.dataset_id == dataset_id, Observation.iso3 == scope)) if len(scope) == 3 else None
    absent = None if in_scope is None else max(in_scope - len(incoming_keys), 0)
    stale = _invalidate_dependents(s, revised_ids)
    return {"rows": n["rows"], "inserted": len(inserted_keys), "revised": len(revised_ids),
            "unchanged": n["unchanged"], "metadata_refreshed": n["metadata_refreshed"],
            "absent_from_release": absent, "product_runs_marked_stale": stale}


def _upsert_batch(s: Session, dataset_id: str, release_id: str, run_id: str, rows: tuple[dict, ...], now: datetime,
                  inserted_keys: set[str], revised_ids: list[str], n: dict) -> None:
    # Look up by natural key (not by scope): multi-country scopes such as 'AFRICA' stay idempotent.
    existing = {o.record_key: o for o in s.scalars(select(Observation).where(
        Observation.dataset_id == dataset_id, Observation.record_key.in_([r["record_key"] for r in rows])))}
    inserts, revisions, touched = [], [], set()
    for r in rows:
        if r["record_key"] in inserted_keys:
            raise ValueError(f"Two new rows share the natural key {r['record_key']} ({r.get('source_record_id')})")
        cur = existing.get(r["record_key"])
        if cur is None:
            inserted_keys.add(r["record_key"])
            inserts.append(dict(r, dataset_id=dataset_id, release_id=release_id, first_release_id=release_id,
                                ingestion_run_id=run_id))
            continue
        changed = {f: (getattr(cur, f), r.get(f)) for f in COMPARE_FIELDS if getattr(cur, f) != r.get(f)}
        if changed:
            revisions.append(ObservationRevision(
                observation_id=cur.id, previous_release_id=cur.release_id, new_release_id=release_id,
                previous={f: v[0] for f, v in changed.items()}, current={f: v[1] for f, v in changed.items()}))
            for f in ("original_value", "original_unit", "value", "unit", "evidence_type", "transformation",
                      "quality_flags", "attrs", "availability", "missing_reason"):
                setattr(cur, f, r.get(f))
            if "restricted" in r:
                cur.restricted = bool(r["restricted"])
            # A revised row is now this release's row: it takes this run's method and validation too (until
            # 2026-12-18 it kept the earlier method version, so a reload looked unfinished; migration 0016).
            for f in ("method_version", "validation_status"):
                if f in r:
                    setattr(cur, f, r[f])
            cur.release_id, cur.ingestion_run_id, cur.updated_at = release_id, run_id, now
            cur.quality_flags = list(cur.quality_flags or []) + [REVISED_FLAG]
            revised_ids.append(cur.id)
            touched.add(cur.id)
            continue
        meta = {}
        for f in META_FIELDS:
            if f not in r:
                continue
            new = r.get(f)
            if f == "quality_flags":
                new = list(new or []) + ([REVISED_FLAG] if REVISED_FLAG in (cur.quality_flags or []) else [])
            if getattr(cur, f) != new:
                meta[f] = new
        if meta:
            for f, v in meta.items():
                setattr(cur, f, v)
            cur.release_id, cur.ingestion_run_id, cur.updated_at = release_id, run_id, now
            n["metadata_refreshed"] += 1
            touched.add(cur.id)
    if inserts:
        # executemany needs identical keys in every row of a batch; adapters may omit optional fields
        all_keys = set().union(*(r.keys() for r in inserts))
        empty = {"quality_flags": [], "attrs": {}}
        inserts = [{k: r.get(k, empty.get(k)) for k in all_keys} for r in inserts]
        s.execute(Observation.__table__.insert(), inserts)
    s.add_all(revisions)
    s.flush()
    unchanged = [o.id for o in existing.values() if o.id not in touched]
    if unchanged:
        s.execute(update(Observation).where(Observation.id.in_(unchanged)).values(release_id=release_id),
                  execution_options={"synchronize_session": False})
        n["unchanged"] += len(unchanged)
    for obj in (*existing.values(), *revisions):  # written: let the next batch reuse the memory
        s.expunge(obj)


def _invalidate_dependents(s: Session, observation_ids: list[str]) -> int:
    if not observation_ids:
        return 0
    run_ids = set()
    for i in range(0, len(observation_ids), 1000):
        run_ids |= set(s.scalars(select(ProductRunInput.run_id).where(
            ProductRunInput.observation_id.in_(observation_ids[i:i + 1000]))))
    n = 0
    for run in s.scalars(select(ProductRun).where(ProductRun.id.in_(run_ids), ProductRun.status == "accepted")):
        run.status = "stale"
        run.stale_reason = "An input observation was revised by the provider; recalculate or review."
        n += 1
    return n


def reap_interrupted_runs(max_age_minutes: int = 60) -> int:
    """Mark runs left 'running' by a killed process as failed so status never lies. Data is untouched:
    the harmonize stage is a single transaction, so an interrupted run committed nothing."""
    from datetime import timedelta
    cutoff = _now() - timedelta(minutes=max_age_minutes)
    n = 0
    with session_factory()() as s:
        for r in s.scalars(select(IngestionRun).where(IngestionRun.status == "running",
                                                      IngestionRun.started_at < cutoff)):
            r.status, r.finished_at = "failed", _now()
            r.error = f"Interrupted: no completion recorded within {max_age_minutes} minutes (process stopped)."
            r.next_step = "Re-run the ingestion for this scope; accepted data was not modified."
            s.add(AuditEvent(action="ingestion.reaped", entity_type="ingestion_run", entity_id=r.id,
                             detail={"dataset": r.dataset_id, "scope": r.scope}))
            n += 1
        s.commit()
    return n


def relabel_revised_rows(s: Session, dataset_ids: list[str]) -> int:
    """Repair for revisions written before 2026-12-18, which kept the earlier method version (migration 0016).

    In a release, a row never revised (no `revised_by_provider` flag) was inserted or refreshed by that release's
    run and carries its method version. A revised row that points at the same release but carries another method
    is such a leftover: it takes the release's method. A release whose unrevised rows disagree is left alone.
    Returns the number of rows relabelled."""
    rows = s.execute(select(Observation.id, Observation.release_id, Observation.method_version,
                            Observation.quality_flags)
                     .where(Observation.dataset_id.in_(dataset_ids), Observation.method_version.is_not(None))).all()
    methods: dict[str, set[str]] = {}
    for _id, rel, mv, flags in rows:
        if REVISED_FLAG not in (flags or []):
            methods.setdefault(rel, set()).add(mv)
    fix: dict[str, list[str]] = {}
    for _id, rel, mv, flags in rows:
        m = methods.get(rel)
        if REVISED_FLAG in (flags or []) and m and len(m) == 1 and mv not in m:
            fix.setdefault(next(iter(m)), []).append(_id)
    for mv, ids in fix.items():
        for i in range(0, len(ids), 5000):
            s.execute(update(Observation).where(Observation.id.in_(ids[i:i + 5000])).values(method_version=mv))
    return sum(len(v) for v in fix.values())
