"""Documented watch rules (M7 early warning) and the analyst review queue.

A watch rule turns eligible evidence into an analyst-review prompt. Rules are experimental until a documented
evaluation exists (`evaluation`), and every rule here has `trigger_mode = analyst_review`: no rule publishes,
notifies externally or triggers a decision automatically. Rules that would use a Hub-generated numerical forecast
are gated by `forecast_trigger_policy`; attributed expert outlooks remain contextual evidence.

Evaluation is idempotent: one alert per rule version x geography x commodity x period. Re-evaluation refreshes
values and evidence, and keeps the analyst's review status and history.
"""
import hashlib
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.analytics.exposure import forecast_trigger_policy
from app.models import AuditEvent, ProductRun, WatchAlert

RULES: dict[str, dict] = {
    "W-PRICE-01": dict(
        version="1.1.0", module_id="M3", status="experimental", title="Seasonal food-price anomaly",
        question="Is a food price at a market unusually high for the time of year, beyond the general food-price "
                 "movement in the country?",
        inputs=["market_price (WFP via HDX), food categories only, same comparable series (market, commodity, "
                "grade, price type, currency, unit)", ">= 3 of the previous 5 years of the same calendar month",
                "the country's latest month with prices, within the last 120 days"],
        logic="anomaly = 100 x (latest price / mean of the same month in the previous 5 years - 1). The country "
              "median anomaly over all eligible food series that month measures the general food-price movement. "
              "Commodity alert: anomaly >= 20% and >= 10 points above the country median (warning: >= 50% and "
              ">= 20 points above). Country alert 'broad food-price increase': median anomaly >= 20% "
              "(warning >= 50%) over at least 10 series.",
        thresholds={"watch_pct": 20.0, "warning_pct": 50.0, "excess_watch_pts": 10.0, "excess_warning_pts": 20.0,
                    "min_years": 3, "baseline_years": 5, "max_age_days": 120, "broad_min_series": 10},
        evaluation=None, limitations="Nominal local-currency prices: the country median stands in for general "
                                     "food inflation and currency depreciation; it is not a CPI deflator. Sensitive "
                                     "to short baselines. Prices alone do not establish affordability."),
    "W-TRADE-01": dict(
        version="1.0.0", module_id="M4", status="experimental", title="Concentrated, import-dependent staple supply",
        question="Does a country import most of a staple from few origins?",
        inputs=["accepted import_dependence run", "accepted supplier_concentration run, same country/commodity/year"],
        logic="watch when import dependence >= 50% and HHI >= 2,500 (highly concentrated); structural context, "
              "not a shock signal.",
        thresholds={"dependence_pct": 50.0, "hhi": 2500.0},
        evaluation=None, limitations="Annual flows; does not establish current stocks, corridor delays or a supply "
                                     "shortfall."),
    "W-RAIN-01": dict(
        version="1.1.0", module_id="M5", status="experimental", title="Widespread 3-month rainfall deficit",
        question="Is a large part of the country well below average rainfall over the last three months?",
        inputs=["rainfall_3m_anomaly_pct per admin 1, one series at a time: CHIRPS v3 processed by the Hub "
                "(1991-2020 baseline) where the country has it, else CHIRPS v2 via WFP (1989-2018)",
                "admin pixel counts for coverage"],
        logic="national summary eligible (>= 90% pixel coverage) and >= 30% of the area below 75% of the series' "
              "long-term average in the latest dekad within 45 days; warning when >= 50% of the area.",
        thresholds={"area_share_watch_pct": 30.0, "area_share_warning_pct": 50.0, "deficit_below_pct": 75.0,
                    "max_age_days": 45},
        evaluation=None, limitations="Ignores whether the window is inside the cropping season; dry-season "
                                     "anomalies on small totals can be large. Does not establish crop loss."),
    "W-ASI-01": dict(
        version="1.0.0", module_id="M5", status="experimental", title="Agricultural stress in cropland (FAO ASIS)",
        question="Is a substantial share of cropland in an admin-1 region under vegetation stress this season?",
        inputs=["agricultural_stress_index per admin 1 (FAO ASIS, season 1, latest dekad within 45 days)"],
        logic="watch when ASI >= 25% of cropland in at least one admin-1 region; warning when >= 50%.",
        thresholds={"watch_pct": 25.0, "warning_pct": 50.0, "max_age_days": 45},
        evaluation=None, limitations="Season 1 only; ASI is environmental stress and does not establish crop loss, "
                                     "yield or a food-insecurity phase."),
    "W-FCST-01": dict(
        version="0.1.0", module_id="M5", status="experimental", title="Seasonal forecast: below-normal rainfall",
        question="Does a seasonal forecast indicate elevated probability of below-normal rainfall?",
        inputs=["seasonal forecast with an evaluated local hindcast (the loaded NMME outlook has none)",
                "or an attributed regional outlook (contextual only)"],
        logic="watch when the below-normal tercile probability >= 50%; automated triggering only with evaluated "
              "local skill (see forecast_trigger_policy).",
        thresholds={"below_normal_prob": 0.5},
        evaluation=None, limitations="No forecast with evaluated local skill is loaded; the rule is registered so its gating "
                                     "is explicit.", inactive_reason="The NOAA NMME seasonal outlook is loaded, but its local skill has not been evaluated."),
}


