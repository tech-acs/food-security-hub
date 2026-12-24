"""Operational jobs: what runs, how often, and the code each one executes.

Jobs
- refresh:<dataset>  re-acquire every scope that has loaded before (idempotent: unchanged files are `no_change`);
                     a verified single-file source (scope AFRICA) that has never loaded gets its first load here
- watch              evaluate the active watch rules country by country (small transactions)
- metrics            storage and size snapshot, kept as job history so growth can be tracked
- backup             pg_dump + object-store archive with a manifest (see app.ops.backup)
- restore-test       restore the latest backup into a scratch database and compare it (see app.ops.backup)

Every execution is recorded as a JobRun. The scheduler runs each job in a subprocess
(`python -m app.cli run-job NAME --job-run-id ID`); the CLI can also run any job directly.
"""
from __future__ import annotations

import ctypes
import gc
import logging
import os
import shutil
import traceback
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import func, select, text

from app.config import get_settings
from app.db import get_engine, session_scope
from app.models import Dataset, IngestionRun, JobRun

log = logging.getLogger("fsh.ops")
OK_RUN_STATUSES = ("succeeded", "no_change")
FINISHED = ("succeeded", "partial", "failed", "skipped")
FAILED_RETRY_AFTER = timedelta(hours=6)


@dataclass(frozen=True)
class JobDef:
    name: str
    kind: str
    interval: timedelta | None  # None: manual only
    description: str
    dataset_id: str | None = None


def _now() -> datetime:
    return datetime.now(UTC)


def refresh_interval(expected_cadence_days: int | None) -> timedelta:
    """Check a source about four times per expected publication interval, between every 3 and every 30 days."""
    days = (expected_cadence_days or 120) // 4
    return timedelta(days=min(30, max(3, days)))


def job_definitions(s) -> list[JobDef]:
    from app.adapters.base import implemented_adapters, uses_africa_scope
    cfg = get_settings()
    adapters = set(implemented_adapters())
    defs = []
    # Operational sources, plus verified single-file sources (scope AFRICA): their first load needs no choice of
    # countries, so the scheduler can run it in a child process instead of someone running it by hand.
    for d in s.scalars(select(Dataset).where(Dataset.adapter_status.in_(("operational", "sample-verified")))
                       .order_by(Dataset.id)):
        if d.id in adapters and (d.adapter_status == "operational" or uses_africa_scope(d.id)):
            defs.append(JobDef(f"refresh:{d.id}", "refresh", refresh_interval(d.expected_cadence_days),
                               f"Re-acquire {d.name} for every scope loaded before", d.id))

    def every(days=0, hours=0):
        return timedelta(days=days, hours=hours) if (days or hours) else None
    defs += [
        JobDef("watch", "watch", every(hours=cfg.watch_interval_hours),
               "Evaluate the active watch rules for all 54 countries"),
        JobDef("metrics", "metrics", every(days=1), "Record database and object-store sizes"),
        JobDef("backup", "backup", every(days=cfg.backup_interval_days),
               "pg_dump of the database plus an archive of the object store"),
        JobDef("restore-test", "restore-test", every(days=cfg.restore_test_interval_days),
               "Restore the latest backup into a scratch database and compare counts"),
    ]
    return defs


def get_definition(s, name: str) -> JobDef:
    for d in job_definitions(s):
        if d.name == name:
            return d
    raise KeyError(f"Unknown job {name!r}")


def last_finished(s, name: str) -> JobRun | None:
    return s.scalar(select(JobRun).where(JobRun.job == name, JobRun.status.in_(FINISHED))
                    .order_by(JobRun.started_at.desc()).limit(1))


def next_due(s, d: JobDef, now: datetime | None = None) -> datetime | None:
    """When the job is next due (None: manual only). A failed run is retried sooner than the normal interval."""
    if d.interval is None:
        return None
    last = last_finished(s, d.name)
    if last is None:
        if d.kind == "refresh":  # first schedule: count from the dataset's last successful acquisition
            ds = s.get(Dataset, d.dataset_id)
            if ds is not None and ds.last_success_at is not None:
                return ds.last_success_at + d.interval
        if d.kind == "restore-test":
            from app.ops.backup import list_sets
            if not list_sets():
                return None  # nothing to test until the first backup exists
        return now or _now()
    wait = min(d.interval, FAILED_RETRY_AFTER) if last.status == "failed" else d.interval
    return last.started_at + wait


# ------------------------------------------------------------------------------------------ job bodies
def _release_memory() -> None:
    """Drop the finished scope's objects and hand the freed heap back to the system (glibc keeps it otherwise)."""
    gc.collect()
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError):
        pass  # not glibc


