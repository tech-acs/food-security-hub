"""M1 products over persisted observations: load inputs, run the pure functions, persist runs with lineage."""
import time
from collections import Counter
from datetime import UTC, date, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics import food_security as F
from app.analytics import validity as V
from app.analytics.registry import PRODUCTS
from app.models import (
    Brief, BriefVersion, Country, IngestionRun, Indicator, Observation, ProductRun, Publication, SourceRelease,
)
from app.registry import country_groups, nutrition_targets
from app.services import notices
from app.services.acute_sources import one_distributor
from app.services.builds import BUILD_LOCK
from app.services.conflict import conflict_context
from app.services.products import persist_run
from app.services.status import freshness

ACUTE = ("acute_fi_phase3plus", "acute_fi_population_analysed")
M1_PRODUCTS = ("acute_fi_situation", "assessment_timeline", "nutrition_diet_profile", "source_comparison")
COMPARISON_YEARS = 6
DEFAULT_GROUP = "africa"  # the 54 member States


def _available(s: Session, iso3: str, indicator: str, pre: dict | None = None) -> list[Observation]:
    if pre is not None:  # rows loaded once for every country (evaluate_products): same filter and order
        rows = pre.get((indicator, iso3), [])
    else:
        rows = list(s.scalars(select(Observation).where(
            Observation.iso3 == iso3, Observation.indicator_id == indicator, Observation.availability == "available",
            Observation.restricted.is_(False)).order_by(Observation.period_start, Observation.period_end)))
    return one_distributor(rows) if indicator in ACUTE else rows


def _point(o: Observation) -> F.Point:
    return F.Point(o.indicator_id, o.value, o.period_start, o.period_end, o.dataset_id, o.evidence_type, o.unit,
                   o.id, o.uncertainty, list(o.quality_flags or []), o.validation_status,
                   o.original_provider if o.evidence_type == "survey_estimate" else None)


def analyses(s: Session, iso3: str, pre: dict | None = None) -> tuple[list[F.Analysis], list[Observation]]:
    """One Analysis per situation x reference period, joining Phase 3+ and the population analysed."""
    return _analyses_from(_available(s, iso3, "acute_fi_phase3plus", pre),
                          _available(s, iso3, "acute_fi_population_analysed", pre))


def _analyses_from(p3: list[Observation], pop_rows: list[Observation]) -> tuple[list[F.Analysis], list[Observation]]:
    pop = {(o.dataset_id, (o.attrs or {}).get("situation"), o.period_start, o.period_end): o for o in pop_rows}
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
                              observation_ids=[o.id] + ([d.id] if d is not None else []),
                              phases={k[-1]: v for k, v in (a.get("phases") or {}).items()},
                              areas_by_phase={str(k): v for k, v in (a.get("areas_by_phase") or {}).items()},
                              areas_analysed=a.get("areas_analysed"), area_keys=_area_keys(a.get("areas"))))
        used += [o] + ([d] if d is not None else [])
    return out, used


def _area_keys(areas: list[dict] | None) -> frozenset[str] | None:
    """The identity of each area of an analysis, for comparability: its P-code, else its admin 1 and name."""
    if not areas:
        return None
    return frozenset(r.get("pcode") or f"{F.norm_name(r.get('adm1'))}/{F.norm_name(r.get('area'))}" for r in areas)


def population_by_year(rows: list[Observation]) -> dict[int, Observation]:
    """The national population observation of each year, from rows in period order."""
    return {o.period_start.year: o for o in rows if o.value}


def _population_used(outputs: dict | None, population: dict[int, Observation]) -> list[tuple[str, Observation]]:
    """The population observations the analyses in a product's outputs were compared with, as run inputs."""
    analyses = [a for v in (outputs or {}).values() for a in (v if isinstance(v, list) else [v]) if isinstance(a, dict)]
    years = {a.get("national_population_year") for a in analyses} - {None}
    return [("national_population", population[y]) for y in sorted(years)]


def latest_points(s: Session, iso3: str, indicators: list[str], pre: dict | None = None) -> tuple[dict, dict, list[Observation]]:
    latest, earlier, used = {}, {}, []
    for ind in indicators:
        rows = [o for o in _available(s, iso3, ind, pre) if o.value is not None]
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


