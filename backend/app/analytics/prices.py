"""Deterministic price analytics with executable eligibility rules (pure functions; no I/O).

Each function returns a result dict containing `eligible`, `checks` (each with pass/fail and reason),
`gaps` (structured evidence gaps) and, only when eligible, numeric `outputs`.
"""
from dataclasses import dataclass, field
from datetime import date

PRICE_COMPARABILITY_FIELDS = ("market_id", "commodity_id", "grade", "price_type", "currency", "unit")


@dataclass
class PriceObs:
    id: str
    market_id: str | None
    commodity_id: str | None
    grade: str | None
    price_type: str | None
    currency: str | None
    unit: str | None  # standardized unit, e.g. ETB/kg
    value: float | None
    period_start: date
    evidence_type: str = "observation"
    release_id: str = ""
    flags: list = field(default_factory=list)


def _check(name: str, ok: bool, detail: str) -> dict:
    return {"check": name, "passed": bool(ok), "detail": detail}


def price_change(current: PriceObs | None, reference: PriceObs | None) -> dict:
    checks, gaps = [], []
    if current is None or reference is None:
        which = "current" if current is None else "reference"
        gaps.append({"requirement": f"{which} price observation", "status": "missing"})
        checks.append(_check("inputs_present", False, f"No {which} observation for the requested series/period"))
        return {"eligible": False, "checks": checks, "gaps": gaps, "outputs": None}
    checks.append(_check("inputs_present", True, "Both observations present"))
    for f in PRICE_COMPARABILITY_FIELDS:
        a, b = getattr(current, f), getattr(reference, f)
        checks.append(_check(f"same_{f}", a == b, f"current={a!r} reference={b!r}"))
    for label, o in (("current", current), ("reference", reference)):
        checks.append(_check(f"{label}_is_observation", o.evidence_type == "observation",
                             f"{label} evidence type is {o.evidence_type}"))
    if reference.value is None or current.value is None:
        checks.append(_check("values_present", False, "A standardized value is missing (unit not standardizable)"))
    elif reference.value == 0:
        checks.append(_check("reference_nonzero", False, "Reference price is zero; percentage change undefined"))
    else:
        checks.append(_check("reference_nonzero", True, f"reference={reference.value}"))
    checks.append(_check("chronological", reference.period_start < current.period_start,
                         f"reference {reference.period_start} < current {current.period_start}"))
    eligible = all(c["passed"] for c in checks)
    if not eligible:
        return {"eligible": False, "checks": checks, "gaps": gaps, "outputs": None}
    pct = 100.0 * (current.value / reference.value - 1.0)
    return {"eligible": True, "checks": checks, "gaps": gaps, "outputs": {
        "percent_change": round(pct, 4), "current_value": current.value, "reference_value": reference.value,
        "unit": current.unit, "current_period": current.period_start.isoformat(),
        "reference_period": reference.period_start.isoformat(),
        "formula": "100 x (current / reference - 1)",
        "carried_flags": sorted(set(current.flags) | set(reference.flags)),
    }}


@dataclass
class BasketItem:
    commodity_id: str
    quantity: float
    unit: str  # base unit, e.g. kg or L, matching standardized price unit denominator


def basket_cost(items: list[BasketItem], prices: dict[str, PriceObs | None], currency: str,
                price_type: str = "retail") -> dict:
    checks, gaps, lines = [], [], []
    total = 0.0
    for it in items:
        p = prices.get(it.commodity_id)
        if p is None or p.value is None:
            gaps.append({"requirement": f"{price_type} price for {it.commodity_id}", "status": "missing"})
            checks.append(_check(f"price_{it.commodity_id}", False, "No compatible price in period"))
            continue
        problems = []
        if p.currency != currency:
            problems.append(f"currency {p.currency} != {currency}")
        if p.price_type != price_type:
            problems.append(f"price type {p.price_type} != {price_type}")
        if not p.unit or p.unit.split("/")[-1] != it.unit:
            problems.append(f"unit {p.unit} does not match basket unit {it.unit}")
        if problems:
            checks.append(_check(f"price_{it.commodity_id}", False, "; ".join(problems)))
            gaps.append({"requirement": f"compatible price for {it.commodity_id}", "status": "incompatible",
                         "detail": problems})
            continue
        cost = it.quantity * p.value
        total += cost
        checks.append(_check(f"price_{it.commodity_id}", True, f"{it.quantity} {it.unit} x {p.value} {p.unit}"))
        lines.append({"commodity_id": it.commodity_id, "quantity": it.quantity, "unit": it.unit,
                      "unit_price": p.value, "price_unit": p.unit, "cost": round(cost, 4), "observation_id": p.id,
                      "period": p.period_start.isoformat()})
    eligible = not gaps and bool(items)
    return {"eligible": eligible, "checks": checks, "gaps": gaps,
            "outputs": {"basket_cost": round(total, 4), "currency": currency, "price_type": price_type,
                        "lines": lines, "formula": "sum(quantity x compatible unit price)"} if eligible else
            {"partial_lines": lines, "note": "Incomplete basket: no total is reported."}}


@dataclass
class ResourceObs:
    id: str
    kind: str  # wage_rate | household_resource | transfer
    value: float | None
    currency: str
    basis: str  # per_worker_per_day | per_household_per_month | per_person_per_month
    market_id: str | None
    period_start: date
    population: str  # e.g. "casual labourers at market X"