def yield_to_api_when_out_of_memory() -> None:
    """Ask Linux to stop this process, not the API beside it, if the container runs out of memory."""
    try:
        Path("/proc/self/oom_score_adj").write_text("1000")
    except OSError:
        pass


def _refresh(job: JobDef, record: dict) -> str:
    from app.pipeline.runner import reap_interrupted_runs, run_ingestion
    from app.services import coverage
    reap_interrupted_runs()
    with session_scope() as s:
        # Longest since the last attempt first: a scope that stops the process goes to the back of the queue, so
        # it cannot keep the countries after it from being refreshed.
        scopes = list(s.scalars(select(IngestionRun.scope).where(IngestionRun.dataset_id == job.dataset_id)
                                .group_by(IngestionRun.scope)
                                .having(func.bool_or(IngestionRun.status.in_(OK_RUN_STATUSES)))
                                .order_by(func.max(IngestionRun.started_at), IngestionRun.scope)))
    if not scopes:
        from app.adapters.base import uses_africa_scope
        if uses_africa_scope(job.dataset_id):
            scopes, record["first_load"] = ["AFRICA"], True
    record["scopes"] = len(scopes)
    if not scopes:
        record["note"] = "No scope has loaded before; run a first ingestion from the CLI."
        return "skipped"
    counts: dict[str, int] = {}
    problems = []
    from app.adapters.base import get_adapter
    adapter = get_adapter(job.dataset_id)
    for i, scope in enumerate(scopes):
        res = run_ingestion(job.dataset_id, scope, trigger="schedule", refresh_coverage=False)
        # Sources that load a long history in bounded chunks (memory) say whether another chunk is due.
        catch_up = 0
        while res["status"] == "succeeded" and catch_up < getattr(adapter, "max_catch_up_runs", 0) \
                and adapter.more_to_load():
            counts[res["status"]] = counts.get(res["status"], 0) + 1
            _release_memory()  # release the previous chunk's rows and ORM objects before the next one
            res = run_ingestion(job.dataset_id, scope, trigger="schedule", refresh_coverage=False)
            catch_up += 1
        if catch_up:
            record["catch_up_runs"] = record.get("catch_up_runs", 0) + catch_up
        _release_memory()
        counts[res["status"]] = counts.get(res["status"], 0) + 1
        if res["status"] in ("failed", "quarantined"):
            problems.append({"scope": scope, "status": res["status"], "error": (res.get("error") or "")[:300],
                             "next_step": res.get("next_step"), "run_id": res["run_id"]})
        if (res.get("stats") or {}).get("quota_exhausted"):
            record["stopped"] = "provider quota exhausted"
            record["not_attempted"] = scopes[i + 1:]
            break
    record["runs"] = counts
    record["problems"] = problems[:20]
    if counts.get("succeeded"):
        with get_engine().begin() as conn:
            coverage.refresh(conn)
        record["coverage_refreshed"] = True
    if job.dataset_id == "fsnwg-cadre-harmonise":  # is the newest registered cycle the one just imported?
        from app.services import notices
        with session_scope() as s:
            record["release_gaps"] = notices.release_gaps(s)
    failed = counts.get("failed", 0) + counts.get("quarantined", 0)
    if failed == 0 and not record.get("stopped"):
        return "succeeded"
    return "failed" if failed >= len(scopes) else "partial"


def _watch(job: JobDef, record: dict) -> str:
    from app.registry.countries import ISO3
    from app.services import watch
    rules = [r for r, d in watch.RULES.items() if not d.get("inactive_reason")]
    totals = {"candidates": 0, "created": 0, "updated": 0, "retired": 0}
    errors = []
    for iso3 in sorted(ISO3):
        try:
            with session_scope() as s:  # one small transaction per country keeps memory flat
                st = watch.evaluate(s, rules, [iso3])
            for k in totals:
                totals[k] += st.get(k, 0)
        except Exception as e:  # noqa: BLE001  (one country's failure must not hide the others)
            errors.append({"iso3": iso3, "error": f"{type(e).__name__}: {e}"[:300]})
    record.update(rules=rules, countries=len(ISO3), **totals, errors=errors)
    return "succeeded" if not errors else ("failed" if len(errors) == len(ISO3) else "partial")


def dir_stats(path: Path) -> dict:
    files = size = 0
    if path.exists():
        for root, _dirs, names in os.walk(path):
            for n in names:
                try:
                    size += os.path.getsize(os.path.join(root, n))
                    files += 1
                except OSError:
                    pass
    return {"files": files, "bytes": size}


