"""M1 products over persisted observations: load inputs, run the pure functions, persist runs with lineage."""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics import food_security as F
from app.models import Observation, ProductRun
from app.services.products import persist_run

ACUTE = ("acute_fi_phase3plus", "acute_fi_population_analysed")
M1_PRODUCTS = ("acute_fi_situation", "assessment_timeline", "nutrition_diet_profile", "source_comparison")
COMPARISON_YEARS = 6


def _available(s: Session, iso3: str, indicator: str) -> list[Observation]:
    return list(s.scalars(select(Observation).where(
        Observation.iso3 == iso3, Observation.indicator_id == indicator, Observation.availability == "available",
        Observation.restricted.is_(False)).order_by(Observation.period_start, Observation.period_end)))


def _point(o: Observation) -> F.Point:
    return F.Point(o.indicator_id, o.value, o.period_start, o.period_end, o.dataset_id, o.evidence_type, o.unit,
                   o.id, o.uncertainty, list(o.quality_flags or []))


def analyses(s: Session, iso3: str) -> tuple[list[F.Analysis], list[Observation]]:
    """One Analysis per situation x reference period, joining Phase 3+ and the population analysed."""
    p3 = _available(s, iso3, "acute_fi_phase3plus")
    pop = {(o.dataset_id, (o.attrs or {}).get("situation"), o.period_start, o.period_end): o
           for o in _available(s, iso3, "acute_fi_population_analysed")}
    out, used = [], []
    for o in p3:
        a = o.attrs or {}
        k = (o.dataset_id, a.get("situation"), o.period_start, o.period_end)
        d = pop.get(k)
        analysed = d.value if d is not None else (o.denominator or {}).get("population_analysed")
        out.append(F.Analysis(situation=a.get("situation") or ("current" if o.evidence_type != "projection"
                                                               else "projected"),
                              period_start=o.period_start, period_end=o.period_end, phase3plus=o.value,
                              analysed=analysed, system=a.get("classification_system") or o.dataset_id,
                              cycle=a.get("analysis_cycle") or "", flags=list(o.quality_flags or []),
                              observation_ids=[o.id] + ([d.id] if d is not None else [])))
        used += [o] + ([d] if d is not None else [])
    return out, used


def national_population(s: Session, iso3: str) -> Observation | None:
    rows = _available(s, iso3, "population_total")
    return rows[-1] if rows else None


def latest_points(s: Session, iso3: str, indicators: list[str]) -> tuple[dict, dict, list[Observation]]:
    latest, earlier, used = {}, {}, []
    for ind in indicators:
        rows = [o for o in _available(s, iso3, ind) if o.value is not None]
        if not rows:
            latest[ind] = None
            continue
        last = rows[-1]
        latest[ind] = _point(last)
        used.append(last)
        # about five years earlier, same series (same dataset, same window length)
        span = (last.period_end - last.period_start).days
        target = last.period_end.year - 5
        same = [o for o in rows[:-1] if o.dataset_id == last.dataset_id
                and abs((o.period_end - o.period_start).days - span) < 40 and o.period_end.year <= target]
        if same:
            earlier[ind] = _point(same[-1])
            used.append(same[-1])
    return latest, earlier, used


def compute(s: Session, product_id: str, iso3: str, today: date | None = None) -> tuple[dict, dict, list]:
    """(params, result, input observations) for one M1 product and country, without persisting."""
    today = today or date.today()
    params = {"iso3": iso3}
    if product_id == "acute_fi_situation":
        an, used = analyses(s, iso3)
        popo = national_population(s, iso3)
        res = F.acute_fi_situation(an, today=today, national_population=popo.value if popo else None,
                                   national_population_year=popo.period_start.year if popo else None)
        params["as_of"] = today.isoformat()
        return params, res, [("acute_fi", o) for o in used] + ([("national_population", popo)] if popo else [])
    if product_id == "assessment_timeline":
        an, used = analyses(s, iso3)
        return params, F.assessment_timeline(an), [("acute_fi", o) for o in used]
    if product_id == "nutrition_diet_profile":
        latest, earlier, used = latest_points(s, iso3, [ind for _, ind, _ in F.PROFILE])
        return params, F.nutrition_diet_profile(latest, earlier), [("profile", o) for o in used]
    if product_id == "source_comparison":
        an, used = analyses(s, iso3)
        series = {"acute_fi_phase3plus_share": [
            F.Point("acute_fi_phase3plus_share", a.share_pct, a.period_start, a.period_end, "acute_fi",
                    "consensus_classification", "% of population analysed", a.observation_ids[0],
                    None, a.flags) for a in an if a.situation == "current"]}
        inputs = [("acute_fi", o) for o in used]
        for mid, _, _ in F.COMPARISON[1:]:
            rows = [o for o in _available(s, iso3, mid) if o.value is not None]
            series[mid] = [_point(o) for o in rows]
            inputs += [("comparison", o) for o in rows]
        last = F.comparison_last_year(series, today.year)
        years = list(range(last - COMPARISON_YEARS + 1, last + 1))
        params["years"] = [years[0], years[-1]]
        res = F.source_comparison(series, years=years)
        keep = {p["observation_id"] for row in res["outputs"]["table"] for p in row["cells"].values()}
        return params, res, [(r, o) for r, o in inputs if o.id in keep]
    raise ValueError(f"unknown M1 product {product_id}")


def run_product(s: Session, product_id: str, iso3: str, actor_id: str | None = None,
                today: date | None = None) -> ProductRun:
    params, res, inputs = compute(s, product_id, iso3, today)
    return persist_run(s, product_id, params, res, inputs, actor_id)


def country_summary(s: Session, iso3: str, today: date | None = None) -> dict:
    """All four M1 products for one country, computed on request (not persisted), for pages."""
    out = {"iso3": iso3}
    for pid in M1_PRODUCTS:
        _, res, inputs = compute(s, pid, iso3, today)
        out[pid] = {"eligible": res["eligible"], "checks": res["checks"], "gaps": res["gaps"],
                    "outputs": res["outputs"], "inputs": len(inputs)}
    return out
