"""Public data requests: the public form, and the administrators' triage queue with the two-step fulfilment
(Collect, then Send).

Requests appear on no public surface. Every effective change is appended to the request's event history with the
administrator as actor. Closing needs a resolution; the closing email carries only `message_to_requester`, never
the internal `admin_note`.
"""
import re
from datetime import UTC, date, datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import Sequence, func, or_, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import DataRequest, DataRequestEvent, Indicator, User
from app.models.common import Role
from app.registry.countries import ISO3
from app.services import data_requests as svc
from app.services import emails, mailer, throttle
from app.security import Principal, require_role

router = APIRouter(prefix="/api/v1", tags=["data requests"])
admin = require_role(Role.admin)
EMAIL_RE = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
MAX_ATTACH_BYTES = 20 * 1024 * 1024


def _opt(v):
    v = (v or "").strip() if isinstance(v, str) else v
    return v or None


class DataRequestIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    email: str = Field(min_length=3, max_length=200, pattern=EMAIL_RE)
    organization: str | None = Field(None, max_length=200)
    role_title: str | None = Field(None, max_length=200)
    country: str | None = Field(None, max_length=3)
    contact_ok: bool = True
    language: str = "en"
    topic: str | None = Field(None, max_length=80)
    indicator_ids: list[str] = Field(default_factory=list, max_length=20)
    country_codes: list[str] = Field(default_factory=list, max_length=60)
    spatial_scope: str | None = None
    time_period: str | None = Field(None, max_length=120)
    period_start: date | None = None
    period_end: date | None = None
    format_preferred: str | None = None
    description: str = Field(min_length=20, max_length=4000)
    seen_on_platform: str | None = None
    seen_link: str | None = Field(None, max_length=500)
    reason: str | None = Field(None, max_length=2000)
    needed_by: str | None = None
    website: str | None = None  # honeypot

    @field_validator("spatial_scope", "format_preferred", "seen_on_platform", "needed_by", "topic", "country",
                     mode="before")
    @classmethod
    def _blank(cls, v):
        return _opt(v)

    @field_validator("needed_by")
    @classmethod
    def _needed(cls, v):
        if v is None or v == "no_deadline":
            return v
        date.fromisoformat(v)  # raises ValueError -> 422
        return v


def _check_vocab(body: DataRequestIn) -> None:
    for field, allowed in (("spatial_scope", svc.SPATIAL), ("format_preferred", svc.FORMATS),
                           ("seen_on_platform", svc.SEEN)):
        v = getattr(body, field)
        if v is not None and v not in allowed:
            raise HTTPException(422, f"{field} must be one of {', '.join(allowed)}")
    if body.topic is not None and not re.fullmatch(r"M[1-9]|other", body.topic):
        raise HTTPException(422, "topic must be a module (M1-M9) or 'other'")
    if body.spatial_scope == "country" and not body.country_codes:
        raise HTTPException(422, "Choose at least one country for a country-level request")
    if body.period_start and body.period_end and body.period_start > body.period_end:
        raise HTTPException(422, "The period starts after it ends")


@router.post("/data-requests", status_code=201)
def submit(body: DataRequestIn, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db)):
    if body.website:
        return {"ok": True, "reference": None, "message": "Thank you."}  # a bot: store nothing, reveal nothing
    _check_vocab(body)
    codes = sorted({c.strip().upper() for c in body.country_codes if c.strip()})
    bad = [c for c in codes if c not in ISO3]
    if bad:
        raise HTTPException(422, f"Not ECA member States: {', '.join(bad)}")
    inds = list(dict.fromkeys(i.strip() for i in body.indicator_ids if i.strip()))
    names = dict(db.execute(select(Indicator.id, Indicator.name).where(Indicator.id.in_(inds))).all())
    unknown = [i for i in inds if i not in names]
    if unknown:
        raise HTTPException(422, f"Unknown indicators: {', '.join(unknown)}")
    wait = throttle.hit(db, "data-request-ip", throttle.client_ip(request))
    if wait:
        raise HTTPException(429, "Too many requests from this address; try again later.",
                            headers={"Retry-After": str(wait)})
    r = DataRequest(name=body.name.strip(), email=body.email.strip().lower(), organization=_opt(body.organization),
                    role_title=_opt(body.role_title), country=body.country.upper() if body.country else None,
                    contact_ok=body.contact_ok, language="fr" if body.language == "fr" else "en", topic=body.topic,
                    indicator_ids=inds, country_codes=codes, spatial_scope=body.spatial_scope,
                    time_period=_opt(body.time_period), period_start=body.period_start, period_end=body.period_end,
                    format_preferred=body.format_preferred, description=body.description.strip(),
                    seen_on_platform=body.seen_on_platform, seen_link=_opt(body.seen_link), reason=_opt(body.reason),
                    needed_by=body.needed_by, status="new", priority="normal")
    r.number = db.scalar(select(Sequence("data_request_number_seq").next_value()))
    r.reference = svc.reference(r.number, datetime.now(UTC).year)
    db.add(r)
    db.flush()
    svc.add_event(db, r.id, "system", "submitted", new=r.reference)
    snap = svc.snapshot(r, names)
    available = svc.availability(db, inds, codes)
    db.commit()
    admins = list(db.scalars(select(User.email).where(User.role == Role.admin.value, User.status == "active")))
    bg.add_task(mailer.send_quiet, admins, *emails.data_request_admin(snap))
    if r.contact_ok:
        bg.add_task(mailer.send_quiet, [r.email], *emails.data_request_receipt(snap))
    return {"ok": True, "id": r.id, "reference": r.reference, "already_available": available,
            "message": "Request received. Keep this reference."}


