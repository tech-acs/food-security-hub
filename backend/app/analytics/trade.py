"""Supply and import-risk analytics (pure functions, executable eligibility rules)."""
from dataclasses import dataclass


def _check(name, ok, detail):
    return {"check": name, "passed": bool(ok), "detail": detail}


@dataclass
class PartnerFlow:
    observation_id: str
    partner_iso3: str  # 'WLD' = world total
    partner_name: str | None
    value: float | None
    is_group: bool = False  # 'areas nes' and similar unallocated partners


HHI_SCALE = "0-10,000 (sum of squared percentage shares)"
HHI_BANDS = [(1500, "unconcentrated"), (2500, "moderately concentrated"), (10001, "highly concentrated")]


def supplier_concentration(flows: list[PartnerFlow], basis: str, min_coverage: float = 0.9) -> dict:
    """HHI over partner shares on a declared basis (value or quantity). Coverage = allocated partners / world."""
    checks, gaps = [], []
    world = next((f for f in flows if f.partner_iso3 == "WLD"), None)
    partners = [f for f in flows if f.partner_iso3 != "WLD" and f.value is not None and f.value > 0]
    allocated = [f for f in partners if not f.is_group and not f.partner_iso3.startswith("M49:")
                 and not f.partner_iso3.startswith("_")]
    checks.append(_check("world_total_present", world is not None and world.value is not None,
                         "Reporter's world total is the share denominator"))
    if world is None or world.value is None:
        gaps.append({"requirement": f"world total ({basis})", "status": "missing"})
        return {"eligible": False, "checks": checks, "gaps": gaps, "outputs": None}
    if world.value == 0:
        checks.append(_check("nonzero_world_total", False, "World total is zero: no imports to apportion"))
        return {"eligible": False, "checks": checks, "gaps": gaps, "outputs": None}
    alloc_sum = sum(f.value for f in allocated)
    coverage = alloc_sum / world.value
    checks.append(_check("partner_coverage", coverage >= min_coverage,
                         f"allocated partners cover {coverage:.1%} of world total (minimum {min_coverage:.0%})"))
    checks.append(_check("partners_present", len(allocated) >= 1, f"{len(allocated)} allocated partners"))
    if not all(c["passed"] for c in checks):
        gaps.append({"requirement": "partner allocation of the world total", "status": "insufficient_coverage",
                     "coverage": round(coverage, 4)})
        return {"eligible": False, "checks": checks, "gaps": gaps, "outputs": None}
    shares = sorted(((f, 100.0 * f.value / alloc_sum) for f in allocated), key=lambda t: -t[1])
    hhi = sum(sh ** 2 for _, sh in shares)
    band = next(label for limit, label in HHI_BANDS if hhi < limit)
    return {"eligible": True, "checks": checks, "gaps": gaps, "outputs": {
        "hhi": round(hhi, 1), "scale": HHI_SCALE, "band": band, "basis": basis,
        "band_thresholds": "<1,500 unconcentrated; 1,500-2,500 moderate; >2,500 high (stated convention)",
        "partner_coverage": round(coverage, 4), "partners": len(allocated),
        "top_partners": [{"partner_iso3": f.partner_iso3, "partner_name": f.partner_name, "share_pct": round(sh, 2),
                          "value": f.value, "observation_id": f.observation_id} for f, sh in shares[:5]],
        "formula": "sum over partners of (100 x partner value / allocated total)^2",
        "note": "Shares are computed over allocated partners; unallocated flows are reported as coverage, not dropped silently.",
    }}