def compute(s: Session, product_id: str, iso3: str, today: date | None = None,
            pre: dict | None = None) -> tuple[dict, dict, list]:
    """(params, result, input observations) for one M1 product and country, without persisting."""
    today = today or date.today()
    params = {"iso3": iso3}
    if product_id == "acute_fi_situation":
        an, used = analyses(s, iso3, pre)
        population = population_by_year(_available(s, iso3, "population_total", pre))
        res = F.acute_fi_situation(an, today=today, national_population={y: o.value for y, o in population.items()})
        params["as_of"] = today.isoformat()
        return params, res, [("acute_fi", o) for o in used] + _population_used(res["outputs"], population)
    if product_id == "assessment_timeline":
        an, used = analyses(s, iso3, pre)
        population = population_by_year(_available(s, iso3, "population_total", pre))
        params["as_of"] = today.isoformat()
        res = F.assessment_timeline(an, today, {y: o.value for y, o in population.items()})
        return params, res, [("acute_fi", o) for o in used] + _population_used(res["outputs"], population)
    if product_id == "nutrition_diet_profile":
        latest, earlier, used = latest_points(s, iso3, [ind for _, ind, _ in F.PROFILE], pre)
        return params, F.nutrition_diet_profile(latest, earlier), [("profile", o) for o in used]
    if product_id == "source_comparison":
        an, used = analyses(s, iso3, pre)
        series = {"acute_fi_phase3plus_share": [
            F.Point("acute_fi_phase3plus_share", a.share_pct, a.period_start, a.period_end, "acute_fi",
                    "consensus_classification", "% of population analysed", a.observation_ids[0],
                    None, a.flags) for a in an if a.situation == "current"]}
        inputs = [("acute_fi", o) for o in used]
        for mid, _, _ in F.COMPARISON[1:]:
            rows = [o for o in _available(s, iso3, mid, pre) if o.value is not None]
            series[mid] = [_point(o) for o in rows]
            inputs += [("comparison", o) for o in rows]
        last = F.comparison_last_year(series, today.year)
        years = list(range(last - COMPARISON_YEARS + 1, last + 1))
        params["years"] = [years[0], years[-1]]
        res = F.source_comparison(series, years=years)
        keep = {p["observation_id"] for row in res["outputs"]["table"] for p in row["cells"].values()}
        return params, res, [(r, o) for r, o in inputs if o.id in keep]
    raise ValueError(f"unknown M1 product {product_id}")


# ------------------------------------------------------------------ readiness: every country at once
_EVAL: dict = {}
REVIEW_STATUS = ("not_reviewed: M1 results are computed on request from accepted observations; a result is reviewed "
                 "only when an analyst puts it in a country brief (POST /api/v1/food-security/{iso3}/brief)")
PUBLICATION_STATUS = "not_published: no M1 country brief has been published"


def _m1_inputs(s: Session) -> list[str]:
    return sorted(set(_value_ids()) | set(ACUTE) | {"population_total"} | {i for _, i, _ in F.PROFILE}
                  | {m for m, _, _ in F.COMPARISON[1:]})


def evaluate_products(s: Session, today: date | None = None) -> dict[str, dict]:
    """Every M1 product computed for every member State, exactly as the dashboard computes it on request: which
    countries give an eligible result and which do not, the checks that failed and why, when this was calculated,
    the method version and the versions of the input data. One query loads the rows; the result is kept per day
    and data fingerprint, so a new load or a revision recalculates it."""
    today = today or date.today()
    wanted = _m1_inputs(s)
    key = (today, _fingerprint(s, wanted))
    if (hit := _EVAL.get(key)) is not None:
        return hit
    with BUILD_LOCK:
        if (hit := _EVAL.get(key)) is not None:
            return hit
        out = _evaluate(s, today, wanted)
        _EVAL.clear()
        _EVAL[key] = out
    return out


def _evaluate(s: Session, today: date, wanted: list[str]) -> dict[str, dict]:
    rows = s.scalars(select(Observation).where(
        Observation.indicator_id.in_(wanted), Observation.availability == "available",
        Observation.restricted.is_(False)).order_by(Observation.period_start, Observation.period_end)).all()
    pre: dict[tuple[str, str], list[Observation]] = {}
    for o in rows:
        pre.setdefault((o.indicator_id, o.iso3), []).append(o)
    members = sorted(country_groups.members(DEFAULT_GROUP))
    calculated = datetime.now(UTC).isoformat(timespec="seconds")
    out: dict[str, dict] = {}
    for pid in M1_PRODUCTS:
        eligible, ineligible, failed, release_ids = [], [], Counter(), set()
        for iso3 in members:
            _, res, inputs = compute(s, pid, iso3, today, pre)
            # the national population is context: a country with nothing else has no input for the product
            if not res["eligible"] and not any(role != "national_population" for role, _ in inputs):
                continue  # counted under inputs, not as an evaluated country
            release_ids |= {o.release_id for _, o in inputs}
            bad = [c for c in res["checks"] if not c["passed"]]
            failed.update(c["check"] for c in bad)
            if res["eligible"]:
                eligible.append(iso3)
            else:
                ineligible.append({"iso3": iso3, "failed_checks": bad, "gaps": res["gaps"]})
        rel = s.execute(select(SourceRelease.dataset_id, func.count(SourceRelease.id),
                               func.max(SourceRelease.retrieved_at))
                        .where(SourceRelease.id.in_(release_ids)).group_by(SourceRelease.dataset_id)).all() \
            if release_ids else []
        out[pid] = {
            "mode": "on_request", "last_calculated": calculated, "as_of": today.isoformat(),
            "countries_evaluated": len(eligible) + len(ineligible), "eligible": len(eligible),
            "ineligible": len(ineligible), "eligible_countries": eligible, "ineligible_countries": ineligible,
            "failed_checks": dict(sorted(failed.items())),
            "method_version": PRODUCTS[pid]["version"], "validity_policy": V.POLICY_VERSION,
            "input_versions": [{"dataset_id": d, "releases": n, "latest_retrieved_at": t.isoformat() if t else None}
                               for d, n, t in sorted(rel)],
            "review_status": REVIEW_STATUS, "publication_status": PUBLICATION_STATUS,
        }
    return out


