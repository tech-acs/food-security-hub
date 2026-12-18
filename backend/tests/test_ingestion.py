"""Pipeline guarantees, exercised with a synthetic WFP-format fixture (test-only data)."""
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import func, select

from app.adapters.base import Acquired
from app.adapters.http import AcquisitionError
from app.adapters.wfp_hdx import WfpHdxFoodPrices
from app.db import session_scope
from app.models import Dataset, IngestionRun, Observation, ObservationRevision, ProductRun, QuarantineItem
from app.pipeline.runner import run_ingestion
from app.services.products import run_price_change

HEADER = "date,admin1,admin2,market,market_id,latitude,longitude,category,commodity,commodity_id,unit,priceflag,pricetype,currency,price,usdprice\n"


def row(d, price, market_id="1", commodity_id="67", unit="100 KG", ptype="Retail", flag="actual", cur="ETB",
        name="Maize (white)"):
    return (f"{d},Region,Zone,Market {market_id},{market_id},9.0,38.7,cereals and tubers,{name},"
            f"{commodity_id},{unit},{flag},{ptype},{cur},{price},1.0\n")


BASE = HEADER + row("2026-01-15", 4900) + row("2026-09-15", 8600) + row("2026-09-15", 300, unit="Day",
                                                                       commodity_id="900", name="Wage (casual labour)")


class FixtureAdapter(WfpHdxFoodPrices):
    """Same parsing/harmonization as production; acquisition replaced by in-memory bytes."""

    def __init__(self, content: bytes | None = None, fail: str | None = None):
        self.content, self.fail = content, fail

    def acquire(self, scope):
        if self.fail:
            raise AcquisitionError(self.fail, "Retry later.")
        return Acquired(content=self.content, source_url="test://fixture", content_type="text/csv",
                        release_label="fixture", provider_modified_at=datetime(2026, 10, 1, tzinfo=UTC),
                        license="test", provider_metadata={"dataset_source": "TEST FIXTURE"}, suffix=".csv")


def ingest(content=None, fail=None):
    return run_ingestion("wfp-hdx-food-prices", "ETH", trigger="test", adapter=FixtureAdapter(
        content.encode() if content else None, fail))


def obs_count():
    with session_scope() as s:
        return s.scalar(select(func.count()).select_from(Observation))


def test_first_ingest_standardizes_and_classifies(db):
    r = ingest(BASE)
    assert r["status"] == "succeeded" and r["stats"]["inserted"] == 3
    with session_scope() as s:
        o = s.scalar(select(Observation).where(Observation.period_start == date(2026, 9, 1),
                                               Observation.indicator_id == "market_price"))
        assert o.value == pytest.approx(86.0) and o.unit == "ETB/kg"
        assert o.original_value == 8600 and o.original_unit == "100 KG"
        assert o.period_end == date(2026, 9, 30)
        assert s.scalar(select(func.count()).select_from(Observation)
                        .where(Observation.indicator_id == "wage_rate")) == 1
        assert s.get(Dataset, "wfp-hdx-food-prices").adapter_status == "operational"


def test_identical_refresh_is_idempotent(db):
    ingest(BASE)
    r = ingest(BASE)
    assert r["status"] == "no_change"
    assert obs_count() == 3


def test_changed_release_adds_new_rows_without_duplicates(db):
    ingest(BASE)
    r = ingest(BASE + row("2026-10-15", 9000))
    assert r["status"] == "succeeded"
    assert r["stats"]["inserted"] == 1 and r["stats"]["unchanged"] == 3
    assert obs_count() == 4


def test_provider_revision_recorded_and_dependent_product_marked_stale(db):
    ingest(BASE)
    with session_scope() as s:
        run = run_price_change(s, iso3="ETH", market_id="wfp:ETH:1", commodity_id="wfp:67", price_type="retail",
                               current_period=date(2026, 9, 1), reference_period=date(2026, 1, 1))
        assert run.status == "accepted"
        assert run.outputs["percent_change"] == pytest.approx(75.5102, abs=1e-4)
        run_id = run.id
    revised = BASE.replace("2026-09-15,Region,Zone,Market 1,1,9.0,38.7,cereals and tubers,Maize (white),67,100 KG,"
                           "actual,Retail,ETB,8600", "2026-09-15,Region,Zone,Market 1,1,9.0,38.7,cereals and tubers,"
                           "Maize (white),67,100 KG,actual,Retail,ETB,8800")
    r = ingest(revised)
    assert r["stats"]["revised"] == 1 and r["stats"]["product_runs_marked_stale"] == 1
    with session_scope() as s:
        rev = s.scalar(select(ObservationRevision))
        assert rev.previous["original_value"] == 8600 and rev.current["original_value"] == 8800
        assert s.get(ProductRun, run_id).status == "stale"
    assert obs_count() == 3


