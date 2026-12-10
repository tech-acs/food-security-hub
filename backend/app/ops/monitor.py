"""Operational status: source lag, failed jobs, schema-change suspects, storage growth, backups, scheduler.

`ops_status` builds the full admin view; `health_summary` is the cheap subset shown on /health.
Each problem becomes an issue with a severity (warning|critical) and an actionable message.
"""
from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select, text

from app.config import get_settings
from app.models import Dataset, IngestionRun, JobRun, QuarantineItem
from app.ops import jobs


def _now() -> datetime:
    return datetime.now(UTC)


def source_lag(s, now: datetime | None = None) -> list[dict]:
    """Per operational dataset: days since the last successful acquisition against its expected cadence,
    and how old the newest observation period is."""
    now = now or _now()
    factor = get_settings().source_overdue_factor
    latest = dict(s.execute(text("select dataset_id, max(last_period) from observation_coverage group by 1")).all())
    out = []
    for d in s.scalars(select(Dataset).where(Dataset.adapter_status == "operational").order_by(Dataset.id)):
        cadence = d.expected_cadence_days
        if d.last_success_at is None:
            state, days = "never", None
        else:
            days = (now - d.last_success_at).total_seconds() / 86400
            state = ("unknown" if not cadence else "overdue" if days > cadence * factor
                     else "late" if days > cadence else "ok")
        last_period = latest.get(d.id)
        out.append({"dataset_id": d.id, "name": d.name, "expected_cadence_days": cadence,
                    "last_success_at": d.last_success_at, "days_since_success": round(days, 1) if days else days,
                    "state": state, "latest_period_end": last_period,
                    "data_age_days": (now.date() - last_period).days if isinstance(last_period, date) else None})
    return out


def recent_failures(s, days: int = 7) -> dict:
    since = _now() - timedelta(days=days)
    runs = list(s.scalars(select(IngestionRun).where(IngestionRun.started_at >= since,
                                                     IngestionRun.status.in_(("failed", "quarantined")))
                          .order_by(IngestionRun.started_at.desc()).limit(20)))
    job_fail = list(s.scalars(select(JobRun).where(JobRun.started_at >= since,
                                                   JobRun.status.in_(("failed", "partial")))
                              .order_by(JobRun.started_at.desc()).limit(20)))
    return {
        "days": days,
        "ingestion": [{"run_id": r.id, "dataset_id": r.dataset_id, "scope": r.scope, "status": r.status,
                       "started_at": r.started_at, "error": (r.error or "")[:300], "next_step": r.next_step}
                      for r in runs],
        "jobs": [{"job_run_id": j.id, "job": j.job, "status": j.status, "started_at": j.started_at,
                  "error": (j.error or "")[:300]} for j in job_fail],
    }


def schema_change_suspects(s, days: int = 30) -> list[dict]:
    """Structural quarantine items (missing or renamed columns, unexpected layout) for a scope that loaded
    successfully before point at an upstream schema change. Scopes that never loaded (for example a provider
    file with a header only) are reported as ordinary failures instead."""
    since = _now() - timedelta(days=days)
    rows = s.execute(text("""
        SELECT q.dataset_id, count(*), max(q.created_at), max(q.message), count(DISTINCT r.scope)
        FROM quarantine_items q JOIN ingestion_runs r ON r.id = q.run_id
        WHERE q.rule = 'structural' AND q.created_at >= :since
          AND EXISTS (SELECT 1 FROM ingestion_runs ok
                      WHERE ok.dataset_id = q.dataset_id AND ok.scope = r.scope
                        AND ok.status IN ('succeeded', 'no_change') AND ok.started_at < r.started_at)
        GROUP BY q.dataset_id"""), {"since": since}).all()
    return [{"dataset_id": d, "items": n, "scopes": sc, "last_seen_at": last, "example": msg}
            for d, n, last, msg, sc in rows]


def storage(s) -> dict:
    snaps = list(s.scalars(select(JobRun).where(JobRun.job == "metrics", JobRun.status == "succeeded")
                           .order_by(JobRun.started_at.desc()).limit(40)))
    if not snaps:
        return {"latest": None, "note": "No metrics recorded yet (the metrics job runs daily)."}
    latest = snaps[0]

    def growth(days):
        cutoff = latest.started_at - timedelta(days=days)
        older = next((x for x in snaps if x.started_at <= cutoff), None)
        if older is None:
            return None
        a, b = older.detail, latest.detail
        return {"since": older.started_at,
                "database_bytes": (b.get("database_bytes") or 0) - (a.get("database_bytes") or 0),
                "object_bytes": ((b.get("object_store") or {}).get("bytes") or 0)
                - ((a.get("object_store") or {}).get("bytes") or 0)}
    return {"latest": latest.detail, "recorded_at": latest.started_at,
            "growth_7d": growth(7), "growth_30d": growth(30)}