# ---------------------------------------------------------------- triage (admin)
def _overdue(r: DataRequest, today: date) -> bool:
    return r.target_date is not None and r.target_date < today and r.status != "closed"


def _row(r: DataRequest, today: date) -> dict:
    return {"id": r.id, "reference": r.reference, "created_at": r.created_at, "name": r.name, "email": r.email,
            "organization": r.organization, "topic": r.topic, "indicator_ids": r.indicator_ids,
            "country_codes": r.country_codes, "status": r.status, "resolution": r.resolution, "priority": r.priority,
            "assigned_to": r.assigned_to, "target_date": r.target_date, "needed_by": r.needed_by,
            "overdue": _overdue(r, today), "contact_ok": r.contact_ok}


@router.get("/admin/data-requests")
def list_requests(status: str | None = None, priority: str | None = None, assigned_to: str | None = None,
                  q: str | None = Query(None, max_length=200), overdue: bool = False,
                  db: Session = Depends(get_db), p: Principal = Depends(admin)):
    today = date.today()
    stmt = select(DataRequest)
    if status:
        stmt = stmt.where(DataRequest.status == status)
    if priority:
        stmt = stmt.where(DataRequest.priority == priority)
    if assigned_to:
        stmt = stmt.where(func.lower(DataRequest.assigned_to) == assigned_to.strip().lower())
    if overdue:
        stmt = stmt.where(DataRequest.target_date < today, DataRequest.status != "closed")
    if q and q.strip():
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(*(func.lower(c).like(like) for c in (
            DataRequest.name, DataRequest.email, DataRequest.organization, DataRequest.description,
            DataRequest.reference, DataRequest.time_period))))
    rows = db.scalars(stmt.order_by(DataRequest.created_at.desc()).limit(500))
    counts = dict(db.execute(select(DataRequest.status, func.count()).group_by(DataRequest.status)).all())
    n_overdue = db.scalar(select(func.count()).select_from(DataRequest).where(
        DataRequest.target_date < today, DataRequest.status != "closed")) or 0
    return {"requests": [_row(r, today) for r in rows],
            "counts": {s: counts.get(s, 0) for s in svc.STATUSES} | {"all": sum(counts.values()), "overdue": n_overdue},
            "mail_configured": mailer.configured()}


def _get(db: Session, rid: str) -> DataRequest:
    r = db.get(DataRequest, rid)
    if r is None:
        raise HTTPException(404, "Request not found")
    return r


def _run_out(r: DataRequest, run) -> dict | None:
    if run is None:
        return None
    state = svc.run_state(run)
    return {"id": run.id, "run_key": run.run_key, "state": state, "owner": run.owner,
            "requested_by": run.requested_by, "started_at": run.started_at, "finished_at": run.finished_at,
            "error": run.error or ("The collection stopped without recording a result (the process ended); "
                                   "collect again." if state == "interrupted" else None),
            "params": run.params, "files": run.files, "withheld": run.withheld,
            "sendable": state == "succeeded" and bool(run.files)}


@router.get("/admin/data-requests/{rid}")
def get_request(rid: str, db: Session = Depends(get_db), p: Principal = Depends(admin)):
    r = _get(db, rid)
    today = date.today()
    names = dict(db.execute(select(Indicator.id, Indicator.name).where(Indicator.id.in_(r.indicator_ids or []))).all())
    events = db.scalars(select(DataRequestEvent).where(DataRequestEvent.request_id == r.id)
                        .order_by(DataRequestEvent.created_at, DataRequestEvent.id))
    return {**svc.snapshot(r, names), **_row(r, today), "period_start": r.period_start, "period_end": r.period_end,
            "admin_note": r.admin_note, "message_to_requester": r.message_to_requester, "closed_at": r.closed_at,
            "already_available": svc.availability(db, r.indicator_ids or [], r.country_codes or []),
            "events": [{"at": e.created_at, "actor": e.actor, "type": e.event_type, "old": e.old_value,
                        "new": e.new_value, "note": e.note} for e in events],
            "fulfilment": _run_out(r, svc.latest_run(db, r.id)), "mail_configured": mailer.configured()}