@dataclass
class Candidate:
    iso3: str
    period_start: date
    period_end: date
    summary: str
    values: dict
    evidence: dict
    severity: str = "watch"
    geography_label: str | None = None
    commodity_id: str | None = None
    extra: dict = field(default_factory=dict)


# ------------------------------------------------------------------ evaluators
PRICE_SQL = text("""
with latest as (
  select max(period_start) as month from observations
  where indicator_id = 'market_price' and iso3 = :iso3 and availability = 'available'
    and evidence_type = 'observation' and value is not null and period_start >= :since
), cur as (
  select distinct on (o.market_id, o.commodity_id, coalesce(o.grade,''), o.price_type, o.currency, o.unit)
         o.id, o.iso3, o.market_id, o.commodity_id, o.grade, o.price_type, o.currency, o.unit, o.value,
         o.period_start, o.period_end
  from observations o join latest l on o.period_start = l.month
  join commodities cm on cm.id = o.commodity_id and cm.category <> 'non-food'
  where o.indicator_id = 'market_price' and o.iso3 = :iso3 and o.availability = 'available'
    and o.evidence_type = 'observation' and o.value is not null
  order by o.market_id, o.commodity_id, coalesce(o.grade,''), o.price_type, o.currency, o.unit,
           ('wfp_aggregate' = any(select jsonb_array_elements_text(o.quality_flags::jsonb)))
), base as (
  select c.id as cur_id, avg(o.value) as mean, count(distinct extract(year from o.period_start)) as years,
         array_agg(o.id order by o.period_start) as ids
  from cur c join observations o
    on o.indicator_id = 'market_price' and o.iso3 = c.iso3 and o.market_id = c.market_id
   and o.commodity_id = c.commodity_id and coalesce(o.grade,'') = coalesce(c.grade,'')
   and o.price_type = c.price_type and o.currency = c.currency and o.unit = c.unit
   and extract(month from o.period_start) = extract(month from c.period_start)
   and o.period_start < c.period_start
   and o.period_start >= c.period_start - make_interval(years => :baseline_years)
   and o.availability = 'available' and o.evidence_type = 'observation' and o.value is not null
  group by c.id
)
select c.*, b.mean, b.years, b.ids, m.name as market_name, cm.name as commodity_name,
       100 * (c.value / b.mean - 1) as anomaly
from cur c join base b on b.cur_id = c.id
left join markets m on m.id = c.market_id left join commodities cm on cm.id = c.commodity_id
where b.years >= :min_years and b.mean > 0
""")


