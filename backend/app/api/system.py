"""System Monitor (admin session only) and its two public inputs: frontend failure telemetry and user reports.

Technical health = checks + recent errors + issues; data freshness = each operational dataset against its
declared cadence (from ops.monitor.source_lag). "Unknown" is never shown as healthy: it carries a reason.
"""
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app import __version__
from app.config import get_settings
from app.db import get_db
from app.models import Deployment, JobRun, SystemEvent, SystemIssue, UserReport
from app.models.common import Role
from app.ops import monitor
from app.ops.events import capture_event
from app.services import mailer, throttle
from app.security import Principal, current_principal, require_role

router = APIRouter(prefix="/api/v1", tags=["system monitor"])
admin = require_role(Role.admin)
ISSUE_STATUSES_SETTABLE = ("open", "investigating", "resolved", "ignored")  # "regression" is set by the system only
RANK = {"healthy": 0, "unknown": 1, "degraded": 2, "down": 3}
FRESH = {"ok": "fresh", "behind": "lagging", "late": "lagging", "overdue": "stale", "never": "unknown", "unknown": "unknown"}


def _now() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------- checks
def health_checks(db: Session) -> list[dict]:
    cfg = get_settings()
    out = []
    t0 = datetime.now(UTC)
    try:
        db.execute(text("select 1"))
        out.append({"name": "database", "status": "healthy",
                    "detail": f"{(datetime.now(UTC) - t0).total_seconds() * 1000:.0f} ms"})
    except Exception as e:  # noqa: BLE001
        db.rollback()
        out.append({"name": "database", "status": "down", "detail": type(e).__name__})
    out.append({"name": "configuration", "status": "healthy" if (cfg.secret_key or not cfg.is_production) else "down",
                "detail": f"{cfg.env}; release {cfg.running_sha[:7] or 'not reported'}"})
    out.append({"name": "outgoing email", "status": "healthy" if mailer.configured() else "unknown",
                "detail": f"{cfg.smtp_host}:{cfg.smtp_port}" if mailer.configured() else
                "Not configured (FSH_SMTP_HOST, FSH_SMTP_FROM): confirmation, invitation and reset emails are not "
                "sent; use the copyable links and temporary passwords instead."})
    ai = cfg.ai_provider.lower() == "anthropic" and bool(cfg.ai_api_key)
    out.append({"name": "AI drafting", "status": "healthy" if ai else "unknown",
                "detail": f"model {cfg.ai_model}" if ai else "Not configured: drafting is manual."})
    for name, key in (("UN Comtrade key", cfg.comtrade_api_key), ("FAOSTAT token", cfg.faostat_token)):
        out.append({"name": name, "status": "healthy" if key else "unknown",
                    "detail": "set" if key else "Not set: sources that need it cannot refresh."})
    from app.ops.scheduler import scheduler_state
    st = scheduler_state(db)
    if not st["enabled"]:
        out.append({"name": "scheduler", "status": "unknown", "detail": "Disabled on this deployment."})
    else:
        out.append({"name": "scheduler", "status": "healthy" if st.get("active_somewhere") else "degraded",
                    "detail": "A runner holds the lock." if st.get("active_somewhere") else "No runner holds the lock."})
    return out


def freshness(db: Session) -> list[dict]:
    rows = []
    for x in monitor.source_lag(db):
        state = FRESH.get(x["state"], "unknown")
        reason = None
        if x["state"] == "never":
            reason = "Never acquired successfully."
        elif x["state"] == "unknown":
            reason = "No expected cadence declared for this dataset."
        elif x["scopes_behind"]:
            reason = monitor.behind_text(x)
        rows.append({**x, "freshness": state, "reason": reason})
    order = {"stale": 0, "lagging": 1, "unknown": 2, "fresh": 3}
    return sorted(rows, key=lambda r: (order[r["freshness"]], r["dataset_id"]))


