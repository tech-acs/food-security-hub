"""Large releases go through the pipeline in bounded batches (512 MB API host), with the same results."""
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.adapters.base import CsvRecords
from app.adapters.climate import WfpHdxRainfall
from app.adapters.wfp_hdx import WfpHdxFoodPrices
from app.db import session_scope
from app.models import IngestionRun, Market, Observation, ObservationRevision
from app.pipeline import runner
from tests.test_ingestion import HEADER, FixtureAdapter, ingest, row

MONTHS = [f"2026-{m:02d}-15" for m in range(1, 8)]


@pytest.fixture()
def tiny_batches(monkeypatch):
    monkeypatch.setattr(runner, "UPSERT_BATCH", 2)
    monkeypatch.setattr(WfpHdxFoodPrices, "harmonize_batch", 3)


def test_batches_insert_revise_and_leave_unchanged_like_one_pass(db, tiny_batches):
    first = ingest(HEADER + "".join(row(d, 4900) for d in MONTHS))
    assert first["status"] == "succeeded" and first["stats"]["inserted"] == 7
    # two revisions (different batches), five unchanged, one new
    prices = [5000 if i in (1, 5) else 4900 for i in range(7)]
    second = ingest(HEADER + "".join(row(d, p) for d, p in zip(MONTHS, prices)) + row("2026-08-15", 4900))
    st = second["stats"]
    assert (st["inserted"], st["revised"], st["unchanged"], st["absent_from_release"]) == (1, 2, 5, 0)
    with session_scope() as s:
        obs = s.scalars(select(Observation).order_by(Observation.period_start)).all()
        assert [o.original_value for o in obs] == [*prices, 4900]
        assert {o.release_id for o in obs} == {second["release_id"]}
        assert ["revised_by_provider" in o.quality_flags for o in obs] == [p == 5000 for p in prices] + [False]
        assert {r.observation_id for r in s.scalars(select(ObservationRevision))} == {obs[1].id, obs[5].id}


def test_first_row_of_the_release_names_the_market_across_batches(db, tiny_batches):
    body = "".join(row(d, 4900) for d in MONTHS[:6]) + row(MONTHS[6], 4900).replace("Market 1", "Renamed")
    assert ingest(HEADER + body)["status"] == "succeeded"
    with session_scope() as s:
        assert s.scalars(select(Market.name)).all() == ["Market 1"]


def test_a_failure_in_a_later_batch_commits_nothing(db, tiny_batches, monkeypatch):
    real, calls = runner._upsert_batch, []

    def fail_third(*a, **k):
        calls.append(1)
        if len(calls) == 3:
            raise RuntimeError("stop")
        return real(*a, **k)
    monkeypatch.setattr(runner, "_upsert_batch", fail_third)
    assert ingest(HEADER + "".join(row(d, 4900) for d in MONTHS))["status"] == "failed"
    with session_scope() as s:
        assert s.scalars(select(Observation.id)).all() == []


def test_new_rows_sharing_a_key_fail_even_in_different_batches(db, tiny_batches, monkeypatch):
    real = FixtureAdapter.harmonize

    def same_key(self, *a):
        return [dict(o, record_key="k") if o["period_start"].month in (1, 7) else o for o in real(self, *a)]
    monkeypatch.setattr(FixtureAdapter, "harmonize", same_key)
    r = ingest(HEADER + "".join(row(d, 4900) for d in MONTHS))
    assert r["status"] == "failed" and "natural key" in r["error"]


def test_price_rows_can_be_read_twice_and_keep_line_numbers_across_chunks():
    body = "".join(row(d, p) for d, p in zip(MONTHS, (10, 10, "x", 10, 10, 10, 1000)))
    pr = WfpHdxFoodPrices().parse((HEADER + "#date\n" + body).encode(), "ETH")
    assert [i.rule for i in pr.issues] == ["non_numeric_value", "range_outlier"]
    assert len(pr.rows) == 6 and pr.total_rows == 7
    assert [r["_line"] for r in pr.rows if r["_flags"] == ["range_outlier"]] == [8]
    assert [r["_line"] for r in pr.rows] == [r["_line"] for r in pr.rows] == [2, 3, 5, 6, 7, 8]
    assert [(i, r["a"]) for i, r in CsvRecords(b"a\n#x\n1\n2\n3\n")] == [(2, "1"), (3, "2"), (4, "3")]


def test_csv_reader_fills_short_rows_and_refuses_a_file_it_cannot_trust():
    body = b'\xef\xbb\xbfa,b\r\n1\r\n\r\n1,"x\ny"\r\n'  # byte order mark, short row, blank line, line break in a cell
    assert list(CsvRecords(body)) == [(2, {"a": "1", "b": ""}), (3, {"a": "1", "b": "x\ny"})]
    assert list(CsvRecords(b"a,b,c\n1,2,3,4\n", usecols=lambda c: c in "ca")) == [(2, {"a": "1", "c": "3"})]
    for bad in (b"", b"a,b\n1,2,3\n", b'a,b\n1,"cut off', b"a,b\n1,\xff\n"):
        with pytest.raises(ValueError):
            list(CsvRecords(bad))


