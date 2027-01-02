"""Shared readiness model: coverage counts values (reported zeros included, gap placeholders excluded), family
connection status from named components, the running state, future-dated periods and missing-data categories."""
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

from app.db import session_scope
from app.pipeline.runner import run_ingestion
from app.services import readiness as R
from app.services.status import freshness, period_status
from app.services.trade import regional_supply_briefing
from app.adapters.cadre_harmonise import FsnwgCadreHarmonise
from tests.test_cadre_harmonise import area, fixture, workbook
from tests.test_m4_pipeline_and_briefs import WHEAT, ComtradeFixture, comtrade_doc

NOW = datetime(2026, 12, 11, 12, tzinfo=UTC)


def _ds(ds_id, status, run=None, success=None):
    return {"id": ds_id, "adapter_status": status, "last_run": run, "last_success_at": success}


# ------------------------------------------------------------------ acquisition
def test_family_status_comes_from_named_components():
    both = [_ds("faostat-bulk-qcl", "operational"), _ds("faostat-api", "operational")]
    assert R.family_connection("P07", "FAOSTAT", both, NOW)["status"] == "partial"  # FS and CAHD files not yet
    every = both + [_ds("faostat-bulk-fs", "operational"), _ds("faostat-bulk-cahd", "operational")]
    assert R.family_connection("P07", "FAOSTAT", every, NOW)["status"] == "connected"
    part = R.family_connection("P01", "WFP", [_ds("wfp-hdx-food-prices", "operational")], NOW)
    assert part["status"] == "partial"  # market prices connected, HungerMap outcome feed not
    assert [(c["key"], c["status"]) for c in part["components"]] == [("market_prices", "operational"),
                                                                    ("outcomes", "planned")]
    blocked = R.family_connection("A01", "UN Comtrade", [_ds("comtrade-annual-bilateral", "blocked")], NOW)
    assert blocked["status"] == "blocked"  # blocked is never folded into planned
    assert R.family_connection("Z98", "Other", [_ds("z-one", "sample-verified")], NOW)["status"] == "sample-verified"
    assert R.family_connection("Z99", "Other", [_ds("z-planned", "planned")], NOW)["status"] == "planned"


def test_collecting_now_only_while_a_run_is_in_progress():
    recent = {"status": "running", "started_at": NOW - timedelta(minutes=20)}
    old = {"status": "running", "started_at": (NOW - timedelta(hours=9)).replace(tzinfo=None)}  # naive is UTC
    done = {"status": "succeeded", "started_at": NOW - timedelta(minutes=5)}
    r = R.family_connection("P07", "FAOSTAT", [_ds("faostat-bulk-qcl", "operational", recent),
                                               _ds("faostat-api", "operational", old)], NOW)
    assert r["running"] == ["faostat-bulk-qcl"] and r["stalled"] == ["faostat-api"]
    idle = R.family_connection("P07", "FAOSTAT", [_ds("faostat-bulk-qcl", "operational", done)], NOW)
    assert idle["running"] == [] and idle["stalled"] == []


# ------------------------------------------------------------------ evidence
def test_future_dated_period_is_never_current():
    today = date(2026, 12, 11)
    assert freshness(date(2026, 12, 31), 400, 800, today) == "future_dated"  # e.g. a year-end stock in December
    assert freshness(date(2026, 6, 30), 400, 800, today) == "current"
    assert freshness(date(2025, 1, 1), 300, 800, today) == "stale"
    assert freshness(None, 300, 800, today) == "unknown"


def test_only_a_projection_running_past_today_is_called_one():
    today = date(2027, 1, 2)
    say = lambda kind, start, end: period_status(start, end, kind, 400, 800, today)  # noqa: E731
    assert say("projection", date(2027, 2, 1), date(2027, 8, 31)) == "projection"  # to come
    assert say("projection", date(2026, 12, 1), date(2027, 3, 31)) == "projection"  # running
    assert say("projection", date(2026, 6, 1), date(2026, 8, 31)) == "current"  # over: its age decides, as for any record
    assert say("consensus_classification", date(2026, 9, 1), date(2027, 3, 31)) == "current"  # an analysis in force
    assert say("consensus_classification", date(2027, 2, 1), date(2027, 3, 31)) == "future_dated"
    assert say("official_statistic", date(2026, 1, 1), date(2027, 12, 31)) == "future_dated"


def test_coverage_says_what_a_period_past_today_holds(client, db):
    today = date.today()
    y = today.year + 1
    assert run_ingestion("fsnwg-cadre-harmonise", "AFRICA", adapter=fixture(FsnwgCadreHarmonise, workbook([
        area("NGA", "Borno", "Maiduguri", (today.year, 1, "Jan-May"), "projected", (y, 1, "Jun-Aug"), 1000,
             (400, 300, 200, 100, 0))]), ".xlsx"))["status"] == "succeeded"
    row = next(i for i in client.get("/api/v1/countries/NGA/profile").json()["indicators"]
               if i["indicator_id"] == "acute_fi_phase3plus")
    assert row["freshness"] == "projection"
    m1 = next(m for m in client.get("/api/v1/modules").json() if m["id"] == "M1")
    assert m1["coverage"]["latest_period_type"] == "projection"