# ---------------------------------------------------------------- overview
@router.get("/admin/system/summary")
def summary(frontend_sha: str | None = Query(None, max_length=40), db: Session = Depends(get_db),
            p: Principal = Depends(admin)):
    now = _now()
    checks = health_checks(db)
    errors_1h = db.scalar(select(func.count()).select_from(SystemEvent).where(
        SystemEvent.level.in_(("error", "critical")), SystemEvent.at >= now - timedelta(hours=1))) or 0
    errors_24h = db.scalar(select(func.count()).select_from(SystemEvent).where(
        SystemEvent.level.in_(("error", "critical")), SystemEvent.at >= now - timedelta(hours=24))) or 0
    warnings_24h = db.scalar(select(func.count()).select_from(SystemEvent).where(
        SystemEvent.level == "warning", SystemEvent.at >= now - timedelta(hours=24))) or 0
    issue_counts = dict(db.execute(select(SystemIssue.status, func.count()).group_by(SystemIssue.status)).all())
    failed_jobs = db.scalar(select(func.count()).select_from(JobRun).where(
        JobRun.status == "failed", JobRun.started_at >= now - timedelta(hours=24))) or 0
    new_defects = db.scalar(select(func.count()).select_from(UserReport).where(
        UserReport.kind == "defect", UserReport.status == "new")) or 0
    fresh = freshness(db)
    fcounts = {k: sum(r["freshness"] == k for r in fresh) for k in ("fresh", "lagging", "stale", "unknown")}

    if any(c["status"] == "down" for c in checks):
        technical = "down"
    elif (any(c["status"] == "degraded" for c in checks) or errors_1h or issue_counts.get("regression")):
        technical = "degraded"  # an error resolved this morning must not keep the tile amber all day
    else:
        technical = "healthy"
    if not fresh:
        data = "unknown"
    elif fcounts["stale"] or fcounts["lagging"]:
        data = "degraded"
    elif fcounts["unknown"]:
        data = "unknown"  # unproven, not fine
    else:
        data = "healthy"
    overall = max((technical, data), key=lambda s: RANK[s])
    last = db.scalar(select(Deployment).order_by(Deployment.booted_at.desc()).limit(1))
    recent = db.scalars(select(SystemEvent).order_by(SystemEvent.at.desc()).limit(30))
    cfg = get_settings()
    return {"overall": overall, "technical": technical, "data_freshness": data, "checks": checks,
            "kpis": {"errors_1h": errors_1h, "errors_24h": errors_24h, "warnings_24h": warnings_24h,
                     "open_issues": sum(issue_counts.get(s, 0) for s in ("open", "investigating", "regression")),
                     "regressions": issue_counts.get("regression", 0), "failed_jobs_24h": failed_jobs,
                     "new_defect_reports": new_defects, **{f"pipelines_{k}": v for k, v in fcounts.items()}},
            "release": {"backend_sha": cfg.running_sha or None, "frontend_sha": frontend_sha, "version": __version__,
                        "environment": cfg.env, "commit_url_base": cfg.commit_url_base or None,
                        "last_deployment": ({"sha": last.sha, "booted_at": last.booted_at} if last else None)},
            "recent_events": [_event_out(e) for e in recent]}


def _event_out(e: SystemEvent, full: bool = False) -> dict:
    out = {"id": e.id, "at": e.at, "source": e.source, "level": e.level, "message": e.message, "route": e.route,
           "status_code": e.status_code, "request_id": e.request_id, "exception_type": e.exception_type,
           "release_sha": e.release_sha, "frontend_sha": e.frontend_sha, "issue_id": e.issue_id}
    if full:
        out["stack"] = e.stack
    return out


@router.get("/admin/system/health")
def health(db: Session = Depends(get_db), p: Principal = Depends(admin)):
    return {"checks": health_checks(db), "freshness": freshness(db)}


# ---------------------------------------------------------------- issues and events
def _issue_out(i: SystemIssue) -> dict:
    return {"id": i.id, "title": i.title, "source": i.source, "route": i.route, "exception_type": i.exception_type,
            "severity": i.severity, "status": i.status, "first_seen": i.first_seen, "last_seen": i.last_seen,
            "count": i.count, "assignee": i.assignee, "resolution_note": i.resolution_note,
            "resolved_at": i.resolved_at}