def run_product(s: Session, product_id: str, iso3: str, actor_id: str | None = None,
                today: date | None = None) -> ProductRun:
    params, res, inputs = compute(s, product_id, iso3, today)
    return persist_run(s, product_id, params, res, inputs, actor_id)


# ------------------------------------------------------------------ review and publication: country briefs
BRIEF_WORKFLOW = "food_security_situation"


def prepare_brief(s: Session, iso3: str, actor_id: str | None = None, title: str | None = None,
                  audience: str | None = None, today: date | None = None) -> tuple[Brief, BriefVersion]:
    """The four M1 products for one country persisted as runs with their inputs, frozen into an evidence pack and
    drafted as a brief by the deterministic template. The brief then goes through the ordinary review and
    publication rules (services/review.py): nothing here reviews or publishes anything."""
    from app.services.briefs import create_evidence_pack, draft_brief
    today = today or date.today()
    runs = [run_product(s, pid, iso3, actor_id, today) for pid in M1_PRODUCTS]
    if not any(r.status == "accepted" for r in runs):
        raise ValueError(f"no M1 product gives an eligible result for {iso3}: there is nothing to review")
    c = s.get(Country, iso3)
    name = c.name_en if c else iso3
    title = title or f"{name}: food security and nutrition situation, {today:%B %Y}"
    pack = create_evidence_pack(s, title=title, product_run_ids=[r.id for r in runs], actor_id=actor_id)
    return draft_brief(s, workflow=BRIEF_WORKFLOW, pack_id=pack.id, title=title, audience=audience,
                       geography={"iso3": iso3}, period={"as_of": today.isoformat()}, actor_id=actor_id)


def country_briefs(s: Session, iso3: str, internal: bool) -> list[dict]:
    """The country's M1 briefs, newest first: every state for analysts, published ones only for the public."""
    q = select(Brief).where(Brief.workflow == BRIEF_WORKFLOW).order_by(Brief.created_at.desc(), Brief.id)
    if not internal:
        q = q.where(Brief.published_version.is_not(None))
    out = []
    for b in s.scalars(q):
        if (b.geography or {}).get("iso3") != iso3:
            continue
        pub = s.scalar(select(Publication).where(Publication.brief_id == b.id, Publication.status == "current")
                       .order_by(Publication.published_at.desc()).limit(1))
        out.append({"id": b.id, "title": b.title, "state": b.state, "created_at": b.created_at,
                    "as_of": (b.period or {}).get("as_of"),
                    "current_version": b.current_version if internal else b.published_version,
                    "published_version": b.published_version,
                    "publication": {"id": pub.id, "published_at": pub.published_at, "kind": pub.kind,
                                    "version": pub.brief_version} if pub else None})
    return out


def country_summary(s: Session, iso3: str, today: date | None = None) -> dict:
    """All four M1 products for one country, computed on request (not persisted), for pages; plus the country's
    full series per measure (trend charts), its conflict context (UCDP, shown by Module 6) and its key findings, on
    outcomes in people only. Countries are compared with their group in Module 8, from the overview."""
    today = today or date.today()
    out = {"iso3": iso3}
    for pid in M1_PRODUCTS:
        _, res, inputs = compute(s, pid, iso3, today)
        out[pid] = {"eligible": res["eligible"], "checks": res["checks"], "gaps": res["gaps"],
                    "outputs": res["outputs"], "inputs": len(inputs)}
    ov = overview(s, today)
    latest, earlier, _ = latest_points(s, iso3, [m for m in F.MEASURE_IDS if not m.startswith("acute_")])
    acute = out["acute_fi_situation"]["outputs"] if out["acute_fi_situation"]["eligible"] else None
    out["conflict"] = conflict_context(s, iso3)
    # FEWS NET's own assessment, summed up: the page leads with it only when no CH/IPC assessment is in force
    out["fews_net"] = fews_net_summary(s, iso3, today)
    out["findings"] = F.key_findings(latest=latest, earlier=earlier, acute=acute, today=today,
                                     fews_net=out["fews_net"])
    out["series"] = {mid: [_compact(p) for p in ov["_points"].get(mid, {}).get(iso3, [])] for mid in _value_ids()}
    out["people"] = people_numbers(s, iso3)
    out["fies_by_sex"] = fies_by_sex(s, iso3)
    out["anaemia_check"] = anaemia_check(s, iso3)
    # the latest reviewed and published country brief, if any: the figures above are not reviewed
    out["brief"] = next((b for b in country_briefs(s, iso3, internal=False) if b["publication"]), None)
    # what M1 holds (imports), and published releases it does not hold (approved notices): apart from validity
    out["availability"] = notices.availability(s, iso3)
    out["notices"] = notices.for_country(s, iso3, today=today)
    return out


