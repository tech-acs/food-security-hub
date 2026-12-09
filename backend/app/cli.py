"""Operator CLI.

  python -m app.cli seed
  python -m app.cli ingest wfp-hdx-food-prices --country ETH [--country KEN ...]
  python -m app.cli create-user --email a@b.org --name "A" --role analyst   (development only unless --force)
  python -m app.cli status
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
    cu = sub.add_parser("create-user")
    cu.add_argument("--email", required=True)
    cu.add_argument("--name", required=True)
    cu.add_argument("--role", choices=[r.value for r in Role], required=True)
    cu.add_argument("--password")
    cu.add_argument("--countries", help="comma-separated ISO3 scope")
    cu.add_argument("--restricted", action="store_true")
    cu.add_argument("--force", action="store_true", help="allow outside development")
    sub.add_parser("status")
    sub.add_parser("docs-matrix", help="regenerate docs/SOURCE_ACCESS_MATRIX.md from the database")
    we = sub.add_parser("watch-evaluate", help="evaluate documented watch rules into the analyst review queue")
    we.add_argument("--rule", action="append", help="rule id (default: all active rules)")
    we.add_argument("--country", action="append", help="ISO3 (default: all 54)")
    a = p.parse_args(argv)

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
            res = run_ingestion(a.dataset, c, trigger="cli")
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
        from app.security import hash_password
        if get_settings().is_production and not a.force:
            print("Refusing to create accounts from the CLI in production without --force", file=sys.stderr)
            return 2
        pw = a.password or secrets.token_urlsafe(12)
        with session_scope() as s:
            u = s.scalar(select(User).where(User.email == a.email.lower()))
            if u is None:
                u = User(email=a.email.lower(), name=a.name, role=a.role, password_hash=hash_password(pw))
                s.add(u)
            else:
                u.name, u.role, u.password_hash = a.name, a.role, hash_password(pw)
            u.country_scope = [c.strip().upper() for c in a.countries.split(",")] if a.countries else None
            u.can_access_restricted = a.restricted
        print(json.dumps({"email": a.email.lower(), "role": a.role, "password": pw if not a.password else "(as given)"}))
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


if __name__ == "__main__":
    sys.exit(main())
