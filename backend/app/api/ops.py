"""Operations (admin): monitoring status, job schedule and history, manual job requests."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import AuditEvent, JobRun
from app.models.common import Role
from app.ops import jobs, monitor
from app.security import Principal, require_role

router = APIRouter(prefix="/api/v1/ops", tags=["operations"])
admin = require_role(Role.admin)


def _run_out(j: JobRun, full: bool = False) -> dict:
    out = {"id": j.id, "job": j.job, "trigger": j.trigger, "status": j.status, "requested_by": j.requested_by,
           "started_at": j.started_at, "finished_at": j.finished_at, "error": j.error,
           "seconds": round((j.finished_at - j.started_at).total_seconds(), 1) if j.finished_at else None}
    detail = dict(j.detail or {})
    if not full:
        detail.pop("trace", None)
        detail.pop("largest_tables", None)
    out["detail"] = detail
    if full:
        out["log_tail"] = j.log_tail
    return out


@router.get("/status")
def status(db: Session = Depends(get_db), p: Principal = Depends(admin)):
    return monitor.ops_status(db)


@router.get("/jobs")
def job_runs(job: str | None = None, limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db),
             p: Principal = Depends(admin)):
    return [_run_out(j) for j in jobs.recent_runs(db, limit=limit, job=job)]


@router.get("/jobs/{run_id}")
def job_run(run_id: str, db: Session = Depends(get_db), p: Principal = Depends(admin)):
    j = db.get(JobRun, run_id)
    if j is None:
        raise HTTPException(404, "Job run not found")
    return _run_out(j, full=True)


@router.post("/jobs/{name}/run", status_code=202)
def request_job(name: str, db: Session = Depends(get_db), p: Principal = Depends(admin)):
    """Queue a job for the scheduler. Jobs run one at a time in a separate process."""
    try:
        jobs.get_definition(db, name)
    except KeyError:
        raise HTTPException(404, f"Unknown job {name!r}") from None
    if not get_settings().scheduler_enabled:
        raise HTTPException(409, "The scheduler is disabled on this deployment; run "
                                 f"`python -m app.cli run-job {name}` instead.")
    pending = db.scalar(select(JobRun).where(JobRun.job == name, JobRun.status.in_(("requested", "running"))))
    if pending is not None:
        raise HTTPException(409, f"{name} is already {pending.status}")
    jr = JobRun(job=name, trigger="manual", status="requested", requested_by=p.id)
    db.add(jr)
    db.flush()
    db.add(AuditEvent(actor_id=p.id, actor_role=p.role, action="job.requested", entity_type="job_run",
                      entity_id=jr.id, detail={"job": name}))
    db.commit()
    return _run_out(jr)