def people_numbers(s: Session, iso3: str) -> dict:
    """The latest published number of people behind each share, by the share's measure id, with its own period: the page
    sets a number beside a share only when the two periods are the same."""
    out = {}
    for mid, ind in F.PEOPLE_OF.items():
        rows = [o for o in _available(s, iso3, ind) if o.value is not None]
        if rows:
            out[mid] = {"indicator": ind, **_compact(_point(rows[-1]))}
    return out


def anaemia_check(s: Session, iso3: str) -> dict | None:
    """How the anaemia share shown (UNICEF) stands against WHO's own value for the same year: agrees, differs, fallback (the
    value is WHO's), no_who_value, no_unicef_value, or unavailable (WHO was out of reach at the last load)."""
    rows = [o for o in _available(s, iso3, "anaemia_women_prevalence") if o.value is not None]
    if not rows:
        return None
    o, a = rows[-1], rows[-1].attrs or {}
    return {"status": a.get("who_check") or "unavailable", "period": a.get("time_period") or str(o.period_start.year),
            "value": o.value, "who_value": a.get("who_value"), "observation_id": o.id}


FIES_BY_SEX = (("fies_moderate_severe_prevalence", "fies_moderate_severe_people"),
               ("fies_severe_prevalence", "fies_severe_people"))


def fies_by_sex(s: Session, iso3: str) -> list[dict]:
    """Food insecurity (FIES) among adult women and adult men, latest period with both, as published: share and number with
    their intervals. The two numbers are of adults and do not add up to the national one."""
    out = []
    for share_id, people_id in FIES_BY_SEX:
        by: dict[tuple, dict] = {}
        for what, ind in (("share", share_id), ("people", people_id)):
            for o in _available(s, iso3, f"{ind}_by_sex"):
                if o.value is not None:
                    by.setdefault((o.period_start, o.period_end), {})[(what, (o.attrs or {}).get("group"))] = o
        full = [k for k, v in by.items() if ("share", "F") in v and ("share", "M") in v]
        if not full:
            continue
        k = max(full)
        group = lambda g: {w: _gval(by[k][(w, g)]) if (w, g) in by[k] else None for w in ("share", "people")}  # noqa: E731
        out.append({"measure": share_id, "period": _point(by[k][("share", "F")]).label, "women": group("F"), "men": group("M")})
    return out


def analysis_areas(s: Session, iso3: str, situation: str, start: date, end: date) -> dict | None:
    """The areas of one CH/IPC analysis as published (official area phase, people by phase), for a table. The
    source publishes no area boundaries, so these are never drawn on a map."""
    for o in _available(s, iso3, "acute_fi_phase3plus"):
        a = o.attrs or {}
        if o.period_start != start or o.period_end != end or a.get("situation") != situation:
            continue
        areas = []
        for r in a.get("areas") or []:
            ph = r.get("phases") or []
            pop = r.get("population")
            p3 = sum(v or 0 for v in ph[2:5]) if len(ph) == 5 else None
            p4 = sum(v or 0 for v in ph[3:5]) if len(ph) == 5 else None
            areas.append({**r, "phase3plus": p3, "phase4plus": p4,
                          "share_phase3plus_pct": round(100 * p3 / pop, 1) if pop and p3 is not None else None})
        areas.sort(key=lambda r: (-(r["phase_class"] or 0), -(r["phase3plus"] or 0), r.get("adm1") or "",
                                  r.get("area") or ""))
        return {"iso3": iso3, "situation": situation, "period_start": start.isoformat(),
                "period_end": end.isoformat(), "classification_system": a.get("classification_system"),
                "analysis_cycle": a.get("analysis_cycle"), "dataset_id": o.dataset_id, "observation_id": o.id,
                "flags": list(o.quality_flags or []), "areas": areas,
                "boundaries": None,
                "note": "Areas as published, with their official phase where the source gives one (the Cadre Harmonisé file "
                        "does, the IPC country file does not). Neither file gives area boundaries, so "
                        "the Hub does not map them. Phase 5 for an area is Famine; Phase 5 for people is "
                        "Catastrophe."}
    return None


# ------------------------------------------------------------------ all countries at once (map, comparison)
_OVERVIEW: dict = {}
OVERVIEW_TTL_S = 600


def _r(x: float) -> float:
    # values and bounds as stored, trimmed of float noise only: pages round once, for display, so the trend
    # table, the profile and the exports show the same digits (rounding here first turned 31.147 into 31.2)
    return round(x, 6)


