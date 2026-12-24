"""Operations: job schedule, scheduled refresh, scheduler queue, monitoring, admin API, backup housekeeping."""
import json
import shutil
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.config import get_settings
from app.db import session_scope
from app.models import Dataset, IngestionRun, JobRun, QuarantineItem
from app.ops import backup, jobs, monitor, scheduler
from tests.test_api import make_user, token
from tests.test_ingestion import BASE, FixtureAdapter, ingest

WFP = "wfp-hdx-food-prices"


@pytest.fixture()
def backup_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "backup_dir", tmp_path / "backups")
    return tmp_path / "backups"


def use_adapter(monkeypatch, content=None, fail=None):
    import app.pipeline.runner as runner
    monkeypatch.setattr(runner, "get_adapter", lambda _ds: FixtureAdapter(
        content.encode() if content else None, fail))


def test_refresh_interval_is_clamped():
    assert jobs.refresh_interval(35) == timedelta(days=8)
    assert jobs.refresh_interval(400) == timedelta(days=30)
    assert jobs.refresh_interval(5) == timedelta(days=3)
    assert jobs.refresh_interval(None) == timedelta(days=30)


def test_first_refresh_counts_from_last_success_and_restore_test_waits_for_a_backup(client, backup_dir):
    ingest(BASE)
    with session_scope() as s:
        names = [d.name for d in jobs.job_definitions(s)]
        assert f"refresh:{WFP}" in names and {"watch", "metrics", "backup", "restore-test"} <= set(names)
        d = jobs.get_definition(s, f"refresh:{WFP}")
        last = s.get(Dataset, WFP).last_success_at
        assert jobs.next_due(s, d) == last + d.interval
        assert jobs.next_due(s, jobs.get_definition(s, "restore-test")) is None
        now = datetime.now(UTC)
        assert jobs.next_due(s, jobs.get_definition(s, "backup"), now) == now


def test_scheduled_refresh_is_idempotent_and_records_failures(client, monkeypatch, backup_dir):
    ingest(BASE)
    use_adapter(monkeypatch, BASE)
    res = jobs.run_job(f"refresh:{WFP}", trigger="schedule")
    assert res["status"] == "succeeded"
    with session_scope() as s:
        jr = s.get(JobRun, res["job_run_id"])
        assert jr.detail["runs"] == {"no_change": 1} and jr.finished_at is not None
    use_adapter(monkeypatch, fail="unavailable-network")
    res = jobs.run_job(f"refresh:{WFP}")
    assert res["status"] == "failed"
    with session_scope() as s:
        jr = s.get(JobRun, res["job_run_id"])
        assert jr.detail["problems"][0]["scope"] == "ETH"
        assert jr.error.startswith("ETH failed: ")  # the cause is on the job, so the issue list can show it
        # a failed job is retried after FAILED_RETRY_AFTER, not the full interval
        d = jobs.get_definition(s, f"refresh:{WFP}")
        assert jobs.next_due(s, d) == jr.started_at + jobs.FAILED_RETRY_AFTER


def test_watch_and_metrics_jobs(client, backup_dir):
    ingest(BASE)
    assert jobs.run_job("watch")["status"] == "succeeded"
    res = jobs.run_job("metrics")
    with session_scope() as s:
        detail = s.get(JobRun, res["job_run_id"]).detail
    assert detail["database_bytes"] > 0 and "object_store" in detail


def test_scheduler_queue_order_and_stale_runs(client, backup_dir):
    with session_scope() as s:
        s.add(JobRun(job="metrics", trigger="manual", status="requested"))
    with session_scope() as s:
        assert scheduler.pick_next(s) == ("metrics", s.scalar(select(JobRun.id).where(JobRun.status == "requested")))
        s.add(JobRun(job="watch", status="running", started_at=datetime.now(UTC) - timedelta(days=1)))
    with session_scope() as s:
        assert scheduler.pick_next(s) is None  # one job at a time
        assert scheduler.reap_stale(s) == 1
    with session_scope() as s:
        s.add(JobRun(job="watch", status="running"))
    with session_scope() as s:
        assert scheduler.reap_stale(s) == 0  # recent: may still be alive
        assert scheduler.reap_stale(s, all_running=True) == 1  # just took the lock: nothing else can be running


def test_scheduler_tick_runs_a_due_job_in_a_subprocess(client, monkeypatch, backup_dir):
    calls = []

    def fake_run(name, run_id):
        calls.append(name)
        jobs.run_job(name, job_run_id=run_id)
        return 0
    monkeypatch.setattr(scheduler, "run_subprocess", fake_run)
    with session_scope() as s:
        s.add(JobRun(job="metrics", trigger="manual", status="requested"))
    assert scheduler.tick() == "metrics"
    with session_scope() as s:
        jr = s.scalar(select(JobRun).where(JobRun.job == "metrics"))
        assert jr.status == "succeeded" and jr.trigger == "manual"


