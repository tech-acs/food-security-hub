"""In-process scheduler.

Started with the API when FSH_SCHEDULER_ENABLED=true (or in the foreground with `python -m app.cli scheduler`).
Only one runner per database is active: it holds a PostgreSQL session advisory lock on a dedicated connection,
so extra API workers or instances stay passive. Each tick it

1. marks job runs left `running` past the timeout (a killed process) as failed,
2. starts the oldest manually requested job, otherwise the most overdue scheduled job,
3. runs it as a subprocess (`python -m app.cli run-job NAME --job-run-id ID`) and waits for it,

one job at a time, so a large refresh never competes with another job for the instance's memory.
"""
from __future__ import annotations

import logging
import subprocess
import sys
import threading
from datetime import UTC, datetime, timedelta

import psycopg
from sqlalchemy import select, text

from app.config import get_settings
from app.db import session_scope
from app.models import JobRun
from app.ops import jobs

log = logging.getLogger("fsh.scheduler")
LOCK_KEY = 0x46534801  # "FSH" + 1: one scheduler per database
ORDER = {"refresh": 0, "watch": 1, "metrics": 2, "backup": 3, "restore-test": 4}

_state = {"active": False, "last_tick": None, "current_job": None, "started_at": None}


def _now() -> datetime:
    return datetime.now(UTC)


def scheduler_state(s=None) -> dict:
    cfg = get_settings()
    out = {"enabled": cfg.scheduler_enabled, "this_process_active": _state["active"],
           "last_tick": _state["last_tick"], "current_job": _state["current_job"]}
    if s is not None:
        held = s.execute(text("select count(*) from pg_locks where locktype = 'advisory' and granted "
                              "and ((classid::bigint << 32) | objid::bigint) = :k"), {"k": LOCK_KEY}).scalar()
        out["active_somewhere"] = bool(held)
    return out


def reap_stale(s, now: datetime | None = None, all_running: bool = False) -> int:
    """Fail runs left `running` by a dead process. With all_running (just took the lock: no live runner can
    exist) every running row is stale; otherwise only those past the job timeout."""
    now = now or _now()
    cutoff = now if all_running else now - timedelta(minutes=get_settings().job_timeout_minutes + 10)
    n = 0
    for jr in s.scalars(select(JobRun).where(JobRun.status == "running", JobRun.started_at < cutoff)):
        jr.status, jr.finished_at = "failed", now
        jr.error = "Interrupted: the job process stopped without recording a result (restart or timeout)."
        n += 1
    return n


def pick_next(s, now: datetime | None = None) -> tuple[str, str | None] | None:
    """(job name, requested JobRun id) to run next, or None."""
    now = now or _now()
    if s.scalar(select(JobRun.id).where(JobRun.status == "running").limit(1)):
        return None  # one at a time
    req = s.scalar(select(JobRun).where(JobRun.status == "requested").order_by(JobRun.started_at).limit(1))
    if req is not None:
        return req.job, req.id
    due = []
    for d in jobs.job_definitions(s):
        nd = jobs.next_due(s, d, now)
        if nd is not None and nd <= now:
            due.append((ORDER.get(d.kind, 9), nd, d.name))
    if not due:
        return None
    due.sort()
    return due[0][2], None


def run_subprocess(name: str, job_run_id: str) -> int:
    cfg = get_settings()
    _state["current_job"] = name
    try:
        p = subprocess.run([sys.executable, "-m", "app.cli", "run-job", name, "--job-run-id", job_run_id,
                            "--trigger", "schedule"], capture_output=True, text=True,
                           timeout=cfg.job_timeout_minutes * 60)
        code, tail = p.returncode, (p.stdout[-1500:] + "\n" + p.stderr[-2500:]).strip()
    except subprocess.TimeoutExpired as e:
        code, tail = -1, f"Timed out after {cfg.job_timeout_minutes} min. {str(e.stderr or '')[-1500:]}"
    finally:
        _state["current_job"] = None
    with session_scope() as s:
        jr = s.get(JobRun, job_run_id)
        jr.log_tail = tail[-4000:] if tail else None
        if jr.status in ("running", "requested"):  # the child died before recording its result
            jr.status, jr.finished_at = "failed", _now()
            jr.error = jr.error or ("Job process killed (signal 9), most likely out of memory" if code == -9
                                    else f"Job process exited with code {code}")
    return code


def tick() -> str | None:
    _state["last_tick"] = _now()
    with session_scope() as s:
        reap_stale(s)
        nxt = pick_next(s)
        if nxt is None:
            return None
        name, req_id = nxt
        jr = s.get(JobRun, req_id) if req_id else None
        if jr is None:
            jr = JobRun(job=name, trigger="schedule")
            s.add(jr)
        jr.status, jr.started_at = "running", _now()
        s.flush()
        run_id = jr.id
    log.info("starting job %s (%s)", name, run_id)
    code = run_subprocess(name, run_id)
    log.info("job %s finished with exit code %s", name, code)
    return name


class Scheduler(threading.Thread):
    def __init__(self):
        super().__init__(name="fsh-scheduler", daemon=True)
        self.stop_event = threading.Event()
        self._lock_conn = None

    def _hold_lock(self) -> bool:
        from app.ops.backup import _libpq_url
        try:
            if self._lock_conn is None or self._lock_conn.closed:
                self._lock_conn = psycopg.connect(_libpq_url(), autocommit=True)
                got = self._lock_conn.execute("select pg_try_advisory_lock(%s)", (LOCK_KEY,)).fetchone()[0]
                if not got:
                    self._lock_conn.close()
                    self._lock_conn = None
                    return False
                with session_scope() as s:
                    n = reap_stale(s, all_running=True)
                if n:
                    log.warning("marked %s interrupted job run(s) as failed", n)
            else:
                self._lock_conn.execute("select 1")  # still alive (the lock lives as long as this session)
            return True
        except psycopg.Error:
            self._lock_conn = None
            return False

    def run(self):
        _state["started_at"] = _now()
        tick_s = get_settings().scheduler_tick_seconds
        while not self.stop_event.is_set():
            try:
                _state["active"] = self._hold_lock()
                if _state["active"]:
                    while tick() and not self.stop_event.is_set():
                        pass  # run due jobs back to back
                else:
                    _state["last_tick"] = _now()
            except Exception:  # noqa: BLE001  (the loop must survive a database outage)
                log.exception("scheduler tick failed")
            self.stop_event.wait(tick_s)
        if self._lock_conn is not None:
            self._lock_conn.close()
        _state["active"] = False

    def stop(self):
        self.stop_event.set()


_instance: Scheduler | None = None


def start() -> Scheduler | None:
    global _instance
    if not get_settings().scheduler_enabled or _instance is not None:
        return _instance
    _instance = Scheduler()
    _instance.start()
    log.info("scheduler started")
    return _instance


def stop() -> None:
    global _instance
    if _instance is not None:
        _instance.stop()
        _instance = None