def _compact(p: F.Point, full: bool = True) -> dict:
    """A point as pages read it: year it is shown under (`y`), value, period label, flags. `full` adds the period,
    source, evidence type, observation id and confidence bounds (one country's trend charts and their tables)."""
    d = {"y": F.year_of(p), "v": _r(p.value), "p": p.label}
    if p.flags:
        d["f"] = list(p.flags)
    if not full:
        return d
    u = p.uncertainty or {}
    d.update({"s": p.period_start.isoformat(), "e": p.period_end.isoformat(), "d": p.dataset, "t": p.evidence_type,
              "id": p.observation_id, "vs": p.validation})
    if isinstance(u.get("lower_bound"), (int, float)) and isinstance(u.get("upper_bound"), (int, float)):
        d["lo"], d["hi"] = _r(u["lower_bound"]), _r(u["upper_bound"])
    return d


SDG_NUMBERS = ("stunted_children_modelled",)


def _number_point(o: Observation) -> dict:
    """A number-of-children point for the SDG reading: year, value, period label and the published bounds."""
    d = {"y": o.period_start.year, "v": _r(o.value), "p": str(o.period_start.year)}
    u = o.uncertainty or {}
    if isinstance(u.get("lower_bound"), (int, float)) and isinstance(u.get("upper_bound"), (int, float)):
        d["lo"], d["hi"] = _r(u["lower_bound"]), _r(u["upper_bound"])
    return d


def _value_ids() -> list[str]:
    return [m for m in F.MEASURE_IDS if not m.startswith("acute_")]


def _fingerprint(s: Session, wanted: list[str]) -> tuple:
    """What the cached overview was built from: the database, the rows it read and the last load. A new load or
    a revision changes it, so the cache never serves figures older than the database."""
    n = s.scalar(select(func.count(Observation.id)).where(Observation.indicator_id.in_(wanted)))
    last = s.scalar(select(func.max(IngestionRun.finished_at)))
    return (str(s.get_bind().url), n, last.isoformat() if last else None)


def overview(s: Session, today: date | None = None) -> dict:
    """Every member State's series for each M1 measure, and its CH/IPC analyses, from one query. Cached for ten
    minutes per process and data fingerprint (the page asks for it on every country change)."""
    today = today or date.today()
    value_ids = _value_ids()
    wanted = value_ids + list(ACUTE) + ["population_total", "population_under5", *SDG_NUMBERS]
    key = (today, _fingerprint(s, wanted))
    hit = _OVERVIEW.get(key)
    if hit and time.monotonic() - hit[0] < OVERVIEW_TTL_S:
        return hit[1]
    with BUILD_LOCK:
        hit = _OVERVIEW.get(key)
        if hit and time.monotonic() - hit[0] < OVERVIEW_TTL_S:
            return hit[1]
        out = _overview(s, today, value_ids, wanted)
        _OVERVIEW.clear()
        _OVERVIEW[key] = (time.monotonic(), out)
    return out


def _overview(s: Session, today: date, value_ids: list[str], wanted: list[str]) -> dict:
    rows = s.scalars(select(Observation).where(
        Observation.indicator_id.in_(wanted), Observation.availability == "available",
        Observation.restricted.is_(False), Observation.value.is_not(None))
        .order_by(Observation.period_start, Observation.period_end)).all()
    by: dict[tuple[str, str], list[Observation]] = {}
    for o in rows:
        by.setdefault((o.indicator_id, o.iso3), []).append(o)
    for k in [k for k in by if k[0] in ACUTE]:
        by[k] = one_distributor(by[k])
    countries = [{"iso3": c.iso3, "name_en": c.name_en, "name_fr": c.name_fr}
                 for c in s.scalars(select(Country).order_by(Country.name_en))]
    inds = {i.id: i for i in s.scalars(select(Indicator).where(Indicator.id.in_(value_ids + list(ACUTE))))}
    points: dict[str, dict[str, list[F.Point]]] = {}
    series: dict[str, dict[str, list[dict]]] = {}
    for (ind, iso3), obs in by.items():
        if ind not in value_ids:
            continue
        pts = [_point(o) for o in obs]
        points.setdefault(ind, {})[iso3] = pts
        series.setdefault(ind, {})[iso3] = [_compact(p, full=False) for p in pts]
    acute: dict[str, dict] = {}
    for c in countries:
        iso3 = c["iso3"]
        an, _ = _analyses_from(by.get(("acute_fi_phase3plus", iso3), []),
                               by.get(("acute_fi_population_analysed", iso3), []))
        an = [a for a in an if a.analysed]
        if not an:
            continue
        pop = by.get(("population_total", iso3), [])
        by_year = {y: o.value for y, o in population_by_year(pop).items()}
        # `national_population` here is the latest on record; each analysis is compared with its own year's
        acute[iso3] = {"analyses": [_acute_compact(a.out(by_year, today))
                                    for a in sorted(an, key=lambda a: (a.period_start, a.situation))],
                       "national_population": pop[-1].value if pop else None}
    # national population of every member State with a value (not only CH countries), for population-weighted
    # group estimates: the latest value and its year
    population = {iso3: {"v": _r(obs[-1].value), "y": obs[-1].period_start.year}
                  for (ind, iso3), obs in sorted(by.items()) if ind == "population_total" and obs}
    # under-five population by year (UN WPP via UNICEF DM), the weight for the modelled child-nutrition series
    population_under5 = {iso3: {str(o.period_start.year): _r(o.value) for o in obs}
                         for (ind, iso3), obs in sorted(by.items()) if ind == "population_under5" and obs}
    # numbers of children affected, for the SDG 2.2 reading (the WHA stunting target is a number): year, value,
    # period label and the published bounds; kept out of `series` so they are never a map or ranking measure
    sdg_numbers = {ind: {iso3: [_number_point(o) for o in obs] for (i2, iso3), obs in sorted(by.items())
                         if i2 == ind and obs} for ind in SDG_NUMBERS}
    datasets: dict[str, set[str]] = {}
    for (ind, _), obs in by.items():
        datasets.setdefault(ind, set()).update(o.dataset_id for o in obs)
    measures = []
    for m in F.MEASURES:
        i = inds.get(m["id"]) or inds.get("acute_fi_phase3plus")
        src = datasets.get(m["id"], set()) if m["id"] in value_ids else datasets.get("acute_fi_phase3plus", set())
        measures.append({**m, "name": i.name if i and m["id"] in inds else None,
                         "stale_after_days": i.stale_after_days if i else None,
                         "expire_after_days": i.expire_after_days if i else None, "datasets": sorted(src)})
    fresh = {mid: {iso3: freshness(v[-1].period_end, next(
        (m["stale_after_days"] for m in measures if m["id"] == mid), None), next(
        (m["expire_after_days"] for m in measures if m["id"] == mid), None), today)
        for iso3, v in per.items() if v} for mid, per in points.items()}
    out = {"as_of": today.isoformat(), "countries": countries, "measures": measures, "series": series,
           "acute": acute, "population": population, "population_under5": population_under5,
           "sdg_numbers": sdg_numbers, "sdg_targets": nutrition_targets.out(),
           "kampala_targets": nutrition_targets.kampala_out(),
           "validity_policy": V.POLICY, "freshness": fresh, "_points": points,
           "findings_rules": F.FINDINGS_RULES}
    return out