def test_source_lag_and_schema_change_suspects(client, backup_dir):
    ingest(BASE)
    with session_scope() as s:
        ds = s.get(Dataset, WFP)
        ds.expected_cadence_days = 10
        ds.last_success_at = datetime.now(UTC) - timedelta(days=15)
    with session_scope() as s:
        assert next(x for x in monitor.source_lag(s) if x["dataset_id"] == WFP)["state"] == "late"
        s.get(Dataset, WFP).last_success_at = datetime.now(UTC) - timedelta(days=25)
    with session_scope() as s:
        assert next(x for x in monitor.source_lag(s) if x["dataset_id"] == WFP)["state"] == "overdue"
        # structural failure on a scope that never loaded: not a schema-change suspect
        bad = IngestionRun(dataset_id=WFP, scope="KEN", status="quarantined")
        s.add(bad)
        s.flush()
        s.add(QuarantineItem(run_id=bad.id, dataset_id=WFP, severity="error", rule="structural", message="x"))
    with session_scope() as s:
        assert monitor.schema_change_suspects(s) == []
        # the same on a scope that loaded before: suspect
        bad = IngestionRun(dataset_id=WFP, scope="ETH", status="quarantined")
        s.add(bad)
        s.flush()
        s.add(QuarantineItem(run_id=bad.id, dataset_id=WFP, severity="error", rule="structural",
                             message="missing column usdprice"))
    with session_scope() as s:
        sus = monitor.schema_change_suspects(s)
        assert sus[0]["dataset_id"] == WFP and sus[0]["items"] == 1
        st = monitor.ops_status(s)
    areas = {i["area"] for i in st["issues"]}
    assert st["overall"] == "critical" and {"source", "schema", "backup"} <= areas



def test_partly_refreshed_source_is_reported(client, backup_dir):
    """One country succeeding must not hide the others: found in production when 42 of 46 countries were stale."""
    ingest(BASE)
    now = datetime.now(UTC)

    def ran(s, scope, days, status="succeeded"):
        at = now - timedelta(days=days)
        s.add(IngestionRun(dataset_id=WFP, scope=scope, status=status, started_at=at, finished_at=at))

    def wfp():
        with session_scope() as s:
            return next(x for x in monitor.source_lag(s) if x["dataset_id"] == WFP)
    with session_scope() as s:
        s.get(Dataset, WFP).expected_cadence_days = 35  # refreshed every 8 days
        ran(s, "KEN", 8.5)  # due, within the day of grace
        ran(s, "TUN", 20, "unavailable")  # never loaded: not expected to refresh
    x = wfp()
    assert (x["state"], x["scopes"], x["scopes_behind"]) == ("ok", 2, 0)
    assert client.get("/health").json()["monitoring"]["sources_behind"] == 0
    with session_scope() as s:
        ran(s, "NGA", 15)
        ran(s, "NGA", 1, "failed")  # an attempt that failed does not count as a refresh
        ran(s, "UGA", 12)
    x = wfp()
    assert (x["state"], x["scopes"], x["behind"]) == ("behind", 4, ["NGA", "UGA"])
    m = client.get("/health").json()["monitoring"]
    assert m["sources_late"] == 0 and m["sources_behind"] == 1
    b = m["behind"][0]
    assert (b["dataset_id"], b["scopes_behind"], b["scopes"]) == (WFP, 2, 4)
    assert "behind" not in b  # the public endpoint gives counts, not country names
    with session_scope() as s:
        issue = next(i for i in monitor.ops_status(s)["issues"] if i["subject"] == WFP)
        assert issue["severity"] == "warning" and "2 of 4" in issue["message"] and "NGA, UGA" in issue["message"]
        from app.api.system import freshness
        row = next(r for r in freshness(s) if r["dataset_id"] == WFP)
        assert row["freshness"] == "lagging" and "2 of 4" in row["reason"]
        ran(s, "NGA", 0)
        ran(s, "UGA", 0, "no_change")
    assert wfp()["state"] == "ok"


def test_ops_api_is_admin_only_and_queues_jobs(client, monkeypatch, backup_dir):
    make_user("analyst")
    make_user("admin")
    assert client.get("/api/v1/ops/status").status_code == 401
    assert client.get("/api/v1/ops/status", headers=token(client, "analyst")).status_code == 403
    h = token(client, "admin")
    st = client.get("/api/v1/ops/status", headers=h).json()
    assert {"overall", "issues", "jobs", "sources", "backups", "scheduler"} <= set(st)
    assert client.post("/api/v1/ops/jobs/metrics/run", headers=h).status_code == 409  # scheduler disabled
    monkeypatch.setattr(get_settings(), "scheduler_enabled", True)
    assert client.post("/api/v1/ops/jobs/nope/run", headers=h).status_code == 404
    r = client.post("/api/v1/ops/jobs/metrics/run", headers=h)
    assert r.status_code == 202 and r.json()["status"] == "requested"
    assert client.post("/api/v1/ops/jobs/metrics/run", headers=h).status_code == 409  # already queued
    runs = client.get("/api/v1/ops/jobs", headers=h).json()
    assert runs[0]["job"] == "metrics" and client.get(f"/api/v1/ops/jobs/{runs[0]['id']}", headers=h).status_code == 200
    assert "monitoring" in client.get("/health").json()