def collect_metrics() -> dict:
    cfg = get_settings()
    with get_engine().connect() as conn:
        db_bytes = conn.execute(text("select pg_database_size(current_database())")).scalar()
        tables = conn.execute(text(
            "select c.relname, pg_total_relation_size(c.oid), greatest(c.reltuples, 0)::bigint "
            "from pg_class c join pg_namespace n on n.oid = c.relnamespace "
            "where n.nspname = 'public' and c.relkind in ('r', 'm') "
            "order by pg_total_relation_size(c.oid) desc limit 8")).all()
    disk_path = cfg.object_store_dir if cfg.object_store_dir.exists() else cfg.object_store_dir.parent
    disk = shutil.disk_usage(disk_path) if disk_path.exists() else None
    return {
        "recorded_at": _now().isoformat(),
        "database_bytes": db_bytes,
        "largest_tables": [{"table": t, "bytes": b, "rows_estimate": r} for t, b, r in tables],
        "object_store": dir_stats(cfg.object_store_dir),
        "backups": dir_stats(cfg.backup_dir),
        "disk": {"total_bytes": disk.total, "free_bytes": disk.free} if disk else None,
    }


def _metrics(job: JobDef, record: dict) -> str:
    record.update(collect_metrics())
    from app.services import login_limits
    with session_scope() as s:
        record["login_attempts_pruned"] = login_limits.prune(s)
    from app.ops.events import purge
    with session_scope() as s:
        record["purged"] = purge(s)
    return "succeeded"


def _backup(job: JobDef, record: dict) -> str:
    from app.ops import backup
    record.update(backup.run_backup())
    return "succeeded"


def _restore_test(job: JobDef, record: dict) -> str:
    from app.ops import backup
    res = backup.run_restore_test()
    record.update(res)
    return "succeeded" if res.get("passed") else "failed"


BODIES = {"refresh": _refresh, "watch": _watch, "metrics": _metrics, "backup": _backup,
          "restore-test": _restore_test}


def run_job(name: str, trigger: str = "cli", job_run_id: str | None = None, requested_by: str | None = None) -> dict:
    """Execute one job in this process and record it. Returns the JobRun summary."""
    with session_scope() as s:
        job = get_definition(s, name)
        jr = s.get(JobRun, job_run_id) if job_run_id else None
        if jr is None:
            jr = JobRun(job=name, trigger=trigger, requested_by=requested_by)
            s.add(jr)
        jr.status, jr.started_at, jr.detail = "running", _now(), {}
        s.flush()
        run_id = jr.id
    record: dict = {}
    error = None
    try:
        status = BODIES[job.kind](job, record)
    except Exception as e:  # noqa: BLE001
        status, error = "failed", f"{type(e).__name__}: {e}"
        record["trace"] = traceback.format_exc()[-2000:]
        log.exception("job %s failed", name)
    problems = record.get("problems") or []
    if error is None and status in ("failed", "partial") and problems:
        # surface the first run's cause on the job itself, so the issue list says why without opening the detail
        p = problems[0]
        more = f" (and {len(problems) - 1} more)" if len(problems) > 1 else ""
        error = f"{p['scope']} {p['status']}: {p['error'] or 'no error text'}{more}"
    with session_scope() as s:
        jr = s.get(JobRun, run_id)
        jr.status, jr.finished_at, jr.detail, jr.error = status, _now(), _jsonable(record), error
        out = {"job_run_id": run_id, "job": name, "status": status, "error": error,
               "seconds": round((jr.finished_at - jr.started_at).total_seconds(), 1)}
    if status in ("failed", "partial"):
        from app.ops.events import capture_event
        capture_event("job", "error" if status == "failed" else "warning",
                      f"Job {name} {status}: {error or 'see job detail'}", route=f"job:{name}",
                      exception_type=f"Job{status.capitalize()}",
                      stack=record.get("trace") if isinstance(record.get("trace"), str) else None)
    return out


def _jsonable(v):
    if isinstance(v, dict):
        return {str(k): _jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    if isinstance(v, (datetime, Path)):
        return str(v)
    return v


def recent_runs(s, limit: int = 50, job: str | None = None) -> list[JobRun]:
    q = select(JobRun).order_by(JobRun.started_at.desc()).limit(limit)
    if job:
        q = q.where(JobRun.job == job)
    return list(s.scalars(q))


def schedule_overview(s, now: datetime | None = None) -> list[dict]:
    now = now or _now()
    out = []
    for d in job_definitions(s):
        last = last_finished(s, d.name)
        running = s.scalar(select(func.count()).select_from(JobRun).where(
            JobRun.job == d.name, JobRun.status.in_(("running", "requested"))))
        due = next_due(s, d, now)
        out.append({"job": d.name, "kind": d.kind, "description": d.description,
                    "interval_hours": round(d.interval.total_seconds() / 3600, 1) if d.interval else None,
                    "last_status": last.status if last else None,
                    "last_started_at": last.started_at if last else None,
                    "last_finished_at": last.finished_at if last else None,
                    "next_due_at": due, "overdue": bool(due and due <= now), "active": bool(running)})
    return out