_ACUTE_KEEP = ("situation", "period_start", "period_end", "phase3plus", "population_analysed", "share_phase3plus_pct",
               "classification_system", "flags", "analysed_share_of_national_pct",
               "national_population_year", "phases", "phase_share_pct", "areas_by_phase", "highest_area_phase", "famine_areas", "areas_analysed", "analysis_cycle",
               "assessment_type", "validity", "coverage", "evidence_age_days")


def _acute_compact(a: dict) -> dict:
    return {k: a[k] for k in _ACUTE_KEEP if k in a and a[k] not in (None, [])}


def overview_public(s: Session, today: date | None = None) -> dict:
    return {k: v for k, v in overview(s, today).items() if not k.startswith("_")}


# ------------------------------------------------------------------ nutrition by population group (JME breakdowns)
GROUP_MEASURES = (("stunting_prevalence", "stunting_prevalence_by_group"),
                  ("wasting_prevalence", "wasting_prevalence_by_group"),
                  ("overweight_prevalence", "overweight_prevalence_by_group"))
MODELLED_BY_SEX = (("stunting_prevalence_modelled", "stunting_prevalence_modelled_by_sex"),
                   ("overweight_prevalence_modelled", "overweight_prevalence_modelled_by_sex"))
GROUP_ORDER = ("sex", "age", "residence", "wealth_quintile", "maternal_education")
GROUPS_NOTE = ("Survey breakdowns from one survey at a time (JME): groups are compared within that survey only, "
               "never across surveys or with the modelled series. Per measure, the latest survey that gives the "
               "breakdowns by sex, residence and wealth together; else the latest survey with any breakdown. The "
               "95% intervals are as published; groups whose intervals overlap may not differ.")
FULL_BREAKDOWN = {"sex", "residence", "wealth_quintile"}


def _gval(o: Observation) -> dict:
    u = o.uncertainty or {}
    return {"value": o.value, "lower": u.get("lower_bound"), "upper": u.get("upper_bound"),
            "weighted_sample_size": (o.attrs or {}).get("weighted_sample_size"), "observation_id": o.id}


SURVEY_MEASURES = {"food_consumption_poor_pct": "poor", "food_consumption_borderline_pct": "borderline",
                   "rcsi_mean": "rcsi"}


