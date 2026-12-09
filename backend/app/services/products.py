"""Persisted, reproducible product runs with input lineage."""
import hashlib
import json
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics import prices as P
from app.analytics.registry import PRODUCTS
from app.models import AuditEvent, Observation, ProductRun, ProductRunInput


def _hash(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()


def to_price_obs(o: Observation | None) -> P.PriceObs | None:
    if o is None:
        return None
    return P.PriceObs(id=o.id, market_id=o.market_id, commodity_id=o.commodity_id, grade=o.grade,
                      price_type=o.price_type, currency=o.currency, unit=o.unit, value=o.value,
                      period_start=o.period_start, evidence_type=o.evidence_type, release_id=o.release_id,
                      flags=list(o.quality_flags or []))


def find_price(s: Session, *, iso3: str, market_id: str, commodity_id: str, price_type: str, period: date,
               indicator: str = "market_price", unit: str | None = None) -> Observation | None:
    """Prefer an 'actual' observation over WFP 'aggregate' when both exist for the month."""
    q = select(Observation).where(
        Observation.iso3 == iso3, Observation.indicator_id == indicator, Observation.market_id == market_id,
        Observation.commodity_id == commodity_id, Observation.price_type == price_type,
        Observation.period_start == period.replace(day=1), Observation.restricted.is_(False))
    if unit:
        q = q.where(Observation.unit == unit)
    rows = list(s.scalars(q))
    rows.sort(key=lambda o: ("wfp_aggregate" in (o.quality_flags or []), o.original_unit or ""))
    return rows[0] if rows else None


def persist_run(s: Session, product_id: str, params: dict, result: dict, inputs: list[tuple[str, Observation]],
                actor_id: str | None) -> ProductRun:
    d = PRODUCTS[product_id]
    run = ProductRun(product_id=product_id, product_version=d["version"], module_id=d["module_id"], params=params,
                     params_hash=_hash(params),
                     inputs_hash=_hash(sorted((role, o.id, o.value, o.release_id) for role, o in inputs)),
                     status="accepted" if result["eligible"] else "ineligible",
                     eligibility={k: result.get(k) for k in ("eligible", "checks", "gaps", "fallback", "language_rule")
                                  if k in result},
                     outputs=result.get("outputs"), created_by=actor_id)
    s.add(run)
    s.flush()
    for role, o in inputs:
        s.add(ProductRunInput(run_id=run.id, observation_id=o.id, role=role, value_used=o.value,
                              release_id=o.release_id))
    s.add(AuditEvent(actor_id=actor_id, action="product.run", entity_type="product_run", entity_id=run.id,
                     detail={"product": product_id, "status": run.status}))
    s.flush()
    return run


def run_price_change(s: Session, *, iso3: str, market_id: str, commodity_id: str, price_type: str,
                     current_period: date, reference_period: date, actor_id: str | None = None,
                     reference_market_id: str | None = None, reference_commodity_id: str | None = None,
                     reference_price_type: str | None = None) -> ProductRun:
    cur = find_price(s, iso3=iso3, market_id=market_id, commodity_id=commodity_id, price_type=price_type,
                     period=current_period)
    ref = find_price(s, iso3=iso3, market_id=reference_market_id or market_id,
                     commodity_id=reference_commodity_id or commodity_id,
                     price_type=reference_price_type or price_type, period=reference_period,
                     unit=cur.unit if cur is not None else None)
    if ref is None and cur is not None:  # fall back to any unit so the mismatch is reported, not hidden
        ref = find_price(s, iso3=iso3, market_id=reference_market_id or market_id,
                         commodity_id=reference_commodity_id or commodity_id,
                         price_type=reference_price_type or price_type, period=reference_period)
    result = P.price_change(to_price_obs(cur), to_price_obs(ref))
    if current_period.day != 1 or reference_period.day != 1:
        result.setdefault("checks", []).append({"check": "period_normalization", "passed": True,
                                                "detail": "Monthly series: requested dates were mapped to the month "
                                                          f"({current_period:%Y-%m}, {reference_period:%Y-%m})."})
    params = dict(iso3=iso3, market_id=market_id, commodity_id=commodity_id, price_type=price_type,
                  current_period=current_period.isoformat(), reference_period=reference_period.isoformat(),
                  reference_market_id=reference_market_id, reference_commodity_id=reference_commodity_id,
                  reference_price_type=reference_price_type)
    inputs = [(r, o) for r, o in (("current", cur), ("reference", ref)) if o is not None]
    return persist_run(s, "price_change", params, result, inputs, actor_id)


def find_wage(s: Session, *, iso3: str, market_id: str, period: date, labour: str = "casual") -> Observation | None:
    from app.models import Commodity
    rows = list(s.scalars(select(Observation).join(Commodity, Commodity.id == Observation.commodity_id).where(
        Observation.iso3 == iso3, Observation.indicator_id == "wage_rate", Observation.market_id == market_id,
        Observation.period_start == period.replace(day=1), Observation.restricted.is_(False),
        Commodity.name.ilike(f"%{labour}%"))))
    return rows[0] if rows else None


def run_affordability(s: Session, *, iso3: str, market_id: str, period: date, basket: list[dict],
                      basket_name: str, basket_basis: str, currency: str, price_type: str = "retail",
                      non_food_assumption: str | None = None, actor_id: str | None = None) -> dict:
    """Basket cost (always persisted) + purchasing power or the mandated price-pressure fallback."""
    items = [P.BasketItem(b["commodity_id"], float(b["quantity"]), b["unit"]) for b in basket]
    found = {it.commodity_id: find_price(s, iso3=iso3, market_id=market_id, commodity_id=it.commodity_id,
                                         price_type=price_type, period=period) for it in items}
    bres = P.basket_cost(items, {k: to_price_obs(v) for k, v in found.items()}, currency, price_type)
    from app.models import Commodity
    for line in (bres.get("outputs") or {}).get("lines", []) + (bres.get("outputs") or {}).get("partial_lines", []):
        comm = s.get(Commodity, line["commodity_id"])
        line["commodity_name"] = comm.name if comm else None
    common = dict(iso3=iso3, market_id=market_id, period=period.isoformat(), basket_name=basket_name,
                  basket=basket, basket_basis=basket_basis, currency=currency, price_type=price_type)
    basket_run = persist_run(s, "basket_cost", common, bres,
                             [("basket_item", o) for o in found.values() if o is not None], actor_id)
    wage = find_wage(s, iso3=iso3, market_id=market_id, period=period)
    resource = None if wage is None else P.ResourceObs(
        id=wage.id, kind="wage_rate", value=wage.value, currency=wage.currency, basis="per_worker_per_day",
        market_id=wage.market_id, period_start=wage.period_start,
        population=f"casual labourers reporting at {wage.geography_label}")
    pres = P.purchasing_power(bres, resource, basket_basis, period.replace(day=1), market_id, non_food_assumption)
    pp_inputs = [("basket_item", o) for o in found.values() if o is not None] + ([("resource", wage)] if wage else [])
    pp_run = persist_run(s, "purchasing_power", common | {"basket_run_id": basket_run.id,
                                                          "non_food_assumption": non_food_assumption},
                         pres, pp_inputs, actor_id)
    return {"basket_run_id": basket_run.id, "purchasing_power_run_id": pp_run.id,
            "basket": bres, "purchasing_power": pres}


def run_price_pressure(s: Session, *, iso3: str, market_id: str, commodity_id: str, price_type: str, period: date,
                       min_years: int = 3, watch_threshold_pct: float = 20.0, actor_id: str | None = None):
    cur = find_price(s, iso3=iso3, market_id=market_id, commodity_id=commodity_id, price_type=price_type,
                     period=period)
    hist_rows = [] if cur is None else list(s.scalars(select(Observation).where(
        Observation.iso3 == iso3, Observation.indicator_id == "market_price", Observation.market_id == market_id,
        Observation.commodity_id == commodity_id, Observation.price_type == price_type, Observation.unit == cur.unit,
        Observation.period_start < cur.period_start, Observation.restricted.is_(False))))
    # one observation per year-month (prefer 'actual' over WFP 'aggregate')
    by_month: dict[date, Observation] = {}
    for o in sorted(hist_rows, key=lambda o: "wfp_aggregate" in (o.quality_flags or []), reverse=True):
        by_month[o.period_start] = o
    hist = [o for o in by_month.values() if o.period_start.month == period.month]
    res = P.price_pressure(to_price_obs(cur), [to_price_obs(o) for o in hist], min_years, watch_threshold_pct)
    params = dict(iso3=iso3, market_id=market_id, commodity_id=commodity_id, price_type=price_type,
                  period=period.isoformat(), min_years=min_years, watch_threshold_pct=watch_threshold_pct)
    used = set((res.get("outputs") or {}).get("baseline_observation_ids", []))
    inputs = ([("current", cur)] if cur else []) + [("baseline", o) for o in hist if o.id in used]
    return persist_run(s, "price_pressure", params, res, inputs, actor_id)


def run_affordability_for_basket(s: Session, *, basket_id: str, market_id: str, period: date,
                                 actor_id: str | None = None) -> dict:
    from app.models import Basket
    b = s.get(Basket, basket_id)
    if b is None:
        raise KeyError("basket not found")
    out = run_affordability(s, iso3=b.iso3, market_id=market_id, period=period, basket=b.items,
                            basket_name=f"{b.name} v{b.version} ({b.kind}, {b.owner_institution})",
                            basket_basis=b.basis, currency=b.currency,
                            non_food_assumption=b.non_food_assumption, actor_id=actor_id)
    out["basket_definition"] = {"id": b.id, "key": b.basket_key, "version": b.version, "kind": b.kind,
                                "owner_institution": b.owner_institution, "source_reference": b.source_reference}
    return out
