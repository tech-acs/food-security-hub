from datetime import date

import pytest

from app.analytics.prices import PriceObs, price_pressure
from app.analytics.trade import PartnerFlow, Scenario, import_bill_sensitivity, import_dependence, supplier_concentration


def F(iso, v, group=False):
    return PartnerFlow(f"o-{iso}", iso, iso, v, group)


def test_hhi_two_equal_suppliers():
    r = supplier_concentration([F("WLD", 100), F("RUS", 50), F("UKR", 50)], "value")
    assert r["eligible"] and r["outputs"]["hhi"] == 5000.0 and r["outputs"]["band"] == "highly concentrated"
    assert r["outputs"]["partner_coverage"] == 1.0


def test_hhi_many_suppliers_unconcentrated():
    flows = [F("WLD", 100)] + [F(f"P{i:02d}", 10) for i in range(10)]
    r = supplier_concentration(flows, "value")
    assert r["outputs"]["hhi"] == pytest.approx(1000.0) and r["outputs"]["band"] == "unconcentrated"


def test_hhi_insufficient_partner_coverage_is_ineligible():
    r = supplier_concentration([F("WLD", 100), F("RUS", 50), F("_X", 50, group=True)], "value")
    assert not r["eligible"] and r["outputs"] is None
    assert r["gaps"][0]["status"] == "insufficient_coverage" and r["gaps"][0]["coverage"] == 0.5


def test_hhi_requires_world_total():
    r = supplier_concentration([F("RUS", 50)], "value")
    assert not r["eligible"] and r["gaps"][0]["status"] == "missing"


def test_import_dependence():
    r = import_dependence(1000.0, 500.0, 100.0, True, "ok", "official_statistic")
    assert r["eligible"]
    assert r["outputs"]["import_dependence_pct"] == pytest.approx(100 * 500 / 1400, abs=0.01)
    assert "stock" in r["outputs"]["limitations"].lower()


def test_import_dependence_rejects_noncomparable_rice_and_missing_exports():
    assert not import_dependence(1000.0, 500.0, 0.0, False, "paddy vs milled", "x")["eligible"]
    r = import_dependence(1000.0, 500.0, None, True, "ok", "x")
    assert not r["eligible"] and any(g["requirement"].startswith("exports") for g in r["gaps"])


def test_import_bill_scenarios_and_missing_fx():
    r = import_bill_sensitivity(1000.0, 300_000.0, [Scenario("price +20%", price_change_pct=20)], None, None)
    assert r["eligible"]
    base, sc = r["outputs"]["rows"]
    assert base["bill_usd"] == 300_000 and sc["bill_usd"] == 360_000 and sc["bill_lcu"] is None
    assert "not a forecast" in r["outputs"]["label"]
    assert any(g["requirement"].startswith("exchange rate") for g in r["gaps"])


def test_import_bill_with_fx():
    r = import_bill_sensitivity(1000.0, 300_000.0, [Scenario("fx", fx_change_pct=10)], 150.0, "obs x")
    assert r["outputs"]["rows"][1]["bill_lcu"] == pytest.approx(300_000 * 150 * 1.1)


def _p(y, v, **kw):
    base = dict(market_id="m", commodity_id="c", grade=None, price_type="retail", currency="ETB", unit="ETB/kg")
    base.update(kw)
    return PriceObs(id=f"p{y}-{v}", value=v, period_start=date(y, 9, 1), **base)


def test_price_pressure_anomaly_and_watch_flag():
    r = price_pressure(_p(2026, 150), [_p(2023, 100), _p(2024, 100), _p(2025, 100)])
    assert r["eligible"] and r["outputs"]["anomaly_pct"] == 50.0 and r["outputs"]["watch_flag"]
    assert "experimental" in r["outputs"]["rule_status"]


def test_price_pressure_needs_comparable_baseline_years():
    r = price_pressure(_p(2026, 150), [_p(2024, 100), _p(2025, 100), _p(2023, 100, unit="ETB/L")])
    assert not r["eligible"] and r["gaps"][0]["status"] == "insufficient"