def test_missing_reason_never_reads_silence_as_non_reporting():
    ds = {"a": SimpleNamespace(adapter_status="operational", blocked_reason=None),
          "b": SimpleNamespace(adapter_status="blocked", blocked_reason="licence"),
          "c": SimpleNamespace(adapter_status="planned", blocked_reason=None)}

    def run(status):
        return SimpleNamespace(status=status, started_at=NOW)
    assert R.missing_reason(["a"], ds, {("a", "ETH"): run("succeeded")}, "ETH")["category"] == "no_value_returned"
    assert R.missing_reason(["a"], ds, {("a", "AFRICA"): run("failed")}, "ETH")["category"] == "failed_retrieval"
    assert R.missing_reason(["b"], ds, {}, "ETH")["category"] == "blocked"
    assert R.missing_reason(["c"], ds, {}, "ETH")["category"] == "not_acquired"
    assert R.missing_reason(["a"], ds, {}, "ETH")["category"] == "not_acquired"
    assert R.missing_reason([], ds, {}, "ETH")["category"] == "no_source"


def _load_three_reporters():
    """ETH reports wheat; KEN's retrieval returns nothing usable (gap placeholders only); UGA reports a zero."""
    assert run_ingestion("comtrade-annual-bilateral", "ETH",
                         adapter=ComtradeFixture(comtrade_doc(WHEAT)))["status"] == "succeeded"
    assert run_ingestion("comtrade-annual-bilateral", "KEN",
                         adapter=ComtradeFixture(comtrade_doc([])))["status"] == "succeeded"
    zero = [("1001", "M", 0, 0, 0), ("1001", "X", 0, 0, 0)]
    assert run_ingestion("comtrade-annual-bilateral", "UGA",
                         adapter=ComtradeFixture(comtrade_doc(zero)))["status"] == "succeeded"
    R._COVERAGE_CACHE.clear()


def test_module_coverage_counts_values_not_placeholders(client):
    _load_three_reporters()
    m4 = client.get("/api/v1/modules/M4").json()
    iv = next(i for i in m4["indicators"] if i["id"] == "import_value")
    # Placeholders used to make every acquired reporter count; only ETH and UGA (a reported zero) hold values.
    assert iv["countries_with_data"] == 2 and iv["countries_total"] == 54
    assert iv["first_period"] == "2023-01-01" and iv["last_period"] == "2023-12-31"
    summary = next(m for m in client.get("/api/v1/modules").json() if m["id"] == "M4")
    assert summary["coverage"]["countries_with_any"] == 2

    ken = {r["indicator_id"]: r for r in client.get("/api/v1/countries/KEN/profile").json()["indicators"]}
    assert ken["import_value"]["availability"] == "missing"
    assert ken["import_value"]["missing_category"] == "no_value_returned"

    cells = {(c["iso3"], c["indicator_id"]): c for c in client.get("/api/v1/availability-matrix").json()["cells"]}
    assert cells[("UGA", "import_value")]["availability"] == "available"
    assert cells[("KEN", "import_value")]["availability"] == "missing"

    avail = client.get("/api/v1/observations?iso3=KEN&availability=available").json()
    assert avail["items"] == []
    gaps = client.get("/api/v1/observations?iso3=KEN&availability=missing").json()["items"]
    assert gaps and all(g["availability"] == "missing" for g in gaps)


def test_regional_briefing_labels_gaps_as_no_record_at_retrieval(db):
    _load_three_reporters()
    with session_scope() as s:
        b = regional_supply_briefing(s, rec="IGAD", commodity="wheat", year=2023)
    status = {r["iso3"]: r["reporting_status"] for r in b["rows"]}
    assert status["ETH"] == "reported" and status["UGA"] == "reported"  # a reported zero is a report
    assert status["KEN"] == "no_record_at_retrieval"
    assert status["SSD"] == "not_yet_acquired_by_hub"
    assert "KEN" in b["reporting_gaps"] and "SSD" in b["not_yet_acquired"]


def test_wage_series_gives_wage_terms_of_trade_not_household_affordability(db):
    cov = {"ETH": {"market_price", "wage_rate"}, "KEN": {"market_price", "household_resource", "wage_rate"},
           "UGA": {"market_price"}, "MLI": {"wage_rate"}}
    with session_scope() as s:
        pp = next(r for r in R.product_readiness(s, cov, "M3") if r["id"] == "purchasing_power")
        assert pp["countries_with_inputs"] == ["ETH", "KEN"]  # UGA has no resource series, MLI no prices
        assert pp["input_alternatives"] == [["household_resource", "wage_rate"]]
        # household resources are preferred; a wage-only country is labelled as such
        assert pp["input_basis_by_country"] == {"ETH": "wage_rate", "KEN": "household_resource"}
        assert pp["stage"] == "inputs_available"
        wage_only = next(r for r in R.product_readiness(s, {"ETH": {"market_price", "wage_rate"}}, "M3")
                         if r["id"] == "purchasing_power")
        assert wage_only["inputs_missing_everywhere"] == ["household_resource"]
        plain = next(r for r in R.product_readiness(s, cov, "M3") if r["id"] == "price_change")
        assert plain["input_alternatives"] == [] and plain["input_basis_by_country"] is None


def test_cache_key_changes_when_coverage_is_refreshed_after_the_run(db):
    """A scheduled load refreshes the coverage views after its run finished: the key must change then too."""
    from app.services import coverage as cov
    with session_scope() as s:
        before = R.data_version(s)
    with db.begin() as conn:
        cov.refresh(conn, concurrently=False)
    with session_scope() as s:
        assert R.data_version(s) != before