def _fake_set(d, ts):
    d.mkdir(parents=True, exist_ok=True)
    for name in (f"fsh-{ts}.dump", f"objects-{ts}.tar.gz"):
        (d / name).write_bytes(b"x")
    (d / f"fsh-{ts}.json").write_text(json.dumps({"timestamp": ts, "created_at": "2026-12-01T00:00:00+00:00",
                                                  "database": {"file": f"fsh-{ts}.dump", "bytes": 1},
                                                  "objects": {"file": f"objects-{ts}.tar.gz", "bytes": 1}}))


def test_backup_pruning_keeps_newest_sets(backup_dir):
    for ts in ("20261201T000000Z", "20261202T000000Z", "20261203T000000Z", "20261204T000000Z"):
        _fake_set(backup_dir, ts)
    (backup_dir / "fsh-x.dump.partial").write_bytes(b"x")
    removed = backup.prune(backup_dir, keep=2)
    assert "fsh-20261201T000000Z.dump" in removed and "fsh-x.dump.partial" in removed
    assert [m["timestamp"] for m in backup.list_sets(backup_dir)] == ["20261204T000000Z", "20261203T000000Z"]


def test_restore_test_without_backup_fails_clearly(backup_dir):
    res = backup.run_restore_test()
    assert res["passed"] is False and "No backup" in res["reason"]
    assert "+psycopg" not in backup._libpq_url()


@pytest.mark.skipif(shutil.which("pg_dump") is None, reason="PostgreSQL client tools not installed")
def test_backup_and_restore_test_round_trip(client, backup_dir):
    ingest(BASE)
    m = backup.run_backup()
    assert m["row_counts"]["observations"] == 3 and (backup_dir / m["database"]["file"]).exists()
    res = backup.run_restore_test()
    assert res["passed"], res


def test_restore_listing_skips_entries_managed_postgres_cannot_restore():
    from app.ops.backup import restorable_toc
    toc = ("4275; 0 0 COMMENT - EXTENSION postgis \n"
           "5101; 0 16390 TABLE DATA public spatial_ref_sys postgres\n"
           "5102; 0 16500 TABLE DATA public observations fsh\n"
           "5103; 0 16501 TABLE public spatial_ref_sys_notes fsh")
    assert restorable_toc(toc).splitlines() == ["5102; 0 16500 TABLE DATA public observations fsh",
                                                "5103; 0 16501 TABLE public spatial_ref_sys_notes fsh"]


def test_scratch_drop_waits_for_a_session_it_may_not_terminate(monkeypatch):
    """Managed Postgres: another role's session on the scratch DB makes DROP ... WITH (FORCE) fail until it ends."""
    import psycopg
    from app.ops import backup

    calls = []

    class Conn:
        def __init__(self, busy):
            self.busy = busy

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def execute(self, sql, params=None):
            calls.append(sql)
            if sql.startswith("DROP") and self.busy:
                self.busy -= 1
                raise psycopg.errors.InsufficientPrivilege("permission denied to terminate process")

            class R:
                def fetchone(self):
                    return (1,)
            return R()

    monkeypatch.setattr(backup.time, "sleep", lambda s: None)
    monkeypatch.setattr(backup, "_admin_conn", lambda: Conn(busy=2))
    assert backup._drop_scratch("x_restore_test") is True
    assert any("ALLOW_CONNECTIONS false" in c for c in calls)
    assert sum(c.startswith("DROP") for c in calls) == 3

    monkeypatch.setattr(backup, "_admin_conn", lambda: Conn(busy=99))
    assert backup._drop_scratch("x_restore_test", attempts=3) is False


def test_verified_single_file_source_gets_its_first_load_from_the_scheduler(client, monkeypatch, backup_dir):
    from tests.test_cadre_harmonise import FsnwgCadreHarmonise, base_rows, fixture, workbook
    ch = "fsnwg-cadre-harmonise"
    with session_scope() as s:
        assert s.get(Dataset, ch).adapter_status == "sample-verified"
        names = [d.name for d in jobs.job_definitions(s)]
        assert f"refresh:{ch}" in names  # never loaded, but one file covers every country: schedulable
        assert "refresh:ipc-api-population" not in names  # blocked sources are not
        assert jobs.next_due(s, jobs.get_definition(s, f"refresh:{ch}")) <= datetime.now(UTC)  # due now
    import app.pipeline.runner as runner
    monkeypatch.setattr(runner, "get_adapter",
                        lambda _ds: fixture(FsnwgCadreHarmonise, workbook(base_rows()), ".xlsx"))
    res = jobs.run_job(f"refresh:{ch}", trigger="schedule")
    assert res["status"] == "succeeded"
    with session_scope() as s:
        jr = s.get(JobRun, res["job_run_id"])
        assert jr.detail["first_load"] is True and jr.detail["runs"] == {"succeeded": 1}
        assert s.get(Dataset, ch).adapter_status == "operational"
