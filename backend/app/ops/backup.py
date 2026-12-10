"""Backups and the restore test.

A backup set, written to FSH_BACKUP_DIR (on Render: the /data disk), is three files sharing a timestamp:
  fsh-<ts>.dump          pg_dump custom format of the whole database (accounts and workflow records included)
  objects-<ts>.tar.gz    the write-once object store (source snapshots, published exports)
  fsh-<ts>.json          manifest: sizes, SHA-256 checksums, exact row counts of key tables, migration version
The newest FSH_BACKUP_KEEP sets are kept. The backup disk is not off-site: copy sets elsewhere (docs/DEPLOYMENT.md).

The restore test restores the newest set into a scratch database `<db>_restore_test` on the same server,
compares the row counts with the manifest, checks that every source release's snapshot is in the object
archive, and drops the scratch database. It never touches the live database.
"""
from __future__ import annotations

import hashlib
import json
import logging
import shutil
import re
import subprocess
import tarfile
import time
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.config import get_settings
from app.db import get_engine

log = logging.getLogger("fsh.backup")
KEY_TABLES = ("observations", "source_releases", "ingestion_runs", "datasets", "markets", "users", "briefs",
              "brief_versions", "publications", "decision_records", "action_items", "watch_alerts", "job_runs")
SCRATCH_SUFFIX = "_restore_test"


def _libpq_url(database: str | None = None) -> str:
    url = make_url(get_settings().database_url).set(drivername="postgresql")
    if database:
        url = url.set(database=database)
    return url.render_as_string(hide_password=False)


def _server_major() -> int | None:
    try:
        with psycopg.connect(_libpq_url(), connect_timeout=15) as c:
            return int(c.execute("show server_version_num").fetchone()[0]) // 10000
    except Exception:  # noqa: BLE001 - fall back to whichever client is on PATH
        return None


def _pg_tool(name: str) -> str:
    """The client tool matching the server's major version when installed (Debian/PGDG layout), else PATH.

    A newer pg_restore emits settings an older server rejects (v17 sends `SET transaction_timeout`, which
    a v16 server does not know), so the restore test must use the server's own major version."""
    major = _server_major()
    if major:
        versioned = Path(f"/usr/lib/postgresql/{major}/bin/{name}")
        if versioned.exists():
            return str(versioned)
    path = shutil.which(name)
    if path is None:
        raise RuntimeError(f"{name} not found: install the PostgreSQL client tools (postgresql-client-<server major>)")
    return path


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _run(cmd: list[str], timeout_s: int) -> subprocess.CompletedProcess:
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s)
    if p.returncode != 0:
        # never echo the connection string (it carries the password)
        raise RuntimeError(f"{Path(cmd[0]).name} exited {p.returncode}: {p.stderr.strip()[-800:]}")
    return p


def table_counts(conn) -> dict:
    out = {}
    for t in KEY_TABLES:
        exists = conn.execute(text("select to_regclass(:t)"), {"t": f"public.{t}"}).scalar()
        out[t] = conn.execute(text(f'select count(*) from "{t}"')).scalar() if exists else None
    return out


def list_sets(backup_dir: Path | None = None) -> list[dict]:
    d = backup_dir or get_settings().backup_dir
    sets = []
    for m in sorted(d.glob("fsh-*.json"), reverse=True):
        try:
            sets.append(json.loads(m.read_text(encoding="utf-8")) | {"manifest": m.name})
        except (OSError, ValueError):
            continue
    return sets


def prune(backup_dir: Path, keep: int) -> list[str]:
    removed = []
    for m in sorted(backup_dir.glob("fsh-*.json"), reverse=True)[max(1, keep):]:
        ts = m.stem.removeprefix("fsh-")
        for f in (m, backup_dir / f"fsh-{ts}.dump", backup_dir / f"objects-{ts}.tar.gz"):
            if f.exists():
                f.unlink()
                removed.append(f.name)
    for stray in backup_dir.glob("*.partial"):  # an interrupted earlier backup
        stray.unlink()
        removed.append(stray.name)
    return removed