@router.get("/admin/system/issues")
def issues(status: str | None = None, db: Session = Depends(get_db), p: Principal = Depends(admin)):
    q = select(SystemIssue)
    if status == "active":
        q = q.where(SystemIssue.status.in_(("open", "investigating", "regression")))
    elif status:
        q = q.where(SystemIssue.status == status)
    counts = dict(db.execute(select(SystemIssue.status, func.count()).group_by(SystemIssue.status)).all())
    return {"issues": [_issue_out(i) for i in db.scalars(q.order_by(SystemIssue.last_seen.desc()).limit(200))],
            "counts": counts}


@router.get("/admin/system/issues/{issue_id}")
def issue(issue_id: str, db: Session = Depends(get_db), p: Principal = Depends(admin)):
    i = db.get(SystemIssue, issue_id)
    if i is None:
        raise HTTPException(404, "Issue not found")
    events = list(db.scalars(select(SystemEvent).where(SystemEvent.issue_id == i.id)
                             .order_by(SystemEvent.at.desc()).limit(50)))
    stack = next((e.stack for e in events if e.stack), None)
    reports = db.scalars(select(UserReport).where(UserReport.issue_id == i.id).order_by(UserReport.created_at.desc()))
    return {**_issue_out(i), "events": [_event_out(e) for e in events], "latest_stack": stack,
            "reports": [_report_out(r) for r in reports]}


class IssueUpdate(BaseModel):
    status: str | None = None
    assignee: str | None = Field(None, max_length=200)
    resolution_note: str | None = Field(None, max_length=4000)


@router.patch("/admin/system/issues/{issue_id}")
def update_issue(issue_id: str, body: IssueUpdate, db: Session = Depends(get_db), p: Principal = Depends(admin)):
    i = db.get(SystemIssue, issue_id)
    if i is None:
        raise HTTPException(404, "Issue not found")
    if body.status is not None:
        if body.status not in ISSUE_STATUSES_SETTABLE:
            raise HTTPException(422, f"status must be one of {', '.join(ISSUE_STATUSES_SETTABLE)}")
        if body.status == "resolved" and i.status != "resolved":
            i.resolved_at = _now()
        elif body.status != "resolved":
            i.resolved_at = None
        i.status = body.status
    if "assignee" in body.model_fields_set:
        i.assignee = (body.assignee or "").strip() or None
    if "resolution_note" in body.model_fields_set:
        i.resolution_note = (body.resolution_note or "").strip() or None
    db.commit()
    return _issue_out(i)


@router.get("/admin/system/events")
def events(level: str | None = None, source: str | None = None, q: str | None = Query(None, max_length=200),
           limit: int = Query(200, ge=1, le=500), db: Session = Depends(get_db), p: Principal = Depends(admin)):
    stmt = select(SystemEvent)
    if level:
        stmt = stmt.where(SystemEvent.level == level)
    if source:
        stmt = stmt.where(SystemEvent.source == source)
    if q and q.strip():
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(func.lower(SystemEvent.message).like(like), func.lower(SystemEvent.route).like(like),
                              func.lower(SystemEvent.request_id).like(like)))
    return [_event_out(e, full=True) for e in db.scalars(stmt.order_by(SystemEvent.at.desc()).limit(limit))]


@router.get("/admin/system/deployments")
def deployments(db: Session = Depends(get_db), p: Principal = Depends(admin)):
    cfg = get_settings()
    rows = db.scalars(select(Deployment).order_by(Deployment.booted_at.desc()).limit(100))
    return {"commit_url_base": cfg.commit_url_base or None, "running_sha": cfg.running_sha or None,
            "deployments": [{"sha": d.sha, "environment": d.environment, "version": d.version,
                             "booted_at": d.booted_at} for d in rows]}


# ---------------------------------------------------------------- user reports
def _report_out(r: UserReport) -> dict:
    return {"id": r.id, "created_at": r.created_at, "kind": r.kind, "category": r.category, "message": r.message,
            "page": r.page, "email": r.email, "status": r.status, "issue_id": r.issue_id, "request_id": r.request_id}


