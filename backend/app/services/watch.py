"""Documented watch rules (M7 early warning) and the analyst review queue.

A watch rule turns eligible evidence into an analyst-review prompt. Rules are experimental until a documented
evaluation exists (`evaluation`), and every rule here has `trigger_mode = analyst_review`: no rule publishes,
notifies externally or triggers a decision automatically. Rules that would use a Hub-generated numerical forecast
are gated by `forecast_trigger_policy`; attributed expert outlooks remain contextual evidence.

Evaluation is idempotent: one alert per rule version x geography x commodity x period. Re-evaluation refreshes
values and evidence, and keeps the analyst's review status and history.
"""
import hashlib
import json
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.analytics.exposure import forecast_trigger_policy
from app.models import AuditEvent, ProductRun, WatchAlert
from app.services import outlook_skill


def _evaluation(rule_id: str) -> dict | None:
    """What the rule's version did on the years it was not chosen on (scripts/build_rule_evaluation.py)."""
    path = Path(__file__).resolve().parents[1] / "registry" / "data" / "rule_evaluation.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    e = doc["rules"][rule_id]["chosen"]
    return {"method": doc["method"], "built": doc["built"], "reference": "cereal_yield", "shortfall_pct": doc["shortfall_pct"],
            **e["confirmed_on"]}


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
        version="2.0.0", module_id="M5", status="evaluated", title="Lasting, widespread 3-month rainfall deficit",
        question="Has a large part of the country stayed well below average rainfall this year?",
        inputs=["rainfall_3m_anomaly_pct per admin 1 (CHIRPS v3 processed by the Hub, 1991-2020 baseline)",
                "admin pixel counts for coverage"],
        logic="in at least 6 dekads since 1 January, >= 40% of the area is below 75% of its average rainfall over three months; "
              "units in their dry season (normal under 30 mm) do not count as in deficit. >= 90% pixel coverage; the latest "
              "dekad is within 45 days.",
        thresholds={"area_share_watch_pct": 40.0, "min_dekads": 6, "deficit_below_pct": 75.0, "dry_season_mm": 30.0, "max_age_days": 45},
        evaluation=_evaluation("W-RAIN-01"),
        limitations="Tested against national cereal yields, not food crises. About three alerts in four are not followed by a "
                    "bad harvest: a reason to look, not a forecast. The count starts again each January."),
    "W-ASI-01": dict(
        version="2.0.0", module_id="M5", status="evaluated", title="Lasting, widespread agricultural stress in cropland (FAO ASIS)",
        question="Has cropland been under vegetation stress in much of the country for much of this year?",
        inputs=["agricultural_stress_index per admin 1 (FAO ASIS, season 1, latest dekad within 45 days)"],
        logic="in at least 6 dekads since 1 January, >= 50% of the reporting admin-1 regions have ASI >= 25% of cropland.",
        thresholds={"watch_pct": 25.0, "regions_pct": 50.0, "min_dekads": 6, "max_age_days": 45},
        evaluation=_evaluation("W-ASI-01"),
        limitations="Tested against national cereal yields, not food crises. Most alerts are not followed by a bad harvest: a reason "
                    "to look, not a forecast. Stress in one region alone raises no alert. Season 1 only; the count starts "
                    "again each January."),
    "W-FCST-01": dict(
        version="1.0.0", module_id="M5", status="experimental", title="Seasonal forecast: below-normal rainfall",
        question="Does a seasonal forecast with proven skill here give a high chance of a dry season in much of the country?",
        inputs=["seasonal_rain_below_normal_prob per admin 1 (NOAA NMME, newest issue, at most 50 days old)",
                "the forecast's past skill in the country, for that season and lead (registry nmme_skill.json)"],
        logic="for a coming season whose forecast skill was confirmed in the country: >= 40% of the area outside its dry season has "
              "a chance of >= 50% of rainfall in the driest third (33% = no signal). Seasons without confirmed skill never count.",
        thresholds={"below_normal_prob_pct": 50.0, "area_share_watch_pct": 40.0, "max_age_days": 50},
        evaluation=None,
        limitations="The forecast's skill is tested against CHIRPS rainfall; the alert's two limits (50% and 40%) are not tested against "
                    "harvests. A chance of 50% still fails half of the time.",
        **({} if outlook_skill.any_confirmed() else
           {"inactive_reason": "The NOAA NMME seasonal outlook is loaded, but no country and season has confirmed skill."})),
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
    from app.services.climate import seasonal_outlook
    th = RULES["W-FCST-01"]["thresholds"]
    if not outlook_skill.any_confirmed():
        return []
    o = seasonal_outlook(s, iso3)
    if not o["available"] or o["issue"] < today - timedelta(days=th["max_age_days"]):
        return []
    out = []
    for block in o["seasons"]:
        if block["skill"]["status"] != "confirmed":
            continue
        n = block["season"]
        wet = [(u, u["rain"][n]) for u in o["units"] if u["rain"].get(n, {}).get("p") and u["rain"][n]["category"] != "dry"]
        total = sum(u["cells"] for u, _ in wet)
        high = [(u, r) for u, r in wet if r["p"]["below"] >= th["below_normal_prob_pct"]]
        share = 100 * sum(u["cells"] for u, _ in high) / total if total else 0
        if not high or share < th["area_share_watch_pct"]:
            continue
        out.append(Candidate(
            iso3=iso3, period_start=block["start"], period_end=block["end"],
            summary=f"NOAA's outlook issued in {o['issue']:%B %Y} gives a chance of {th['below_normal_prob_pct']:.0f}% or more of a dry season "
                    f"({block['start']:%B} to {block['end']:%B %Y}) on {share:.0f}% of the country's area outside its dry season. "
                    "A forecast, not an observation.",
            values={"issue": o["issue"].isoformat(), "season": n, "area_share_pct": round(share, 1), "skill": block["skill"],
                    "units": sorted(({"unit": u["unit"], "below_pct": r["p"]["below"]} for u, r in high), key=lambda x: -x["below_pct"])},
            evidence={"observation_ids": [r["observation_id"] for _, r in high]}))
    return out