def run_backup() -> dict:
    cfg = get_settings()
    cfg.backup_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    dump, objects = cfg.backup_dir / f"fsh-{ts}.dump", cfg.backup_dir / f"objects-{ts}.tar.gz"
    t0 = time.perf_counter()
    with get_engine().connect() as conn:
        counts = table_counts(conn)
        migration = conn.execute(text("select version_num from alembic_version")).scalar()
    partial = dump.with_suffix(".dump.partial")
    _run([_pg_tool("pg_dump"), "--format=custom", "--no-owner", "--no-acl", "--file", str(partial),
          "--dbname", _libpq_url()], timeout_s=cfg.job_timeout_minutes * 60)
    toc = _run([_pg_tool("pg_restore"), "--list", str(partial)], timeout_s=600).stdout
    partial.rename(dump)
    t_db = time.perf_counter()
    partial = objects.with_suffix(".gz.partial")
    n_files = 0
    with tarfile.open(partial, "w:gz") as tar:
        if cfg.object_store_dir.exists():
            for f in sorted(cfg.object_store_dir.rglob("*")):
                if f.is_file():
                    tar.add(f, arcname=f.relative_to(cfg.object_store_dir).as_posix())
                    n_files += 1
    partial.rename(objects)
    manifest = {
        "created_at": datetime.now(UTC).isoformat(), "timestamp": ts, "migration": migration,
        "database": {"file": dump.name, "bytes": dump.stat().st_size, "sha256": _sha256(dump),
                     "toc_entries": sum(1 for line in toc.splitlines() if line and not line.startswith(";"))},
        "objects": {"file": objects.name, "bytes": objects.stat().st_size, "sha256": _sha256(objects),
                    "files": n_files},
        "row_counts": counts,
        "seconds": {"database": round(t_db - t0, 1), "total": round(time.perf_counter() - t0, 1)},
    }
    (cfg.backup_dir / f"fsh-{ts}.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    manifest["pruned"] = prune(cfg.backup_dir, cfg.backup_keep)
    return manifest


# Entries a non-superuser cannot restore on managed Postgres, and that the target recreates by itself:
# extension comments, and the PostGIS `spatial_ref_sys` rows that `CREATE EXTENSION postgis` installs
# (the hub uses only SRID 4326 and adds no custom reference systems).
_SKIP_TOC = (re.compile(r"\bCOMMENT - EXTENSION\b"), re.compile(r"\bTABLE DATA \S+ spatial_ref_sys\b"))


def restorable_toc(toc: str) -> str:
    """A `pg_restore --list` listing without the entries in `_SKIP_TOC` (for `pg_restore -L`)."""
    return "\n".join(line for line in toc.splitlines() if not any(p.search(line) for p in _SKIP_TOC))


def _admin_conn():
    return psycopg.connect(_libpq_url(), autocommit=True)


def _drop_scratch(scratch: str, attempts: int = 12, wait_s: float = 10.0) -> bool:
    """Drop the scratch database; True when it is gone.

    On managed Postgres another role (the provider's monitoring) may hold a session on the new database, and
    `WITH (FORCE)` may not terminate it. New connections are refused first, then the drop is retried until
    that session has ended.
    """
    with _admin_conn() as c:
        if c.execute("select 1 from pg_database where datname = %s", (scratch,)).fetchone() is None:
            return True
        try:
            c.execute(f'ALTER DATABASE "{scratch}" ALLOW_CONNECTIONS false')
        except psycopg.Error as e:
            log.warning("could not block connections to %s: %s", scratch, e)
        for i in range(attempts):
            try:
                c.execute(f'DROP DATABASE IF EXISTS "{scratch}" WITH (FORCE)')
                return True
            except (psycopg.errors.InsufficientPrivilege, psycopg.errors.ObjectInUse) as e:
                log.info("scratch database busy (%s); retry %d of %d", type(e).__name__, i + 1, attempts)
                time.sleep(wait_s)
    return False


def run_restore_test() -> dict:
    cfg = get_settings()
    sets = list_sets()
    if not sets:
        return {"passed": False, "reason": "No backup set found; run the backup job first."}
    m = sets[0]
    dump, objects = cfg.backup_dir / m["database"]["file"], cfg.backup_dir / m["objects"]["file"]
    out: dict = {"backup": m["timestamp"], "checks": {}}
    t0 = time.perf_counter()
    out["checks"]["database_checksum"] = _sha256(dump) == m["database"]["sha256"]
    out["checks"]["objects_checksum"] = _sha256(objects) == m["objects"]["sha256"]
    if not (out["checks"]["database_checksum"] and out["checks"]["objects_checksum"]):
        return out | {"passed": False, "reason": "Backup file checksum mismatch"}

    live = make_url(get_settings().database_url).database
    scratch = f"{live}{SCRATCH_SUFFIX}"
    if scratch == live or not scratch.endswith(SCRATCH_SUFFIX):  # defensive: never restore over the live database
        raise RuntimeError("Refusing: scratch database name equals the live database")
    toc = _run([_pg_tool("pg_restore"), "--list", str(dump)], timeout_s=600).stdout
    listing = cfg.backup_dir / f"restore-{m['timestamp']}.list"
    listing.write_text(restorable_toc(toc), encoding="utf-8")
    if not _drop_scratch(scratch):
        raise RuntimeError(f"A previous scratch database {scratch} is still in use and could not be dropped")
    with _admin_conn() as c:
        c.execute(f'CREATE DATABASE "{scratch}"')
    try:
        t_r = time.perf_counter()
        _run([_pg_tool("pg_restore"), "--no-owner", "--no-acl", "--exit-on-error", "-L", str(listing),
              "--dbname", _libpq_url(scratch), str(dump)], timeout_s=cfg.job_timeout_minutes * 60)
        out["restore_seconds"] = round(time.perf_counter() - t_r, 1)
        with psycopg.connect(_libpq_url(scratch)) as c:
            restored = {}
            for t in KEY_TABLES:
                exists = c.execute("select to_regclass(%s)", (f"public.{t}",)).fetchone()[0]
                restored[t] = c.execute(f'select count(*) from "{t}"').fetchone()[0] if exists else None
            keys = [r[0] for r in c.execute("select object_key from source_releases where object_key is not null")]
            migration = c.execute("select version_num from alembic_version").fetchone()[0]
        mismatches = {t: {"backup": m["row_counts"].get(t), "restored": n}
                      for t, n in restored.items() if m["row_counts"].get(t) != n}
        out["checks"]["row_counts_match"] = not mismatches
        out["checks"]["migration_matches"] = migration == m["migration"]
        if mismatches:
            out["mismatches"] = mismatches
        with tarfile.open(objects, "r:gz") as tar:
            members = {i.name for i in tar.getmembers() if i.isfile()}
        missing = [k for k in keys if k not in members]
        out["checks"]["object_files_match_manifest"] = len(members) == m["objects"]["files"]
        out["checks"]["release_snapshots_present"] = not missing
        if missing:
            out["missing_snapshots"] = missing[:20]
        out["restored_counts"] = restored
    finally:
        listing.unlink(missing_ok=True)
        # A failed clean-up must not hide the restore result; monitoring reports the leftover database.
        out["scratch_dropped"] = _drop_scratch(scratch)
        out["scratch_database"] = scratch
    out["seconds"] = round(time.perf_counter() - t0, 1)
    out["passed"] = all(out["checks"].values())
    return out