class TriageIn(BaseModel):
    status: str | None = None
    resolution: str | None = None
    assigned_to: str | None = Field(None, max_length=200)
    priority: str | None = None
    target_date: date | None = None
    clear_target_date: bool = False
    admin_note: str | None = Field(None, max_length=8000)
    message_to_requester: str | None = Field(None, max_length=8000)


def _send_logged(request_id: str, to: list[str], subject: str, body: str, ok_event: str, fail_event: str) -> None:
    """Background sender that records delivery (not intent) in the request's history."""
    from app.db import session_scope
    sent = mailer.send_quiet(to, subject, body)
    with session_scope() as s:
        svc.add_event(s, request_id, "system", ok_event if sent else fail_event, new=", ".join(to),
                      note=None if sent else ("email is not configured" if not mailer.configured() else "the mail server refused or failed"))


@router.patch("/admin/data-requests/{rid}")
def triage(rid: str, body: TriageIn, bg: BackgroundTasks, db: Session = Depends(get_db),
           p: Principal = Depends(admin)):
    r = _get(db, rid)
    actor = p.email or p.id
    sent = body.model_fields_set
    if body.status is not None and body.status not in svc.STATUSES:
        raise HTTPException(422, f"status must be one of {', '.join(svc.STATUSES)}")
    if body.resolution is not None and body.resolution not in svc.RESOLUTIONS:
        raise HTTPException(422, f"resolution must be one of {', '.join(svc.RESOLUTIONS)}")
    if body.priority is not None and body.priority not in svc.PRIORITIES:
        raise HTTPException(422, f"priority must be one of {', '.join(svc.PRIORITIES)}")
    new_status = body.status or r.status
    closing = new_status == "closed" and r.status != "closed"
    if new_status == "closed" and not (body.resolution or (r.status == "closed" and r.resolution)):
        raise HTTPException(422, "Closing a request needs a resolution (how it ended)")
    if body.resolution is not None and new_status != "closed":
        raise HTTPException(422, "A resolution is set only when closing")
    if new_status != r.status:
        svc.add_event(db, r.id, actor, "status_changed", r.status, new_status)
        if r.status == "closed":  # reopening clears how it ended
            svc.add_event(db, r.id, actor, "resolution_cleared", r.resolution, None)
            r.resolution, r.closed_at = None, None
        r.status = new_status
    if body.resolution is not None and body.resolution != r.resolution:
        svc.add_event(db, r.id, actor, "resolution_set", r.resolution, body.resolution)
        r.resolution = body.resolution
    if closing:
        r.closed_at = datetime.now(UTC)
    if "assigned_to" in sent and _opt(body.assigned_to) != r.assigned_to:
        svc.add_event(db, r.id, actor, "assigned", r.assigned_to, _opt(body.assigned_to))
        r.assigned_to = _opt(body.assigned_to)
    if body.priority is not None and body.priority != r.priority:
        svc.add_event(db, r.id, actor, "priority_changed", r.priority, body.priority)
        r.priority = body.priority
    new_target = None if body.clear_target_date else body.target_date if "target_date" in sent else r.target_date
    if new_target != r.target_date:
        svc.add_event(db, r.id, actor, "target_date_changed", r.target_date, new_target)
        r.target_date = new_target
    if "admin_note" in sent and _opt(body.admin_note) != r.admin_note:
        svc.add_event(db, r.id, actor, "note_updated", note=_opt(body.admin_note))
        r.admin_note = _opt(body.admin_note)
    if "message_to_requester" in sent and _opt(body.message_to_requester) != r.message_to_requester:
        svc.add_event(db, r.id, actor, "message_updated", note=_opt(body.message_to_requester))
        r.message_to_requester = _opt(body.message_to_requester)
    if closing and r.contact_ok and r.resolution != "spam":
        subject, text = emails.data_request_closed(svc.snapshot(r), r.resolution, r.message_to_requester)
        svc.add_event(db, r.id, actor, "email_queued", new=r.email, note=subject)
        bg.add_task(_send_logged, r.id, [r.email], subject, text, "email_sent", "email_failed")
    db.commit()
    return get_request(rid, db, p)


# ---------------------------------------------------------------- fulfilment: collect, then send
class CollectIn(BaseModel):
    indicator_ids: list[str] | None = Field(None, max_length=20)
    country_codes: list[str] | None = Field(None, max_length=60)
    all_countries: bool = False
    start: str | None = None
    end: str | None = None