def eval_rain(s: Session, iso3: str, today: date) -> list[Candidate]:
    from app.models import Observation
    from app.services.climate import RAIN_SERIES, expected_units, latest_period, rain_series
    th = RULES["W-RAIN-01"]["thresholds"]
    ind = "rainfall_3m_anomaly_pct"
    series = rain_series(s, iso3, ind)
    latest = latest_period(s, iso3, ind, dataset=series) if series else None
    if latest is None or latest < today - timedelta(days=th["max_age_days"]):
        return []
    weights = expected_units(s, iso3, ind, latest, series)
    total, by = sum(weights.values()), {}
    for o in s.scalars(select(Observation).where(
            Observation.dataset_id == series, Observation.iso3 == iso3, Observation.indicator_id == ind, Observation.value.is_not(None),
            Observation.restricted.is_(False), Observation.period_start.between(date(latest.year, 1, 1), latest))):
        by.setdefault(o.period_start, []).append(o)

    def share(rows):
        held = sum(weights.get(o.geography_label, 0) for o in rows)
        low = [o for o in rows if o.value < th["deficit_below_pct"] and ((o.attrs or {}).get("baseline_total_mm") or 0) >= th["dry_season_mm"]]
        ok = total and held >= 0.9 * total
        return (100 * sum(weights.get(o.geography_label, 0) for o in low) / held if ok else None), low, held / total if total else 0
    hit = {d: (x, low, cov) for d, (x, low, cov) in ((d, share(rows)) for d, rows in sorted(by.items()))
           if x is not None and x >= th["area_share_watch_pct"]}
    if len(hit) < th["min_dekads"]:
        return []
    last = max(hit)
    x, low, cov = hit[last]
    label, baseline = RAIN_SERIES[series]["label"], RAIN_SERIES[series]["baseline"]
    prelim = any("prelim" in (o.quality_flags or []) for o in low)
    return [Candidate(
        iso3=iso3, period_start=date(latest.year, 1, 1), period_end=max(o.period_end for o in low),
        summary=f"In {len(hit)} dekads of {latest.year}, at least {th['area_share_watch_pct']:.0f}% of the country's area had 3-month rainfall "
                f"below {th['deficit_below_pct']:.0f}% of the {baseline} average ({label}); last in the dekad starting {last}: "
                f"{x:.1f}% of the area." + (" Includes preliminary data." if prelim else ""),
        values={"dekads": len(hit), "last_dekad": last.isoformat(), "area_share_deficit_pct": round(x, 1), "coverage": round(cov, 4),
                "units_in_deficit": sorted(o.geography_label for o in low), "contains_prelim": prelim, "baseline": baseline},
        evidence={"observation_ids": [o.id for o in low]})]


def eval_asi(s: Session, iso3: str, today: date) -> list[Candidate]:
    from app.models import Observation
    th = RULES["W-ASI-01"]["thresholds"]
    where = (Observation.iso3 == iso3, Observation.indicator_id == "agricultural_stress_index", Observation.value.is_not(None),
             Observation.restricted.is_(False))
    latest = s.scalar(select(Observation.period_start).where(*where).order_by(Observation.period_start.desc()).limit(1))
    if latest is None or latest < today - timedelta(days=th["max_age_days"]):
        return []
    by: dict = {}
    for o in s.scalars(select(Observation).where(*where, Observation.period_start.between(date(latest.year, 1, 1), latest))):
        by.setdefault(o.period_start, []).append(o)
    hit = {d: [o for o in rows if o.value >= th["watch_pct"]] for d, rows in by.items()}
    hit = {d: low for d, low in hit.items() if 100 * len(low) >= th["regions_pct"] * len(by[d])}
    if len(hit) < th["min_dekads"]:
        return []
    last = max(hit)
    low = sorted(hit[last], key=lambda o: -o.value)
    return [Candidate(
        iso3=iso3, period_start=date(latest.year, 1, 1), period_end=low[0].period_end,
        summary=f"In {len(hit)} dekads of {latest.year}, at least half of the admin-1 regions had ASI >= {th['watch_pct']:.0f}% of cropland under "
                f"stress; last in the dekad starting {last}: {len(low)} of {len(by[last])} regions, highest {low[0].value:.1f}% in "
                f"{low[0].geography_label}. Environmental stress only; not crop loss.",
        values={"dekads": len(hit), "last_dekad": last.isoformat(), "regions_flagged": len(low), "regions_reporting": len(by[last]),
                "regions": [{"region": o.geography_label, "asi_pct": o.value} for o in low]},
        evidence={"observation_ids": [o.id for o in low]})]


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
        if not outlook_skill.any_confirmed():
            return forecast_trigger_policy("local_numerical", None)
        return {"display": "experimental", "automated_trigger_allowed": False,
                "reason": "Uses the forecast only where its skill was confirmed on past seasons; prompts analyst review only."}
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