def test_crop_and_drought_files_keep_line_numbers_and_totals_across_chunks():
    """Read whole, either file stopped the job process beside the API (2026-12-29)."""
    import io
    import zipfile

    from app.adapters.climate import FaoAsisAsi
    from app.adapters.faostat_qcl import FaostatQcl
    n = 10_050  # more than one chunk of either loader
    asis = FaoAsisAsi().parse(("Indicator,ADM1_CODE,Province,Land_Type,Date,Data,Unit,Extra\n" + "".join(
        f"ASI,1,North,Cropland,2020-01-01,{'x' if i == n else 200 if i == 2 else 10},% of area with VHI below 35,unused\n"
        for i in range(2, n + 2))).encode(), "UGA")
    assert (len(asis.rows), asis.total_rows) == (n - 2, n)
    assert [(i.rule, i.row_ref) for i in asis.issues] == [("out_of_range", "line 2"), ("invalid_value", f"line {n}")]

    head = "Area Code (M49),Area,Item Code,Item Code (CPC),Item,Element Code,Element,Unit,Y1961,Y1961F,Y1961N,Y2020,Y2020F,Y2020N\n"
    body = "".join(f"'231,Ethiopia,{'?' if i == n else 56},'0112,Maize (corn),5510,Production,t,1,A,,{i},A,\n" for i in range(2, n + 2))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("Production_Africa.csv", head + body)
    qcl = FaostatQcl().parse(buf.getvalue(), "AFRICA")
    assert (len(qcl.rows), qcl.total_rows) == (n - 1, n)
    assert [(i.rule, i.row_ref) for i in qcl.issues] == [("invalid_identifier", f"line {n}")]
    assert {(r["year"], r["cpc"]) for r in qcl.rows} == {(2020, "0112")} and all(r["value"] == r["line"] for r in qcl.rows)


@pytest.mark.parametrize("adapter", [WfpHdxFoodPrices, WfpHdxRainfall])
def test_unreadable_and_changed_files_are_structural_errors(adapter):
    assert adapter().parse(b"", "ETH").structural_error
    changed = adapter().parse(b"date,other\n2026-01-01,1\n", "ETH")
    assert changed.structural_error.startswith("Schema change") and changed.total_rows == 1


def test_refresh_starts_with_the_scope_attempted_longest_ago(db, monkeypatch):
    from app.ops import jobs
    now = datetime.now(UTC)
    with session_scope() as s:
        # AGO and CAF have loaded before; CAF's latest attempt was cut off, TCD never loaded
        for scope, status, hours in (("AGO", "succeeded", 5), ("CAF", "succeeded", 90), ("CAF", "failed", 1),
                                     ("ZWE", "no_change", 80), ("TCD", "failed", 99)):
            s.add(IngestionRun(dataset_id="wfp-hdx-food-prices", scope=scope, trigger="test", status=status,
                               stats={}, log=[], started_at=now - timedelta(hours=hours)))
    seen = []
    monkeypatch.setattr(runner, "run_ingestion", lambda ds, scope, **k: seen.append(scope) or {
        "status": "no_change", "run_id": "x"})
    job = jobs.JobDef("refresh:wfp-hdx-food-prices", "refresh", timedelta(days=3), "", "wfp-hdx-food-prices")
    assert jobs._refresh(job, {}) == "succeeded" and seen == ["ZWE", "AGO", "CAF"]


def test_the_api_and_the_job_process_start_without_the_heavy_libraries():
    """Each costs tens of MB in the API and again in every job process, which share 512 MB."""
    code = ("import sys, app.main, app.cli, app.pipeline.runner; from app.adapters.base import implemented_adapters; "
            "implemented_adapters(); print(sorted({'pandas', 'numpy', 'pyarrow', 'rasterio', 'openpyxl', 'anthropic'} "
            "& set(sys.modules)))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout
    assert out.strip().splitlines()[-1] == "[]"


def test_reading_prices_does_not_load_pandas():
    """The tightest job beside the API: pandas took about 50 MB of it (2026-12-31)."""
    code = ("import sys; from app.adapters.wfp_hdx import WfpHdxFoodPrices as W; from tests.test_ingestion import HEADER, row; "
            "p = W().parse((HEADER + row('2026-01-15', 4900)).encode(), 'ETH'); "
            "print(len(list(p.rows)), 'pandas' in sys.modules)")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout
    assert out.strip().splitlines()[-1] == "1 False"


def test_visitors_arriving_together_share_one_build(db, monkeypatch):
    """Eight builds of the M1 results at once took the API to about 950 MB (2026-12-28)."""
    from app.services import food_security as fs
    from app.services import landing
    calls = Counter()

    def slow(name, result):
        def build(*_, **__):
            calls[name] += 1
            time.sleep(0.3)
            return result
        return build

    monkeypatch.setattr(fs, "_evaluate", slow("evaluate", {"x": 1}))
    monkeypatch.setattr(fs, "_overview", slow("overview", {"y": 1}))
    landing_build = slow("landing", {"z": 1})
    for cache in (fs._EVAL, fs._OVERVIEW, landing._CACHE):
        cache.clear()

    def visit(i):
        with session_scope() as s:
            return [fs.evaluate_products, fs.overview, lambda s: landing._cached(s, "map", landing_build)][i % 3](s)

    try:
        with ThreadPoolExecutor(12) as pool:
            got = list(pool.map(visit, range(12)))
    finally:
        for cache in (fs._EVAL, fs._OVERVIEW, landing._CACHE):
            cache.clear()
    assert got[:3] == [{"x": 1}, {"y": 1}, {"z": 1}] and got == got[:3] * 4
    assert calls == {"evaluate": 1, "overview": 1, "landing": 1}