def _median(xs: list[float]) -> float:
    xs = sorted(xs)
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def eval_price(s: Session, iso3: str, today: date) -> list[Candidate]:
    th = RULES["W-PRICE-01"]["thresholds"]
    rows = s.execute(PRICE_SQL, {"iso3": iso3, "since": today - timedelta(days=th["max_age_days"]),
                                 "min_years": th["min_years"], "baseline_years": th["baseline_years"]}).mappings().all()
    if not rows:
        return []
    period, period_end = rows[0]["period_start"], rows[0]["period_end"]
    median = _median([r["anomaly"] for r in rows])
    out = []
    if len(rows) >= th["broad_min_series"] and median >= th["watch_pct"]:
        out.append(Candidate(
            iso3=iso3, period_start=period, period_end=period_end, commodity_id=None,
            severity="warning" if median >= th["warning_pct"] else "watch",
            summary=f"Broad food-price increase: the median food price across {len(rows)} market series was "
                    f"{median:.1f}% above the same month of the previous {th['baseline_years']} years in {period:%Y-%m} "
                    "(nominal local currency; includes general inflation and currency effects).",
            values={"median_anomaly_pct": round(median, 1), "series": len(rows), "kind": "broad"},
            evidence={"observation_ids": [r["id"] for r in rows][:200]}))
    grouped: dict[str, list] = {}
    for r in rows:
        excess = r["anomaly"] - median
        if r["anomaly"] >= th["watch_pct"] and excess >= th["excess_watch_pts"]:
            grouped.setdefault(r["commodity_id"], []).append(r)
    for commodity, rs in grouped.items():
        rs.sort(key=lambda r: r["anomaly"], reverse=True)
        top = rs[0]
        pct, excess = round(top["anomaly"], 1), round(top["anomaly"] - median, 1)
        warning = pct >= th["warning_pct"] and excess >= th["excess_warning_pts"]
        out.append(Candidate(
            iso3=iso3, period_start=period, period_end=period_end, commodity_id=commodity,
            severity="warning" if warning else "watch",
            summary=f"{top['commodity_name']}: {len(rs)} market(s) at least {th['watch_pct']:.0f}% above the same month "
                    f"of the previous {th['baseline_years']} years in {period:%Y-%m} and above the country's median "
                    f"food-price anomaly ({median:.1f}%); highest {pct}% at {top['market_name']}.",
            values={"markets_flagged": len(rs), "max_anomaly_pct": pct, "excess_over_country_median_pts": excess,
                    "country_median_anomaly_pct": round(median, 1), "kind": "commodity",
                    "markets": [{"market_id": r["market_id"], "market": r["market_name"], "price_type": r["price_type"],
                                 "value": r["value"], "baseline_mean": round(r["mean"], 4), "unit": r["unit"],
                                 "currency": r["currency"], "baseline_years": int(r["years"]),
                                 "anomaly_pct": round(r["anomaly"], 1)} for r in rs[:25]]},
            evidence={"observation_ids": [r["id"] for r in rs[:25]],
                      "baseline_observation_ids": [i for r in rs[:5] for i in r["ids"]][:200]}))
    return out


def eval_trade(s: Session, iso3: str, today: date) -> list[Candidate]:
    th = RULES["W-TRADE-01"]["thresholds"]
    runs = s.scalars(select(ProductRun).where(ProductRun.status == "accepted", ProductRun.product_id.in_(
        ("import_dependence", "supplier_concentration")))).all()
    latest: dict[tuple, ProductRun] = {}
    for r in sorted(runs, key=lambda r: r.created_at):
        p = r.params or {}
        if p.get("iso3") == iso3:
            latest[(r.product_id, p.get("commodity"), p.get("year"))] = r
    out = []
    for (pid, commodity, year), dep in latest.items():
        if pid != "import_dependence":
            continue
        hhi = latest.get(("supplier_concentration", commodity, year))
        if hhi is None:
            continue
        d, h = dep.outputs["import_dependence_pct"], hhi.outputs["hhi"]
        if d >= th["dependence_pct"] and h >= th["hhi"]:
            out.append(Candidate(
                iso3=iso3, period_start=date(year, 1, 1), period_end=date(year, 12, 31), commodity_id=f"cx:{commodity}",
                summary=f"{commodity}: imports {d:.1f}% of apparent supply in {year}, origins highly concentrated "
                        f"(HHI {h:,.0f}). Structural context, not a shock signal.",
                values={"import_dependence_pct": d, "hhi": h, "assumptions": dep.outputs.get("assumptions", [])},
                evidence={"run_ids": [dep.id, hhi.id]}))
    return out