def test_schema_change_quarantines_and_preserves_accepted_data(db):
    ingest(BASE)
    broken = BASE.replace("pricetype,", "price_type_renamed,")
    r = ingest(broken)
    assert r["status"] == "quarantined"
    assert "missing columns" in r["error"] and r["next_step"]
    assert obs_count() == 3
    with session_scope() as s:
        assert s.scalar(select(func.count()).select_from(QuarantineItem)
                        .where(QuarantineItem.rule == "structural")) == 1


def test_excess_row_errors_quarantine_release(db):
    bad = HEADER + row("2026-01-15", 4900) + "".join(row("not-a-date", 1) for _ in range(5))
    r = ingest(bad)
    assert r["status"] == "quarantined"
    assert obs_count() == 0


def test_failed_acquisition_preserves_data_and_gives_next_step(db):
    ingest(BASE)
    r = ingest(fail="HTTP 503 from data.humdata.org")
    assert r["status"] == "failed" and r["next_step"]
    assert obs_count() == 3
    with session_scope() as s:
        assert s.scalar(select(func.count()).select_from(IngestionRun).where(IngestionRun.status == "failed")) == 1


def test_zero_price_retained_as_observation_with_flag(db):
    ingest(HEADER + row("2026-01-15", 0))
    with session_scope() as s:
        o = s.scalar(select(Observation))
        assert o.value == 0 and o.availability == "available"
        assert "zero_value_reported" in o.quality_flags


class UnpublishedAdapter(FixtureAdapter):
    def acquire(self, scope):
        raise AcquisitionError(f"No WFP food-price dataset published on HDX for {scope}", "Check FPMA.",
                               unavailable=True)


def test_unpublished_scope_is_unavailable_not_failed(db):
    r = run_ingestion("wfp-hdx-food-prices", "SYC", trigger="test", adapter=UnpublishedAdapter())
    assert r["status"] == "unavailable" and r["next_step"]


def test_interrupted_run_is_reaped_with_next_step(db):
    from datetime import timedelta
    from app.models.common import utcnow
    from app.pipeline.runner import reap_interrupted_runs
    with session_scope() as s:
        s.add(IngestionRun(dataset_id="wfp-hdx-food-prices", scope="ETH", status="running",
                           started_at=utcnow() - timedelta(hours=3), stats={}, log=[]))
    assert reap_interrupted_runs(60) == 1
    with session_scope() as s:
        r = s.scalar(select(IngestionRun))
        assert r.status == "failed" and "Interrupted" in r.error and r.next_step


class QuotaAdapter(FixtureAdapter):
    def acquire(self, scope):
        raise AcquisitionError("Provider call quota exhausted", "Resume after reset.", 403, quota=True, retry_after="2894")


def test_quota_exhaustion_is_recorded_as_actionable_failure(db):
    ingest(BASE)
    r = run_ingestion("wfp-hdx-food-prices", "ETH", trigger="test", adapter=QuotaAdapter())
    assert r["status"] == "failed" and r["stats"]["quota_exhausted"] and r["stats"]["retry_after_seconds"] == "2894"
    assert obs_count() == 3


class NewMethodAdapter(FixtureAdapter):
    method_version = "wfp-hdx/9.9.9"


def test_revision_under_a_new_method_takes_the_new_method_version(db):
    """A value revised by a run of a newer adapter method carries that method, like the rows it did not change
    (until 2026-12-18 a revised row kept the earlier method, so the UCDP reload looked unfinished)."""
    ingest(BASE)
    revised = BASE.replace(",ETB,8600,", ",ETB,8800,")
    r = run_ingestion("wfp-hdx-food-prices", "ETH", trigger="test", adapter=NewMethodAdapter(revised.encode()))
    assert r["stats"]["revised"] == 1
    with session_scope() as s:
        methods = {o.original_value: o.method_version for o in s.scalars(select(Observation))}
    assert methods == {4900: "wfp-hdx/9.9.9", 8800: "wfp-hdx/9.9.9", 300: "wfp-hdx/9.9.9"}


def test_relabel_revised_rows_repairs_rows_left_on_an_earlier_method(db):
    """Migration 0016's repair: a revised row still labelled with an earlier method than the other rows of its
    release takes theirs; rows of other releases and other datasets are left alone."""
    from app.pipeline.runner import relabel_revised_rows
    ingest(BASE)
    revised = BASE.replace(",ETB,8600,", ",ETB,8800,")
    run_ingestion("wfp-hdx-food-prices", "ETH", trigger="test", adapter=NewMethodAdapter(revised.encode()))
    with session_scope() as s:  # recreate the state the old pipeline left
        o = s.scalar(select(Observation).where(Observation.original_value == 8800))
        o.method_version = "wfp-hdx/1.0.0"
    with session_scope() as s:
        assert relabel_revised_rows(s, ["ucdp-ged"]) == 0  # another dataset: nothing touched
        assert relabel_revised_rows(s, ["wfp-hdx-food-prices"]) == 1
    with session_scope() as s:
        assert {o.method_version for o in s.scalars(select(Observation))} == {"wfp-hdx/9.9.9"}