def household_surveys(s: Session, iso3: str) -> dict:
    """The latest FAO DIEM round of a country: food consumption and coping per surveyed unit. No national figure is
    given or computed, and units are not compared across rounds (the units surveyed change)."""
    rows = [o for i in SURVEY_MEASURES for o in _available(s, iso3, i)]
    base = {"iso3": iso3, "source": "FAO Data in Emergencies (DIEM), via HDX, CC BY 4.0"}
    if not rows:
        return base | {"round": None, "units": [], "earlier_rounds": 0}
    last = max(o.attrs["round"] for o in rows)
    now = [o for o in rows if o.attrs["round"] == last]
    units: dict[str, dict] = {}
    for o in now:
        a = o.attrs
        u = units.setdefault(o.geography_label, {"name": o.geography_label, "level": o.geography_level, "pcode": a["pcode"],
                                                 "households": a["households"], "poor": None, "borderline": None,
                                                 "rcsi": None, "small_sample": "small_sample" in (o.quality_flags or [])})
        u[SURVEY_MEASURES[o.indicator_id]] = _gval(o)
    return base | {"round": last, "period_start": min(o.period_start for o in now).isoformat(),
                   "period_end": max(o.period_end for o in now).isoformat(),
                   "households": sum(u["households"] for u in units.values()),
                   "units": sorted(units.values(), key=lambda u: u["name"]),
                   "earlier_rounds": len({o.attrs["round"] for o in rows}) - 1}


FEWS_SCENARIOS = ("current", "near_term", "medium_term")
FEWS_RANGE_RECENT_DAYS = 120  # a range without a current map is summed up only this long after its month: the indicator's stale_after_days
FEWS_MONTHS = 24  # months given up to the last one estimated as current, before the projection


def fews_net_summary(s: Session, iso3: str, today: date | None = None) -> dict | None:
    """FEWS NET's latest current-scenario assessment in a few figures: the highest phase it maps, for which period, and its
    range of people in Phase 3 or above for the latest month it estimated as current (never a projection, and not always
    the month of the map). Without a current map in its latest report, the range alone while it is recent, with no phase; else
    None. The large shapes are not read."""
    today = today or date.today()
    a = Observation.attrs
    rows = {ind: s.execute(select(
        Observation.id, Observation.value, Observation.period_start, Observation.period_end, Observation.uncertainty,
        a["scenario"].as_string().label("scenario"), a["reporting_date"].as_string().label("reported")).where(
        Observation.iso3 == iso3, Observation.indicator_id == ind, Observation.availability == "available",
        Observation.restricted.is_(False)).order_by(Observation.period_start)).all()
        for ind in ("fewsnet_highest_phase", "fewsnet_phase3plus_range")}
    maps = rows["fewsnet_highest_phase"]
    last = max((o.reported for o in maps), default=None)
    now = next((o for o in maps if o.reported == last and o.scenario == "current"), None)
    month = next((o for o in reversed(rows["fewsnet_phase3plus_range"]) if o.scenario == "current"), None)
    if now is None and (month is None or (today - month.period_end).days > FEWS_RANGE_RECENT_DAYS):
        return None
    of = now or month  # the period is the map's, or that of the range when it stands alone
    return {"source": "FEWS NET, via HDX, CC BY 4.0", "reporting_date": of.reported,
            "highest_phase": int(now.value) if now else None,
            "period_start": of.period_start.isoformat(), "period_end": of.period_end.isoformat(),
            "ended": of.period_end < today,
            "people": {"month": month.period_start.isoformat(), "low": month.uncertainty["lower_bound"],
                       "high": month.uncertainty["upper_bound"]} if month else None,
            "observation_ids": [o.id for o in (now, month) if o]}


def relative_path(d: str) -> str:
    """The same outline in relative steps, about a third shorter: "M1,2L1.2,2L1.2,2.4Z" -> "M1,2l.2,0 0,.4Z". Counted in
    whole tenths of a pixel, the precision the outlines are stored with, so every point stays where it was; a path
    written any other way is returned as it is."""
    num = lambda n: (f"{n / 10:g}".replace("0.", ".", 1) if abs(n) < 10 else f"{n / 10:g}")  # noqa: E731
    out = []
    for ring in d.split("Z")[:-1]:
        pts = []
        for p in ring[1:].split("L"):
            xy = [float(v) * 10 for v in p.split(",")]
            if any(abs(v - round(v)) > 1e-6 for v in xy):
                return d
            pts.append([round(v) for v in xy])
        steps = " ".join(f"{num(b[0] - a[0])},{num(b[1] - a[1])}" for a, b in zip(pts, pts[1:], strict=False))
        out.append(f"M{pts[0][0] / 10:g},{pts[0][1] / 10:g}" + (f"l{steps}" if steps else "") + "Z")
    return "".join(out)