def eval_forecast(s: Session, iso3: str, today: date) -> list[Candidate]:
    return []  # no forecast source acquired; gating is exercised by forecast_trigger_policy


def eval_rain(s: Session, iso3: str, today: date) -> list[Candidate]:
    from app.analytics.climate import rainfall_anomaly_summary
    from app.services.climate import RAIN_SERIES, latest_period, rain_series, rainfall_summary_inputs
    th = RULES["W-RAIN-01"]["thresholds"]
    ind = "rainfall_3m_anomaly_pct"
    series = rain_series(s, iso3, ind)
    dekad = latest_period(s, iso3, ind, dataset=series) if series else None
    if dekad is None or dekad < today - timedelta(days=th["max_age_days"]):
        return []
    obs, units, expected = rainfall_summary_inputs(s, iso3, dekad, ind, series)
    baseline = RAIN_SERIES[series]["baseline"]
    res = rainfall_anomaly_summary(units, expected, deficit_below=th["deficit_below_pct"], baseline=baseline)
    if not res["eligible"]:
        return []
    o = res["outputs"]
    if o["area_share_deficit_pct"] < th["area_share_watch_pct"]:
        return []
    return [Candidate(
        iso3=iso3, period_start=dekad, period_end=max(x.period_end for x in obs),
        severity="warning" if o["area_share_deficit_pct"] >= th["area_share_warning_pct"] else "watch",
        summary=f"{o['area_share_deficit_pct']}% of the country's area had 3-month rainfall below "
                f"{th['deficit_below_pct']:.0f}% of the {baseline} average (dekad starting {dekad}, "
                f"{RAIN_SERIES[series]['label']}); "
                f"pixel-weighted anomaly {o['weighted_anomaly_pct']}%." + (" Includes preliminary data." if o["contains_prelim"] else ""),
        values=o, evidence={"observation_ids": [x.id for x in obs]})]


def eval_asi(s: Session, iso3: str, today: date) -> list[Candidate]:
    from app.models import Observation
    th = RULES["W-ASI-01"]["thresholds"]
    latest = s.scalar(select(Observation.period_start).where(
        Observation.iso3 == iso3, Observation.indicator_id == "agricultural_stress_index",
        Observation.availability == "available").order_by(Observation.period_start.desc()).limit(1))
    if latest is None or latest < today - timedelta(days=th["max_age_days"]):
        return []
    obs = s.scalars(select(Observation).where(Observation.iso3 == iso3, Observation.period_start == latest,
                                              Observation.indicator_id == "agricultural_stress_index")).all()
    hit = sorted([o for o in obs if o.value is not None and o.value >= th["watch_pct"]], key=lambda o: -o.value)
    if not hit:
        return []
    return [Candidate(
        iso3=iso3, period_start=latest, period_end=hit[0].period_end,
        severity="warning" if hit[0].value >= th["warning_pct"] else "watch",
        summary=f"{len(hit)} of {len(obs)} admin-1 regions had ASI >= {th['watch_pct']:.0f}% of cropland under stress "
                f"(dekad starting {latest}); highest {hit[0].value:.1f}% in {hit[0].geography_label}. "
                "Environmental stress only; not crop loss.",
        values={"regions_flagged": len(hit), "regions_reporting": len(obs),
                "regions": [{"region": o.geography_label, "asi_pct": o.value} for o in hit]},
        evidence={"observation_ids": [o.id for o in obs]})]


EVALUATORS = {"W-PRICE-01": eval_price, "W-TRADE-01": eval_trade, "W-RAIN-01": eval_rain, "W-ASI-01": eval_asi,
              "W-FCST-01": eval_forecast}


def register_evaluator(rule_id: str, rule: dict, fn) -> None:
    RULES[rule_id] = rule
    EVALUATORS[rule_id] = fn


# ------------------------------------------------------------------ engine
def _key(rule_id: str, version: str, c: Candidate) -> str:
    raw = "|".join([rule_id, version, c.iso3, c.geography_label or "", c.commodity_id or "", c.period_start.isoformat()])
    return hashlib.sha256(raw.encode()).hexdigest()