class ReportIn(BaseModel):
    kind: str = Field(pattern="^(defect|feedback)$")
    category: str | None = Field(None, max_length=40)
    message: str = Field(min_length=5, max_length=4000)
    page: str | None = Field(None, max_length=500)
    email: str | None = Field(None, max_length=200)
    request_id: str | None = Field(None, max_length=64)
    website: str | None = None  # honeypot


@router.post("/issues/report", status_code=201)
def report(body: ReportIn, request: Request, db: Session = Depends(get_db),
           p: Principal = Depends(current_principal)):
    if body.website:
        return {"ok": True}
    # Signed-in requests all arrive from the website's server, so an account is counted by its id, not its address.
    wait = throttle.hit(db, "report-ip", p.id or throttle.client_ip(request))
    if wait:
        raise HTTPException(429, "Too many reports from this address; try again later.",
                            headers={"Retry-After": str(wait)})
    issue_id = None
    if body.request_id:
        issue_id = db.scalar(select(SystemEvent.issue_id).where(SystemEvent.request_id == body.request_id,
                                                                SystemEvent.issue_id.is_not(None)).limit(1))
    db.add(UserReport(kind=body.kind, category=(body.category or "").strip() or None, message=body.message.strip(),
                      page=(body.page or "").strip() or None, email=(body.email or "").strip().lower() or None,
                      user_id=p.id, issue_id=issue_id, request_id=body.request_id))
    db.commit()
    return {"ok": True}


@router.get("/admin/system/reports")
def reports(kind: str | None = None, status: str | None = None, db: Session = Depends(get_db),
            p: Principal = Depends(admin)):
    q = select(UserReport)
    if kind:
        q = q.where(UserReport.kind == kind)
    if status:
        q = q.where(UserReport.status == status)
    counts = {f"{k}:{s}": n for k, s, n in db.execute(
        select(UserReport.kind, UserReport.status, func.count()).group_by(UserReport.kind, UserReport.status))}
    return {"reports": [_report_out(r) for r in db.scalars(q.order_by(UserReport.created_at.desc()).limit(300))],
            "counts": counts}


class ReportUpdate(BaseModel):
    status: str = Field(pattern="^(new|reviewing|resolved)$")


@router.patch("/admin/system/reports/{report_id}")
def update_report(report_id: str, body: ReportUpdate, db: Session = Depends(get_db), p: Principal = Depends(admin)):
    r = db.get(UserReport, report_id)
    if r is None:
        raise HTTPException(404, "Report not found")
    r.status = body.status
    db.commit()
    return _report_out(r)


# ---------------------------------------------------------------- frontend telemetry
class TelemetryIn(BaseModel):
    message: str = Field(min_length=1, max_length=500)
    route: str = Field(min_length=1, max_length=300)  # the API path that failed (no query string)
    status_code: int | None = None  # None = network failure
    request_id: str | None = Field(None, max_length=64)
    page: str | None = Field(None, max_length=300)
    frontend_sha: str | None = Field(None, max_length=40)


@router.post("/telemetry/frontend-error", status_code=202)
def telemetry(body: TelemetryIn, request: Request, db: Session = Depends(get_db)):
    """5xx answers and network failures of this platform's own API, as the browser saw them."""
    if body.status_code is not None and body.status_code < 500:
        return {"ok": True}  # refusals are correct behaviour, not errors
    if throttle.hit(db, "telemetry-ip", throttle.client_ip(request)):
        db.commit()
        return {"ok": True}
    db.commit()
    route = body.route.split("?")[0]
    existing = None
    if body.request_id:
        existing = db.scalar(select(SystemEvent.issue_id).where(SystemEvent.request_id == body.request_id,
                                                                SystemEvent.issue_id.is_not(None)).limit(1))
    level = "warning" if body.status_code in (None, 502, 503, 504) else "error"
    capture_event("frontend", level, f"{body.message} (page {body.page or '?'})", route=route,
                  status_code=body.status_code, request_id=body.request_id,
                  exception_type="NetworkError" if body.status_code is None else f"HTTP{body.status_code}",
                  frontend_sha=body.frontend_sha, issue_id=existing)
    return {"ok": True}
