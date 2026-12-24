"""Operator CLI.

  python -m app.cli seed
  python -m app.cli ingest wfp-hdx-food-prices --country ETH [--country KEN ...]
  python -m app.cli create-user --email a@b.org --name "A" --role analyst   (development only unless --force)
  python -m app.cli approve-user --email a@b.org [--force]   approve a pending account (confirmed address, or --force)
  python -m app.cli set-user-status --email a@b.org --status disabled|active
  python -m app.cli status
  python -m app.cli jobs                       schedule, last result and next due time of every job
  python -m app.cli run-job watch              run one job now (refresh:<dataset>, watch, metrics, backup, restore-test)
  python -m app.cli ops-status                 monitoring summary (source lag, failures, storage, backups)
  python -m app.cli scheduler                  run the scheduler in the foreground (normally started with the API)
"""
import argparse
import json
import logging
import secrets
import sys
import time

from sqlalchemy import func, select

from app.config import get_settings
from app.db import session_scope
from app.models import Dataset, IngestionRun, Observation, User
from app.models.common import Role
from app.registry.seed import seed_reference


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    p = argparse.ArgumentParser(prog="fsh")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("seed")
    ing = sub.add_parser("ingest")
    ing.add_argument("dataset")
    ing.add_argument("--country", action="append", required=True)
    ing.add_argument("--trigger", default="cli", help=argparse.SUPPRESS)
    ing.add_argument("--actor", default=None, help=argparse.SUPPRESS)
    cu = sub.add_parser("create-user")
    cu.add_argument("--email", required=True)
    cu.add_argument("--name", required=True)
    cu.add_argument("--role", choices=[r.value for r in Role], required=True)
    cu.add_argument("--password")
    cu.add_argument("--countries", help="comma-separated ISO3 scope")
    cu.add_argument("--restricted", action="store_true")
    cu.add_argument("--force", action="store_true", help="allow outside development")
    au = sub.add_parser("approve-user", help="approve a pending account (audited)")
    au.add_argument("--email", required=True)
    au.add_argument("--force", action="store_true", help="approve even though the address is not confirmed")
    su = sub.add_parser("set-user-status", help="disable or reactivate an account (audited)")
    su.add_argument("--email", required=True)
    su.add_argument("--status", choices=["active", "disabled"], required=True)
    sub.add_parser("status")
    sub.add_parser("docs-matrix", help="regenerate docs/SOURCE_ACCESS_MATRIX.md from the database")
    we = sub.add_parser("watch-evaluate", help="evaluate documented watch rules into the analyst review queue")
    we.add_argument("--rule", action="append", help="rule id (default: all active rules)")
    we.add_argument("--country", action="append", help="ISO3 (default: all 54)")
    rj = sub.add_parser("run-job", help="run one operational job now and record it")
    rj.add_argument("name")
    rj.add_argument("--job-run-id", help=argparse.SUPPRESS)
    rj.add_argument("--trigger", default="cli", help=argparse.SUPPRESS)
    sub.add_parser("jobs", help="list jobs with their schedule and last result")
    sub.add_parser("ops-status", help="monitoring summary as JSON")
    sub.add_parser("scheduler", help="run the scheduler loop in the foreground")
    a = p.parse_args(argv)

    if a.cmd == "run-job":
        from app.ops.jobs import run_job, yield_to_api_when_out_of_memory
        yield_to_api_when_out_of_memory()
        res = run_job(a.name, trigger=a.trigger, job_run_id=a.job_run_id)
        print(json.dumps(res, default=str), flush=True)
        return 0 if res["status"] in ("succeeded", "skipped") else 1
    if a.cmd == "jobs":
        from app.ops.jobs import schedule_overview
        with session_scope() as s:
            for j in schedule_overview(s):
                every = f"every {j['interval_hours'] / 24:g} d" if j["interval_hours"] else "manual"
                print(f"{j['job']:36} {every:13} last={j['last_status'] or '-':9} "
                      f"{str(j['last_started_at'] or '')[:16]:16} next={str(j['next_due_at'] or '')[:16]}"
                      f"{'  DUE' if j['overdue'] else ''}{'  RUNNING' if j['active'] else ''}")
        return 0
    if a.cmd == "ops-status":
        from app.ops.monitor import ops_status
        with session_scope() as s:
            st = ops_status(s)
        print(json.dumps({k: st[k] for k in ("overall", "issues", "scheduler", "sources", "backups")}, default=str,
                         indent=2))
        return 0
    if a.cmd == "scheduler":
        from app.ops.scheduler import Scheduler
        sch = Scheduler()
        try:
            sch.run()
        except KeyboardInterrupt:
            sch.stop()
        return 0

    if a.cmd == "watch-evaluate":
        from app.registry.countries import ISO3
        from app.services import watch
        rules = a.rule or [r for r, d in watch.RULES.items() if not d.get("inactive_reason")]
        t0 = time.perf_counter()
        with session_scope() as s:
            stats = watch.evaluate(s, rules, [c.upper() for c in a.country] if a.country else sorted(ISO3))
        stats["seconds"] = round(time.perf_counter() - t0, 1)
        print(json.dumps(stats))
        return 0
    if a.cmd == "seed":
        with session_scope() as s:
            print(json.dumps(seed_reference(s)))
    elif a.cmd == "ingest":
        from app.pipeline.runner import reap_interrupted_runs, run_ingestion
        reaped = reap_interrupted_runs()
        if reaped:
            print(json.dumps({"reaped_interrupted_runs": reaped}))
        code = 0
        countries = [c.upper() for c in a.country]
        for i, c in enumerate(countries):
            t0 = time.perf_counter()
            res = run_ingestion(a.dataset, c, trigger=a.trigger, actor_id=a.actor)
            res["seconds"] = round(time.perf_counter() - t0, 1)
            res["stats"] = {k: v for k, v in (res.get("stats") or {}).items() if k != "trace"}
            print(json.dumps(res, default=str), flush=True)
            code |= res["status"] in ("failed", "quarantined")
            if res["stats"].get("quota_exhausted"):  # circuit breaker: never spend calls that must fail
                print(json.dumps({"stopped": "provider quota exhausted", "retry_after_seconds":
                                  res["stats"].get("retry_after_seconds"), "not_attempted": countries[i + 1:]}),
                      flush=True)
                break
        return code
    elif a.cmd == "create-user":
        from datetime import UTC, datetime

        from app.security import hash_password, mark_password_changed
        if get_settings().is_production and not a.force:
            print("Refusing to create accounts from the CLI in production without --force", file=sys.stderr)
            return 2
        pw = a.password or secrets.token_urlsafe(12)
        with session_scope() as s:
            u = s.scalar(select(User).where(User.email == a.email.lower()))
            if u is not None and u.role == Role.admin.value and a.role != Role.admin.value and u.status == "active" \
                    and _other_active_admins(s, u.id) == 0:
                print("Refusing: this is the last active administrator", file=sys.stderr)
                return 2
            created = u is None
            if u is None:
                now = datetime.now(UTC)
                u = User(email=a.email.lower(), name=a.name, role=a.role, password_hash=hash_password(pw),
                         status="active", email_verified_at=now, approved_at=now)
                s.add(u)
            else:
                u.name, u.role = a.name, a.role
                mark_password_changed(u, pw, must_change=False)  # also ends the account's sessions
            u.country_scope = [c.strip().upper() for c in a.countries.split(",")] if a.countries else None
            u.can_access_restricted = a.restricted
            s.flush()
            _cli_audit(s, "user.created" if created else "user.updated", u, {"role": a.role, "password": "set"})
        print(json.dumps({"email": a.email.lower(), "role": a.role, "password": pw if not a.password else "(as given)"}))
    elif a.cmd in ("approve-user", "set-user-status"):
        from datetime import UTC, datetime

        from app.security import bump_session_version
        with session_scope() as s:
            u = s.scalar(select(User).where(func.lower(User.email) == a.email.strip().lower()))
            if u is None:
                print("No account with this address", file=sys.stderr)
                return 2
            target = "active" if a.cmd == "approve-user" else a.status
            if a.cmd == "approve-user" and u.status != "pending":
                print(f"Not pending (status {u.status})", file=sys.stderr)
                return 2
            if a.cmd == "approve-user" and u.email_verified_at is None and not a.force:
                print("Refusing: the address is not confirmed. Use --force only if you know who controls it.",
                      file=sys.stderr)
                return 2
            if target != "active" and u.role == Role.admin.value and u.status == "active" \
                    and _other_active_admins(s, u.id) == 0:
                print("Refusing: this is the last active administrator", file=sys.stderr)
                return 2
            if target == u.status:
                print(json.dumps({"email": u.email, "status": u.status, "changed": False}))
                return 0
            action = ("user.approved" if u.status == "pending" and target == "active" else
                      "user.disabled" if target == "disabled" else "user.reactivated")
            _cli_audit(s, action, u, {"from": u.status, "to": target, "forced": bool(getattr(a, "force", False))})
            if u.status == "pending" and target == "active":
                u.approved_at = datetime.now(UTC)
            u.status = target
            bump_session_version(u)
            print(json.dumps({"email": u.email, "status": u.status, "changed": True}))
    elif a.cmd == "status":
        with session_scope() as s:
            for d in s.scalars(select(Dataset).order_by(Dataset.family_id)):
                n = s.scalar(select(func.count()).select_from(Observation).where(Observation.dataset_id == d.id))
                print(f"{d.family_id:4} {d.id:32} {d.adapter_status:16} obs={n}")
            for r in s.scalars(select(IngestionRun).order_by(IngestionRun.started_at.desc()).limit(5)):
                print(r.started_at, r.dataset_id, r.scope, r.status)
    elif a.cmd == "docs-matrix":
        from app.config import REPO_ROOT
        from app.models import SourceFamily
        lines = ["# Source access matrix", "",
                 "Generated from the database by `python -m app.cli docs-matrix`; do not edit by hand.", "",
                 "Adapter status: planned (registered only), sample-verified (a bounded real request succeeded), "
                 "operational (adapter implemented and a recorded successful run), blocked (see reason).", "",
                 "| Family | Dataset | Modules | Access mode | Auth | Licence / reuse | Status | Obs | Blocked reason / next step |",
                 "|---|---|---|---|---|---|---|---|---|"]
        with session_scope() as s:
            fams = {f.id: f for f in s.scalars(select(SourceFamily))}
            for d in s.scalars(select(Dataset).order_by(Dataset.family_id, Dataset.id)):
                n = s.scalar(select(func.count()).select_from(Observation).where(Observation.dataset_id == d.id))
                note = (d.blocked_reason + " Next: " if d.blocked_reason else "") + (d.next_step or "")
                lines.append(f"| {d.family_id} {fams[d.family_id].name} | `{d.id}` | {', '.join(d.modules or [])} | "
                             f"{d.access_mode} | {'yes' if d.auth_required else 'no'} | {d.license or 'to confirm'} / "
                             f"{d.redistribution} | **{d.adapter_status}** | {n:,} | {note.strip()} |")
            runs = s.execute(select(IngestionRun.status, func.count(func.distinct(IngestionRun.scope)))
                             .where(IngestionRun.dataset_id == "wfp-hdx-food-prices").group_by(IngestionRun.status)).all()
        lines += ["", "## WFP/HDX price ingestion by run status (distinct countries)", ""]
        lines += [f"- {st}: {n}" for st, n in runs]
        out = REPO_ROOT / "docs" / "SOURCE_ACCESS_MATRIX.md"
        out.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"wrote {out}")
    return 0


def _cli_actor() -> str:
    import getpass
    try:
        return f"cli:{getpass.getuser()}"[:64]
    except Exception:  # noqa: BLE001
        return "cli:unknown"


def _cli_audit(s, action: str, u: User, detail: dict) -> None:
    """The CLI is the one path outside the console; it audits every change like the console does."""
    from app.models import AuditEvent
    s.add(AuditEvent(actor_id=_cli_actor(), actor_role="cli", action=action, entity_type="user", entity_id=u.id,
                     detail=detail))


def _other_active_admins(s, user_id: str) -> int:
    return s.scalar(select(func.count()).select_from(User).where(
        User.role == Role.admin.value, User.status == "active", User.id != user_id)) or 0


if __name__ == "__main__":
    sys.exit(main())