def rule_policy(rule: dict) -> dict:
    if rule["id"].startswith("W-FCST"):
        return forecast_trigger_policy("local_numerical", rule.get("skill"))
    return {"display": "evaluated" if rule["evaluation"] else "experimental", "automated_trigger_allowed": False,
            "reason": "Watch rules prompt analyst review only."}


def evaluate(s: Session, rule_ids: list[str], countries: list[str], *, today: date | None = None,
             actor: str | None = None) -> dict:
    today = today or date.today()
    now = datetime.now(UTC)
    stats = {"rules": rule_ids, "countries": len(countries), "candidates": 0, "created": 0, "updated": 0}
    for rid in rule_ids:
        rule = RULES[rid] | {"id": rid}
        policy = rule_policy(rule)
        for iso3 in countries:
            for c in EVALUATORS[rid](s, iso3, today):
                stats["candidates"] += 1
                key = _key(rid, rule["version"], c)
                a = s.scalar(select(WatchAlert).where(WatchAlert.alert_key == key))
                if a is None:
                    a = WatchAlert(alert_key=key, rule_id=rid, rule_version=rule["version"], rule_status=rule["status"],
                                   module_id=rule["module_id"], iso3=c.iso3, geography_label=c.geography_label,
                                   commodity_id=c.commodity_id, period_start=c.period_start, period_end=c.period_end,
                                   status="open", trigger_mode="analyst_review",
                                   automated_trigger_allowed=policy["automated_trigger_allowed"],
                                   history=[{"at": now.isoformat(), "event": "raised", "by": "rule-engine"}])
                    s.add(a)
                    stats["created"] += 1
                else:
                    stats["updated"] += 1
                a.severity, a.summary, a.values, a.evidence = c.severity, c.summary, c.values, c.evidence
                a.last_evaluated_at = now
    # Open alerts raised by an earlier version of an evaluated rule are retired (kept, with the reason).
    stats["retired"] = 0
    for rid in rule_ids:
        for a in s.scalars(select(WatchAlert).where(WatchAlert.rule_id == rid, WatchAlert.status == "open",
                                                    WatchAlert.rule_version != RULES[rid]["version"],
                                                    WatchAlert.iso3.in_(countries))):
            a.status = "retired"
            a.history = a.history + [{"at": now.isoformat(), "event": "retired", "by": "rule-engine",
                                      "note": f"rule {rid} changed to version {RULES[rid]['version']}"}]
            stats["retired"] += 1
    s.add(AuditEvent(actor_id=actor, action="watch.evaluated", entity_type="watch_rules", entity_id=None, detail=stats))
    s.flush()
    return stats


REVIEW_STATUSES = ("open", "dismissed", "escalated", "resolved")


def review_alert(s: Session, alert_id: str, actor: str, status: str, note: str, question_id: str | None = None) -> WatchAlert:
    from app.services.review import WorkflowError
    a = s.get(WatchAlert, alert_id)
    if a is None:
        raise WorkflowError("Alert not found", 404)
    if status not in REVIEW_STATUSES:
        raise WorkflowError(f"status must be one of {REVIEW_STATUSES}", 422)
    if not note.strip():
        raise WorkflowError("A review note is required", 422)
    a.history = a.history + [{"at": datetime.now(UTC).isoformat(), "event": status, "from": a.status, "by": actor,
                              "note": note}]
    a.status, a.review_note, a.reviewed_by = status, note, actor
    if question_id:
        a.linked_question_id = question_id
    s.add(AuditEvent(actor_id=actor, action=f"watch.{status}", entity_type="watch_alert", entity_id=a.id,
                     detail={"rule": a.rule_id}))
    return a


def rules_out() -> list[dict]:
    out = []
    for rid, r in RULES.items():
        pol = rule_policy(r | {"id": rid})
        out.append({"id": rid, **{k: v for k, v in r.items() if k != "skill"}, "trigger_mode": "analyst_review",
                    "display": pol["display"], "automated_trigger_allowed": pol["automated_trigger_allowed"],
                    "policy_reason": pol["reason"], "active": not r.get("inactive_reason")})
    return out