def import_dependence(production_t: float | None, imports_t: float | None, exports_t: float | None,
                      supply_comparable: bool, comparability_note: str, production_evidence: str | None) -> dict:
    """imports / (production + imports - exports), quantities in tonnes for one year."""
    checks, gaps = [], []
    checks.append(_check("classification_comparable", supply_comparable, comparability_note))
    for label, v in (("production", production_t), ("imports", imports_t), ("exports", exports_t)):
        ok = v is not None
        checks.append(_check(f"{label}_present", ok, f"{label} quantity {'available' if ok else 'missing'}"))
        if not ok:
            gaps.append({"requirement": f"{label} quantity (t) for the year", "status": "missing"})
    if not all(c["passed"] for c in checks):
        return {"eligible": False, "checks": checks, "gaps": gaps, "outputs": None}
    supply = production_t + imports_t - exports_t
    checks.append(_check("positive_apparent_supply", supply > 0, f"apparent supply {supply:,.0f} t"))
    if supply <= 0:
        return {"eligible": False, "checks": checks, "gaps": gaps, "outputs": None}
    return {"eligible": True, "checks": checks, "gaps": gaps, "outputs": {
        "import_dependence_pct": round(100 * imports_t / supply, 2), "apparent_supply_t": round(supply, 1),
        "production_t": production_t, "imports_t": imports_t, "exports_t": exports_t,
        "production_evidence_type": production_evidence,
        "formula": "100 x imports / (production + imports - exports)",
        "denominator": "apparent supply in the same year (stock changes not included)",
        "limitations": "FAOSTAT reference year is aligned with calendar-year trade; stock changes are unknown. "
                       "Annual flows do not establish current stocks or corridor delays.",
    }}


@dataclass
class Scenario:
    name: str
    price_change_pct: float = 0.0
    quantity_change_pct: float = 0.0
    fx_change_pct: float = 0.0  # local currency depreciation vs USD (+ = weaker local currency)


def import_bill_sensitivity(quantity_t: float | None, value_usd: float | None, scenarios: list[Scenario],
                            fx_lcu_per_usd: float | None, fx_source: str | None) -> dict:
    """Mechanical sensitivity: bill = quantity x unit value x FX, baseline vs explicit assumptions."""
    checks, gaps = [], []
    for label, v in (("baseline_quantity", quantity_t), ("baseline_value", value_usd)):
        checks.append(_check(f"{label}_present", v is not None and v > 0, f"{label}={v}"))
        if v is None or v <= 0:
            gaps.append({"requirement": label, "status": "missing"})
    if gaps:
        return {"eligible": False, "checks": checks, "gaps": gaps, "outputs": None}
    unit_value = value_usd / quantity_t
    lcu = fx_lcu_per_usd is not None and fx_lcu_per_usd > 0
    checks.append(_check("exchange_rate_evidence", True,
                         f"FX {fx_lcu_per_usd} LCU/USD from {fx_source}" if lcu else
                         "No exchange-rate evidence: local-currency figures are not produced"))
    rows = [{"scenario": "baseline", "assumptions": {}, "quantity_t": round(quantity_t, 1),
             "unit_value_usd_per_t": round(unit_value, 2), "bill_usd": round(value_usd, 0),
             "bill_lcu": round(value_usd * fx_lcu_per_usd, 0) if lcu else None}]
    for sc in scenarios:
        q = quantity_t * (1 + sc.quantity_change_pct / 100)
        p = unit_value * (1 + sc.price_change_pct / 100)
        usd = q * p
        rows.append({"scenario": sc.name, "assumptions": {"price_change_pct": sc.price_change_pct,
                                                          "quantity_change_pct": sc.quantity_change_pct,
                                                          "fx_change_pct": sc.fx_change_pct},
                     "quantity_t": round(q, 1), "unit_value_usd_per_t": round(p, 2), "bill_usd": round(usd, 0),
                     "change_vs_baseline_usd": round(usd - value_usd, 0),
                     "bill_lcu": round(usd * fx_lcu_per_usd * (1 + sc.fx_change_pct / 100), 0) if lcu else None})
    return {"eligible": True, "checks": checks, "gaps": gaps if lcu else
            gaps + [{"requirement": "exchange rate (LCU per USD) with source", "status": "missing", "blocking": False}],
            "outputs": {"rows": rows, "label": "Mechanical sensitivity scenario - not a forecast",
                        "formula": "quantity x unit value (USD/t) x exchange rate", "fx_source": fx_source}}