def backups() -> dict:
    from app.ops.backup import list_sets
    cfg = get_settings()
    sets = list_sets()
    return {"directory": str(cfg.backup_dir), "keep": cfg.backup_keep, "interval_days": cfg.backup_interval_days,
            "sets": [{"timestamp": m["timestamp"], "created_at": m["created_at"],
                      "database_bytes": m["database"]["bytes"], "objects_bytes": m["objects"]["bytes"],
                      "observations": (m.get("row_counts") or {}).get("observations")} for m in sets]}


def issues(lag, failures, suspects, store, bk, restore, schedule, scheduler_state) -> list[dict]:
    cfg = get_settings()
    out = []
    for x in lag:
        if x["state"] == "overdue":
            out.append({"severity": "critical", "area": "source", "subject": x["dataset_id"],
                        "message": f"No successful acquisition for {x['days_since_success']:.0f} days "
                                   f"(expected every {x['expected_cadence_days']})."})
        elif x["state"] in ("late", "never"):
            out.append({"severity": "warning", "area": "source", "subject": x["dataset_id"],
                        "message": "Never acquired successfully." if x["state"] == "never" else
                        f"Last successful acquisition {x['days_since_success']:.0f} days ago "
                        f"(expected every {x['expected_cadence_days']})."})
    for j in failures["jobs"][:5]:
        out.append({"severity": "critical" if j["status"] == "failed" else "warning", "area": "job",
                    "subject": j["job"], "message": f"{j['status']}: {j['error'] or 'see job detail'}"})
    if failures["ingestion"]:
        out.append({"severity": "warning", "area": "ingestion", "subject": f"{len(failures['ingestion'])} runs",
                    "message": f"Failed or quarantined ingestion runs in the last {failures['days']} days."})
    for x in suspects:
        out.append({"severity": "critical", "area": "schema", "subject": x["dataset_id"],
                    "message": f"Structural validation failures ({x['items']}): possible upstream schema change."})
    disk = ((store.get("latest") or {}).get("disk")) if store else None
    if disk and disk["total_bytes"] and disk["free_bytes"] / disk["total_bytes"] < 0.15:
        out.append({"severity": "critical", "area": "storage", "subject": "disk",
                    "message": f"Object-store disk {100 - 100 * disk['free_bytes'] / disk['total_bytes']:.0f}% full."})
    if cfg.backup_interval_days:
        if not bk["sets"]:
            out.append({"severity": "warning", "area": "backup", "subject": "backup", "message": "No backup yet."})
        else:
            age = _now() - datetime.fromisoformat(bk["sets"][0]["created_at"])
            if age > timedelta(days=2 * cfg.backup_interval_days):
                out.append({"severity": "critical", "area": "backup", "subject": "backup",
                            "message": f"Newest backup is {age.days} days old."})
    if restore is not None and restore.status != "succeeded":
        out.append({"severity": "critical", "area": "backup", "subject": "restore-test",
                    "message": f"Last restore test {restore.status}: {restore.error or 'see job detail'}"})
    if restore is not None and (restore.detail or {}).get("scratch_dropped") is False:
        name = (restore.detail or {}).get("scratch_database", "the scratch database")
        out.append({"severity": "warning", "area": "storage", "subject": "restore-test",
                    "message": f"{name} was left behind by the restore test and uses database disk; "
                               "the next restore test retries the drop, or drop it by hand."})
    if scheduler_state.get("enabled") and not scheduler_state.get("active_somewhere", True):
        out.append({"severity": "critical", "area": "scheduler", "subject": "scheduler",
                    "message": "Scheduler enabled but no runner holds the lock."})
    return out


def ops_status(s) -> dict:
    from app.ops.scheduler import scheduler_state
    lag = source_lag(s)
    failures = recent_failures(s)
    suspects = schema_change_suspects(s)
    store = storage(s)
    bk = backups()
    restore = jobs.last_finished(s, "restore-test")
    schedule = jobs.schedule_overview(s)
    state = scheduler_state(s)
    found = issues(lag, failures, suspects, store, bk, restore, schedule, state)
    overall = "critical" if any(i["severity"] == "critical" for i in found) else "warning" if found else "ok"
    return {"overall": overall, "issues": found, "scheduler": state, "jobs": schedule, "sources": lag,
            "failures": failures, "schema_change_suspects": suspects, "storage": store, "backups": bk,
            "restore_test": ({"status": restore.status, "started_at": restore.started_at,
                              "finished_at": restore.finished_at, "detail": restore.detail} if restore else None)}


def health_summary(s) -> dict:
    """Cheap counts for the public health endpoint (no detail)."""
    from app.ops.scheduler import scheduler_state
    lag = source_lag(s)
    since = _now() - timedelta(days=1)
    failed_jobs = s.scalar(select(func.count()).select_from(JobRun).where(
        JobRun.started_at >= since, JobRun.status == "failed"))
    return {"sources_late": sum(x["state"] in ("late", "never") for x in lag),
            "sources_overdue": sum(x["state"] == "overdue" for x in lag),
            "failed_jobs_24h": failed_jobs, "scheduler": scheduler_state(s)}