@router.post("/admin/data-requests/{rid}/fulfil", status_code=202)
def collect(rid: str, body: CollectIn, bg: BackgroundTasks, db: Session = Depends(get_db),
            p: Principal = Depends(admin)):
    r = _get(db, rid)
    try:
        params = svc.plan(db, r, body.model_dump(exclude_none=True))
        run = svc.start_run(db, r, params, p.email or p.id)
    except svc.PlanError as e:
        raise HTTPException(422, str(e)) from None
    db.commit()
    bg.add_task(svc.collect, run.id)
    return _run_out(r, run)


@router.get("/admin/data-requests/{rid}/fulfil")
def collect_status(rid: str, db: Session = Depends(get_db), p: Principal = Depends(admin)):
    r = _get(db, rid)
    return {"fulfilment": _run_out(r, svc.latest_run(db, r.id)), "mail_configured": mailer.configured()}


@router.get("/admin/data-requests/{rid}/fulfil/files/{name}")
def download(rid: str, name: str, db: Session = Depends(get_db), p: Principal = Depends(admin)):
    r = _get(db, rid)
    run = svc.latest_run(db, r.id)
    path = svc.file_path(r, run, name) if run is not None else None
    if path is None:
        raise HTTPException(404, "No such file in the latest collection")
    return FileResponse(path, media_type="text/csv; charset=utf-8", filename=name)


class SendIn(BaseModel):
    message: str | None = Field(None, max_length=8000)
    cc: list[str] = Field(default_factory=list, max_length=10)
    to: str | None = Field(None, max_length=200)  # a test send to an administrator's own address


def _sendable(db: Session, r: DataRequest):
    run = svc.latest_run(db, r.id)
    if run is None:
        raise HTTPException(409, "Nothing collected yet. Collect the files first.")
    state = svc.run_state(run)
    if state == "running":
        raise HTTPException(409, "The collection is still running")
    if state != "succeeded":
        raise HTTPException(409, "The latest collection did not finish; a partial set is never sent. Collect again.")
    if not run.files:
        raise HTTPException(409, "The latest collection produced no files")
    return run


@router.post("/admin/data-requests/{rid}/fulfil/preview")
def preview(rid: str, body: SendIn, db: Session = Depends(get_db), p: Principal = Depends(admin)):
    r = _get(db, rid)
    run = _sendable(db, r)
    subject, text = emails.fulfilment(svc.snapshot(r), run.files, run.withheld, body.message,
                                      test_for=body.to.strip().lower() if body.to else None)
    return {"to": [body.to.strip().lower()] if body.to else [r.email], "cc": body.cc, "subject": subject,
            "body": text, "attachments": [{"name": f["name"], "bytes": f["bytes"]} for f in run.files]}


@router.post("/admin/data-requests/{rid}/fulfil/send")
def send(rid: str, body: SendIn, db: Session = Depends(get_db), p: Principal = Depends(admin)):
    r = _get(db, rid)
    run = _sendable(db, r)
    test_to = body.to.strip().lower() if body.to else None
    if test_to:
        admins = set(db.scalars(select(func.lower(User.email)).where(User.role == Role.admin.value,
                                                                     User.status == "active")))
        if test_to not in admins:
            raise HTTPException(422, "A test send goes only to an administrator's own address")
    elif not r.contact_ok:
        raise HTTPException(403, "The requester did not agree to be contacted; deliver the files another way")
    cc = [c.strip().lower() for c in body.cc if c.strip()]
    if any(not re.match(EMAIL_RE, c) for c in cc):
        raise HTTPException(422, "cc must list email addresses")
    attachments = []
    for f in run.files:
        path = svc.file_path(r, run, f["name"])
        if path is None:
            raise HTTPException(409, f"{f['name']} is missing from the run folder; collect again")
        attachments.append((f["name"], path.read_bytes(), "text/csv"))
    if sum(len(a[1]) for a in attachments) > MAX_ATTACH_BYTES:
        raise HTTPException(413, "The files are too large to email (over 20 MB); download them and share a link")
    subject, text = emails.fulfilment(svc.snapshot(r), run.files, run.withheld, body.message, test_for=test_to)
    to = [test_to] if test_to else [r.email]
    try:
        mailer.send(to, subject, text, cc=cc or None, attachments=attachments)
    except mailer.MailNotConfigured:
        raise HTTPException(503, "Outgoing email is not configured: download the files and deliver them") from None
    except mailer.MailRefused as e:
        raise HTTPException(502, f"The mail server refused the message: {e}") from None
    svc.add_event(db, r.id, p.email or p.id, "fulfilment_test_sent" if test_to else "fulfilment_sent",
                  new=", ".join(to + cc), note=f"run {run.run_key}: {', '.join(f['name'] for f in run.files)}")
    db.commit()
    return {"ok": True, "sent_to": to, "cc": cc, "run_key": run.run_key}
