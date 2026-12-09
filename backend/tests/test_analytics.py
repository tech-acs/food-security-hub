from datetime import date

import pytest

from app.analytics.prices import BasketItem, PriceObs, ResourceObs, basket_cost, price_change, purchasing_power
from app.pipeline.units import parse_unit, standardize_price
from app.services.status import freshness


def P(id_, value, period, **kw):
    base = dict(market_id="m1", commodity_id="maize", grade=None, price_type="retail", currency="ETB",
                unit="ETB/kg", evidence_type="observation")
    base.update(kw)
    return PriceObs(id=id_, value=value, period_start=period, **base)


# ---------------------------------------------------------------- units
@pytest.mark.parametrize("raw,price,expected,unit", [
    ("100 KG", 5000.0, 50.0, "ETB/kg"),
    ("KG", 42.0, 42.0, "ETB/kg"),
    ("450 G", 9.0, 20.0, "ETB/kg"),
    ("L", 80.0, 80.0, "ETB/L"),
    ("Head", 30000.0, 30000.0, "ETB/head"),
    ("Day", 300.0, 300.0, "ETB/day"),
])
def test_standardize_price(raw, price, expected, unit):
    v, u, note = standardize_price(price, raw, "ETB")
    assert v == pytest.approx(expected)
    assert u == unit
    assert note


def test_unrecognized_unit_keeps_original_only():
    v, u, note = standardize_price(10.0, "Cuvette", "XOF")
    assert v is None and u is None and "not recognized" in note
    assert parse_unit("Cuvette") is None


# ---------------------------------------------------------------- price change
def test_price_change_eligible():
    r = price_change(P("c", 86.0, date(2026, 9, 1)), P("r", 49.0, date(2026, 1, 1)))
    assert r["eligible"]
    assert r["outputs"]["percent_change"] == pytest.approx(75.5102, abs=1e-4)


@pytest.mark.parametrize("field,value", [("unit", "ETB/L"), ("grade", "grade 2"), ("price_type", "wholesale"),
                                         ("currency", "USD"), ("market_id", "m2"), ("commodity_id", "sorghum")])
def test_price_change_blocks_incomparable_series(field, value):
    r = price_change(P("c", 86.0, date(2026, 9, 1)), P("r", 49.0, date(2026, 1, 1), **{field: value}))
    assert not r["eligible"]
    assert r["outputs"] is None
    assert any(c["check"] == f"same_{field}" and not c["passed"] for c in r["checks"])


def test_price_change_zero_and_missing_reference():
    zero = price_change(P("c", 86.0, date(2026, 9, 1)), P("r", 0.0, date(2026, 1, 1)))
    assert not zero["eligible"] and zero["outputs"] is None
    missing = price_change(P("c", 86.0, date(2026, 9, 1)), None)
    assert not missing["eligible"] and missing["gaps"][0]["status"] == "missing"


def test_price_change_rejects_forecast_input():
    r = price_change(P("c", 86.0, date(2026, 9, 1), evidence_type="forecast"), P("r", 49.0, date(2026, 1, 1)))
    assert not r["eligible"]


# ---------------------------------------------------------------- basket and affordability
ITEMS = [BasketItem("maize", 10, "kg"), BasketItem("oil", 1, "L")]


def test_basket_cost_complete():
    r = basket_cost(ITEMS, {"maize": P("a", 50.0, date(2026, 9, 1)),
                            "oil": P("b", 200.0, date(2026, 9, 1), commodity_id="oil", unit="ETB/L")}, "ETB")
    assert r["eligible"] and r["outputs"]["basket_cost"] == 700.0


def test_incomplete_basket_reports_no_total():
    r = basket_cost(ITEMS, {"maize": P("a", 50.0, date(2026, 9, 1)), "oil": None}, "ETB")
    assert not r["eligible"]
    assert "basket_cost" not in r["outputs"]
    assert r["gaps"][0]["status"] == "missing"


def _full_basket():
    return basket_cost(ITEMS, {"maize": P("a", 50.0, date(2026, 9, 1)),
                               "oil": P("b", 200.0, date(2026, 9, 1), commodity_id="oil", unit="ETB/L")}, "ETB")


def test_missing_resource_blocks_affordability_language():
    r = purchasing_power(_full_basket(), None, "per_worker_per_day", date(2026, 9, 1), "m1")
    assert not r["eligible"] and r["outputs"] is None
    assert r["fallback"] == "food_price_pressure_review"
    assert "not permitted" in r["language_rule"]


def test_mismatched_resource_basis_blocks_affordability():
    res = ResourceObs("w", "household_resource", 9000.0, "ETB", "per_household_per_month", "m1", date(2026, 9, 1),
                      "households")
    r = purchasing_power(_full_basket(), res, "per_worker_per_day", date(2026, 9, 1), "m1")
    assert not r["eligible"] and r["fallback"] == "food_price_pressure_review"


def test_matched_wage_gives_labour_days():
    res = ResourceObs("w", "wage_rate", 350.0, "ETB", "per_worker_per_day", "m1", date(2026, 9, 1),
                      "casual labourers at m1")
    r = purchasing_power(_full_basket(), res, "per_worker_per_day", date(2026, 9, 1), "m1")
    assert r["eligible"]
    assert r["outputs"]["labour_days_per_basket"] == pytest.approx(2.0)
    assert "non-food" in r["outputs"]["non_food_assumption"].lower()


# ---------------------------------------------------------------- freshness
def test_freshness_states():
    t = date(2026, 12, 9)
    assert freshness(date(2026, 11, 30), 62, 365, t) == "current"
    assert freshness(date(2026, 9, 30), 62, 365, t) == "stale"
    assert freshness(date(2024, 1, 31), 62, 365, t) == "expired"
    assert freshness(None, 62, 365, t) == "unknown"