def fews_net(s: Session, iso3: str, today: date | None = None, scenario: str | None = None) -> dict:
    """FEWS NET's own assessment, apart from CH/IPC: its latest phase maps, one per scenario, and its monthly population
    ranges. Never joined to, compared with or used in place of a consensus analysis. The outlines are nearly all of the
    answer: with `scenario`, only that map's are given and the others' are null; "shown" is the map a page opens with, the
    one whose period is running, else the last."""
    today = today or date.today()
    base = {"iso3": iso3, "source": "FEWS NET, via HDX, CC BY 4.0"}
    maps = _available(s, iso3, "fewsnet_highest_phase")
    last = max((o.attrs["reporting_date"] for o in maps), default=None)
    out = []
    latest = sorted((o for o in maps if o.attrs["reporting_date"] == last),
                    key=lambda o: FEWS_SCENARIOS.index(o.attrs["scenario"]))
    if scenario == "shown" and latest:
        scenario = next((o for o in latest if o.period_end >= today), latest[-1]).attrs["scenario"]
    light = lambda shapes: [z | {"d": relative_path(z["d"])} for z in shapes]  # noqa: E731
    for o in latest:
        a = o.attrs
        drawn = scenario is None or a["scenario"] == scenario
        out.append({"scenario": a["scenario"], "period_start": o.period_start.isoformat(),
                    "period_end": o.period_end.isoformat(), "ended": o.period_end < today, "highest_phase": int(o.value),
                    "zones": light(a["zones"]) if drawn else None,
                    "settlements": light(a["settlements"]) if drawn else None,
                    "unmapped": relative_path(a["unmapped"]) if drawn else None,
                    "observation_id": o.id})
    rows = _available(s, iso3, "fewsnet_phase3plus_range")
    current = [o for o in rows if o.attrs["scenario"] == "current"]
    newest = max((o.period_start for o in current), default=None)
    # one estimate per month: the projection only where no current one was published (December 2024 to May 2025, and ahead)
    known = {o.period_start for o in current}
    first = date(newest.year - FEWS_MONTHS // 12, newest.month, 1) if newest else date.min
    shown = sorted((o for o in rows if (o.attrs["scenario"] == "current" or o.period_start not in known)
                    and o.period_start > first), key=lambda o: o.period_start)
    people = [{"month": o.period_start.isoformat(), "scenario": o.attrs["scenario"], "low": o.uncertainty["lower_bound"],
               "high": o.uncertainty["upper_bound"], "reporting_date": o.attrs["reporting_date"], "observation_id": o.id}
              for o in shown]
    return base | {"maps": {"reporting_date": last, "scenarios": out} if out else None, "people": people,
                   "people_last_month": people[-1]["month"] if people else None,
                   "people_ended": bool(people) and max(o.period_end for o in shown) < today}


def nutrition_groups(s: Session, iso3: str) -> dict:
    """The latest survey with breakdowns per nutrition measure: the survey's national total and its groups by sex,
    age in months, residence, wealth quintile and mother's education; and the modelled series by sex for their latest year."""
    surveys = []
    for total_id, group_id in GROUP_MEASURES:
        rows = _available(s, iso3, group_id)
        if not rows:
            continue
        key = lambda o: (o.period_start, (o.attrs or {}).get("time_period"), (o.attrs or {}).get("data_source"))  # noqa: E731
        dims: dict[tuple, set] = {}
        for o in rows:
            dims.setdefault(key(o), set()).add((o.attrs or {}).get("dimension"))
        last = max(dims, key=lambda k: (FULL_BREAKDOWN <= dims[k], k))
        pick = [o for o in rows if key(o) == last]
        total = next((o for o in _available(s, iso3, total_id) if key(o) == last), None)
        groups = {}
        for o in pick:
            a = o.attrs or {}
            groups.setdefault(a.get("dimension"), []).append({"group": a.get("group"), "label": a.get("group_label"),
                                                              **_gval(o)})
        order = {g: i for i, g in enumerate(("M", "F", "M0T5", "M6T11", "M12T23", "M24T35", "M36T47", "M48T59",
                                             "U", "R", "Q1", "Q2", "Q3", "Q4", "Q5", "ISCED11A_01",
                                             "ISCED11_1", "AGG_2_3", "AGG_5T8"))}
        surveys.append({
            "measure": total_id, "indicator_id": group_id, "survey": last[2], "time_period": last[1],
            "year": last[0].year, "total": _gval(total) if total else None,
            "full_breakdown": FULL_BREAKDOWN <= dims[last],
            "later_surveys_with_fewer_breakdowns": sorted({k[2] for k in dims if k > last}),
            "dimensions": [{"dimension": d, "groups": sorted(groups[d], key=lambda g: order.get(g["group"], 99))}
                           for d in GROUP_ORDER if d in groups]})
    modelled = []
    for total_id, sex_id in MODELLED_BY_SEX:
        rows = _available(s, iso3, sex_id)
        if not rows:
            continue
        year = max(o.period_start for o in rows)
        by = {(o.attrs or {}).get("group"): o for o in rows if o.period_start == year}
        total = next((o for o in _available(s, iso3, total_id) if o.period_start == year), None)
        modelled.append({"measure": total_id, "indicator_id": sex_id, "year": year.year,
                         "total": _gval(total) if total else None,
                         "boys": _gval(by["M"]) if "M" in by else None,
                         "girls": _gval(by["F"]) if "F" in by else None})
    return {"iso3": iso3, "surveys": surveys, "modelled_by_sex": modelled, "note": GROUPS_NOTE,
            "source": "UNICEF/WHO/World Bank Joint Malnutrition Estimates (UNICEF SDMX NUTRITION dataflow)"}