def purchasing_power(basket: dict, resource: ResourceObs | None, basket_basis: str, basket_period: date,
                     basket_market_id: str | None, non_food_assumption: str | None = None) -> dict:
    """Affordability only with matched resource evidence; otherwise a price-pressure fallback is mandated."""
    checks, gaps = [], []
    checks.append(_check("basket_eligible", basket.get("eligible", False), "Basket cost must be complete"))
    if resource is None or resource.value is None:
        gaps.append({"requirement": "matched household resource, wage or transfer evidence", "status": "missing"})
        checks.append(_check("resource_present", False, "No matched resource evidence"))
        return {"eligible": False, "checks": checks, "gaps": gaps, "outputs": None,
                "fallback": "food_price_pressure_review",
                "language_rule": "Affordability or purchasing-power statements are not permitted; describe price "
                                 "pressure only."}
    b_out = basket.get("outputs") or {}
    checks.append(_check("same_currency", resource.currency == b_out.get("currency"),
                         f"resource {resource.currency} vs basket {b_out.get('currency')}"))
    checks.append(_check("same_period", resource.period_start == basket_period,
                         f"resource {resource.period_start} vs basket {basket_period}"))
    checks.append(_check("matched_geography", resource.market_id == basket_market_id,
                         f"resource market {resource.market_id} vs basket market {basket_market_id}"))
    if resource.kind == "wage_rate" and resource.basis == "per_worker_per_day":
        # Wage terms of trade: labour days needed to buy the basket. Valid for any declared basket basis
        # because no household-income inference is made.
        checks.append(_check("consistent_basis", True,
                             "wage terms of trade (labour days per basket); no household-income inference"))
    else:
        checks.append(_check("consistent_basis", resource.basis == basket_basis,
                             f"resource basis {resource.basis} vs basket basis {basket_basis}"))
    eligible = all(c["passed"] for c in checks)
    if not eligible:
        gaps.append({"requirement": "resource evidence matched on currency, period, geography and basis",
                     "status": "incompatible"})
        return {"eligible": False, "checks": checks, "gaps": gaps, "outputs": None,
                "fallback": "food_price_pressure_review",
                "language_rule": "Affordability statements are not permitted until resource evidence is matched."}
    ratio = resource.value / b_out["basket_cost"] if b_out["basket_cost"] else None
    out = {"resource_value": resource.value, "resource_kind": resource.kind, "basis": resource.basis,
           "basket_cost": b_out["basket_cost"], "currency": resource.currency,
           "baskets_per_resource_unit": round(ratio, 4) if ratio is not None else None,
           "formula": "resource value / basket cost", "population": resource.population,
           "non_food_assumption": non_food_assumption or "None applied: food basket only; non-food needs excluded."}
    if resource.kind == "wage_rate" and b_out["basket_cost"]:
        out["labour_days_per_basket"] = round(b_out["basket_cost"] / resource.value, 4)
    return {"eligible": True, "checks": checks, "gaps": gaps, "outputs": out}


def price_pressure(current: PriceObs | None, same_month_history: list[PriceObs], min_years: int = 3,
                   watch_threshold_pct: float = 20.0) -> dict:
    """Seasonal anomaly: current vs mean of the same calendar month in prior years, same comparable series.

    A watch flag is an analyst-review prompt (experimental rule until evaluated), never an alert.
    """
    checks, gaps = [], []
    if current is None or current.value is None:
        gaps.append({"requirement": "current price", "status": "missing"})
        return {"eligible": False, "checks": [_check("current_present", False, "No current observation")],
                "gaps": gaps, "outputs": None}
    hist = [h for h in same_month_history if h.value is not None and h.period_start.month == current.period_start.month
            and h.period_start < current.period_start
            and all(getattr(h, f) == getattr(current, f) for f in PRICE_COMPARABILITY_FIELDS)
            and h.evidence_type == "observation"]
    years = sorted({h.period_start.year for h in hist})
    checks.append(_check("baseline_years", len(years) >= min_years,
                         f"{len(years)} comparable prior same-month observations (minimum {min_years})"))
    if len(years) < min_years:
        gaps.append({"requirement": f">= {min_years} prior years of the same month, same series", "status": "insufficient"})
        return {"eligible": False, "checks": checks, "gaps": gaps, "outputs": None}
    base = sum(h.value for h in hist) / len(hist)
    checks.append(_check("baseline_nonzero", base > 0, f"baseline mean {base:.4g}"))
    if base <= 0:
        return {"eligible": False, "checks": checks, "gaps": gaps, "outputs": None}
    anomaly = 100 * (current.value / base - 1)
    return {"eligible": True, "checks": checks, "gaps": gaps, "outputs": {
        "anomaly_pct": round(anomaly, 2), "current_value": current.value, "baseline_mean": round(base, 4),
        "baseline_years": years, "unit": current.unit, "period": current.period_start.isoformat(),
        "watch_flag": anomaly >= watch_threshold_pct, "watch_threshold_pct": watch_threshold_pct,
        "rule_status": "experimental - not yet evaluated; prompts analyst review only",
        "formula": "100 x (current / mean(same month, prior years) - 1)",
        "baseline_observation_ids": [h.id for h in hist],
    }}
