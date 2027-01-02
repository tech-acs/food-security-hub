"""One availability and readiness model, shared by the landing page, overview, module pages, profiles and exports.

Four dimensions are kept apart on purpose (a value in one never implies a value in another):

- Acquisition: per dataset `planned | sample-verified | operational | blocked`, plus `running` only while an
  ingestion run is actually in progress. A source *family* is summarised from its named components, so a family
  with one connected product is reported as partially connected, naming that product.
- Evidence: per country and indicator, coverage counts only records whose value is available (a reported zero is
  a value; a reporting-gap placeholder is not), with reference period, freshness and the quality flags carried by
  those records.
- Product readiness: method implemented -> required inputs available -> eligible result recorded -> published.
- Reuse: each dataset's licence and redistribution terms, reported as recorded in the registry.

Everything here reads precomputed views or small registry tables; nothing scans the observations table (`_mark_ahead`
reads the newest periods of the few indicators with one running past today, through an index).
"""
from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import bindparam, func, select, text
from sqlalchemy.orm import Session

from app.analytics.registry import PRODUCTS
from app.models import Brief, Dataset, IngestionRun, Observation, ProductRun, Publication
from app.security import Principal
from app.services.food_security import evaluate_products

# --------------------------------------------------------------------------------------------- acquisition
ACQUISITION_ORDER = ("operational", "sample-verified", "blocked", "planned")
RUN_STALE_AFTER = timedelta(hours=6)  # a run still marked running after this is reported as stalled, not running

# Named components of each registered family. A family is "connected" only when every component is operational;
# the component names are what the interface shows, so a broad family name never stands in for one product.
# (key, English label, French label, dataset ids)
FAMILY_COMPONENTS: dict[str, list[tuple[str, str, str, list[str]]]] = {
    "P01": [("market_prices", "WFP VAM market prices (via HDX)", "Prix de marché WFP VAM (via HDX)",
             ["wfp-hdx-food-prices"]),
            ("outcomes", "HungerMap LIVE food-insecurity outcome feed",
             "Flux de résultats d'insécurité alimentaire HungerMap LIVE", [])],
    "P02": [("classification", "FEWS NET phase maps", "Cartes des phases de FEWS NET", ["fewsnet-hdx-classification"]),
            ("population", "FEWS NET population estimates", "Estimations de population de FEWS NET",
             ["fewsnet-population-estimates"])],
    "P03": [("food_security", "FAO DIEM household surveys: food consumption and coping",
             "Enquêtes auprès des ménages DIEM de la FAO : consommation alimentaire et adaptation",
             ["fao-diem-food-security"]),
            ("other_themes", "FAO DIEM shocks, crops and livestock", "DIEM (FAO) : chocs, cultures et élevage", [])],
    "P04": [("ipc", "IPC analysed and classified populations", "Populations analysées et classées IPC",
             ["ipc-hdx-afi"]),
            ("ipc_amn", "IPC acute malnutrition (API key needed)", "Malnutrition aiguë IPC (clé d'API requise)",
             ["ipc-api-population"]),
            ("ch", "Cadre Harmonisé results", "Résultats du Cadre Harmonisé", ["fsnwg-cadre-harmonise"])],
    "P07": [("qcl_bulk", "FAOSTAT crops and livestock production (bulk download)",
             "Production agricole et animale FAOSTAT (téléchargement groupé)", ["faostat-bulk-qcl"]),
            ("fs_bulk", "FAOSTAT food security indicators: undernourishment and FIES (bulk download)",
             "Indicateurs de sécurité alimentaire FAOSTAT : sous-alimentation et FIES (téléchargement groupé)",
             ["faostat-bulk-fs"]),
            ("cahd_bulk", "FAOSTAT cost and affordability of a healthy diet (bulk download)",
             "Coût et accessibilité financière d'une alimentation saine FAOSTAT (téléchargement groupé)",
             ["faostat-bulk-cahd"]),
            ("api", "FAOSTAT data API (other domains)", "API de données FAOSTAT (autres domaines)", ["faostat-api"])],
    "A01": [("comtrade_annual", "UN Comtrade annual bilateral trade", "Commerce bilatéral annuel UN Comtrade",
             ["comtrade-annual-bilateral"]),
            ("comtrade_monthly", "UN Comtrade monthly trade", "Commerce mensuel UN Comtrade", []),
            ("wits", "WITS tariff and trade indicators", "Indicateurs tarifaires et commerciaux WITS", [])],
    "A02": [("chirps", "CHIRPS rainfall per admin 1 (v3, Hub-processed; v2 history via WFP/HDX)",
             "Pluviométrie CHIRPS par unité admin 1 (v3, traitée par le Hub ; historique v2 via WFP/HDX)",
             ["chirps-v3-admin1", "wfp-hdx-rainfall"]),
            ("era5_land", "ERA5-Land temperature and soil moisture per admin 1 (Hub-processed monthly means)",
             "Température et humidité du sol ERA5-Land par unité admin 1 (moyennes mensuelles traitées par le Hub)",
             ["era5-land-admin1"]),
            ("vhi", "Vegetation health per admin 1, weekly (NOAA STAR)", "Santé de la végétation par unité admin 1, hebdomadaire (NOAA STAR)",
             ["noaa-star-vhi"])],
    "A03": [("nmme", "Seasonal rainfall and temperature outlook per admin 1 (NOAA NMME)",
             "Prévisions saisonnières de pluie et de température par unité admin 1 (NMME, NOAA)",
             ["noaa-nmme-seasonal"]),
            ("c3s", "Copernicus C3S seasonal forecasts and regional climate outlooks",
             "Prévisions saisonnières C3S de Copernicus et perspectives climatiques régionales", ["c3s-seas5-seasonal"])],
    "A04": [("jme", "UNICEF/WHO/World Bank Joint Malnutrition Estimates",
             "Estimations conjointes de la malnutrition UNICEF/OMS/Banque mondiale", ["unicef-jme-nutrition"]),
            ("surveys", "Household survey microdata", "Microdonnées d'enquêtes auprès des ménages", [])],
    "A05": [("wdi_population", "World Bank WDI national population totals",
             "Population nationale totale (WDI, Banque mondiale)", ["wb-wdi-population"]),
            ("wpp", "UN WPP detailed projections", "Projections détaillées UN WPP", []),
            ("worldpop", "WorldPop gridded population", "Population maillée WorldPop", ["worldpop-admin1"])],
    "A06": [("pip", "World Bank PIP poverty and inequality", "Pauvreté et inégalités PIP (Banque mondiale)",
             ["wb-pip-poverty"]),
            ("aspire", "World Bank ASPIRE social protection", "Protection sociale ASPIRE (Banque mondiale)",
             ["wb-aspire"])],
    "A07": [("unhcr", "UNHCR population statistics", "Statistiques de population du HCR", ["unhcr-population"]),
            ("dtm", "IOM Displacement Tracking Matrix (baseline IDP figures)",
             "Matrice de suivi des déplacements de l'OIM (chiffres de référence des déplacés internes)",
             ["iom-dtm-baseline"]),
            ("ucdp", "UCDP conflict events", "Événements de conflit UCDP", ["ucdp-ged"])],
    "A08": [("ilostat", "ILOSTAT minimum wages and average earnings", "Salaires minimums et gains moyens ILOSTAT",
             ["ilostat-wages"]),
            ("national", "National CPI, household resources and programme records (country agreements)",
             "Prix à la consommation nationaux, ressources des ménages et registres de programmes (accords nationaux)", ["a08-planned"])],
}


def _best(statuses: list[str]) -> str:
    for s in ACQUISITION_ORDER:
        if s in statuses:
            return s
    return "planned"


def family_connection(family_id: str, family_name: str, datasets: list[dict], now: datetime | None = None) -> dict:
    """Summarise a family from its named components. `datasets` are the dataset dicts served by /sources."""
    now = now or datetime.now(UTC)
    by_id = {d["id"]: d for d in datasets}
    concrete = [d for d in datasets if not d["id"].endswith("-planned")]
    spec = FAMILY_COMPONENTS.get(family_id) or [("main", family_name, family_name, [d["id"] for d in concrete])]
    components = []
    for key, en, fr, ids in spec:
        statuses = [by_id[i]["adapter_status"] for i in ids if i in by_id]
        components.append({"key": key, "name_en": en, "name_fr": fr, "datasets": [i for i in ids if i in by_id],
                           "status": _best(statuses) if statuses else "planned"})
    states = [c["status"] for c in components]
    if all(s == "operational" for s in states):
        status = "connected"
    elif "operational" in states:
        status = "partial"
    elif "sample-verified" in states:
        status = "sample-verified"
    elif "blocked" in states:
        status = "blocked"
    else:
        status = "planned"
    running, stalled = [], []
    for d in concrete:
        r = d.get("last_run")
        if r and r["status"] == "running":
            started = r["started_at"]
            if started.tzinfo is None:
                started = started.replace(tzinfo=UTC)
            (running if now - started <= RUN_STALE_AFTER else stalled).append(d["id"])
    successes = [d["last_success_at"] for d in concrete if d.get("last_success_at")]
    return {"status": status, "components": components,
            "connected_datasets": [d["id"] for d in concrete if d["adapter_status"] == "operational"],
            "running": running, "stalled": stalled,
            "last_success_at": max(successes) if successes else None}


def running_datasets(db: Session) -> set[str]:
    cutoff = datetime.now(UTC) - RUN_STALE_AFTER
    return set(db.scalars(select(IngestionRun.dataset_id).where(IngestionRun.status == "running",
                                                                IngestionRun.started_at >= cutoff)))


# --------------------------------------------------------------------------------------------- evidence coverage
_COVERAGE_CACHE: dict[tuple, tuple[str, dict]] = {}


def data_version(db: Session) -> str:
    """Changes whenever an ingestion run finishes or the coverage views are refreshed (which a scheduled load does
    after its run has finished), so cached coverage can never outlive the data."""
    v = db.execute(select(func.max(IngestionRun.finished_at), func.count()).select_from(IngestionRun)).one()
    marker = db.execute(text("select obj_description(to_regclass('observation_coverage'), 'pg_class')")).scalar()
    return f"{v[0]}|{v[1]}|{marker}"


def coverage(db: Session, iso3_list: list[str], p: Principal) -> dict[str, dict]:
    """iso3 -> indicator -> {n, first, last, markets, commodities, datasets, flags}, plus `ahead` ({start, type}: the newest
    period and its kind of evidence) where that period runs past today. Only available values count."""
    key = (tuple(sorted(iso3_list)), p.can_access_restricted)
    version = data_version(db)
    hit = _COVERAGE_CACHE.get(key)
    if hit and hit[0] == version:
        return hit[1]
    out = _coverage_query(db, iso3_list, p)
    if len(_COVERAGE_CACHE) > 500:
        _COVERAGE_CACHE.clear()
    _COVERAGE_CACHE[key] = (version, out)
    return out


def _flags_view_exists(db: Session) -> bool:
    return db.execute(text("select to_regclass('observation_flags')")).scalar() is not None


AHEAD_REACH = timedelta(days=730)  # no period running past today began longer ago; keeps the read on the period index


def _mark_ahead(db: Session, out: dict[str, dict], p: Principal) -> None:
    """Read the kind of evidence of each newest period that runs past today: few indicators have one."""
    today = date.today()
    inds = {i for c in out.values() for i, v in c.items() if v["last"] and v["last"] > today}
    if not inds:
        return
    q = select(Observation.iso3, Observation.indicator_id, Observation.period_end, func.min(Observation.period_start),
               func.min(Observation.evidence_type)).where(
        Observation.indicator_id.in_(inds), Observation.period_start > today - AHEAD_REACH, Observation.period_end > today, Observation.iso3.in_(list(out)),
        Observation.availability == "available")
    if not p.can_access_restricted:
        q = q.where(Observation.restricted.is_(False))
    # min(type): where an analysis and a projection end together, "consensus_classification" comes first
    for iso3, ind, end, start, kind in db.execute(q.group_by(Observation.iso3, Observation.indicator_id, Observation.period_end)):
        cell = out.get(iso3, {}).get(ind)
        if cell is not None and cell["last"] == end:
            cell["ahead"] = {"start": start, "type": kind}


def _coverage_query(db: Session, iso3_list: list[str], p: Principal) -> dict[str, dict]:
    sql = text("""
        SELECT iso3, indicator_id, sum(n_available) AS n, min(first_period) AS first, max(last_period) AS last,
               sum(markets) AS markets, sum(commodities) AS commodities,
               array_agg(DISTINCT dataset_id) AS datasets
        FROM observation_coverage
        WHERE iso3 IN :isos AND n_available > 0 AND (:restricted OR NOT restricted)
        GROUP BY iso3, indicator_id""").bindparams(bindparam("isos", expanding=True))
    out: dict[str, dict] = {}
    if not iso3_list:
        return out
    for iso3, ind, n, first, last, nm, nc, ds in db.execute(sql, {"isos": iso3_list,
                                                                    "restricted": p.can_access_restricted}):
        out.setdefault(iso3, {})[ind] = dict(n=int(n), first=first, last=last, markets=int(nm), commodities=int(nc),
                                             datasets=sorted(ds), flags={})
    _mark_ahead(db, out, p)
    if _flags_view_exists(db):
        fsql = text("""
            SELECT iso3, indicator_id, flag, sum(n) AS n, max(last_period) AS last
            FROM observation_flags WHERE iso3 IN :isos AND (:restricted OR NOT restricted)
            GROUP BY iso3, indicator_id, flag""").bindparams(bindparam("isos", expanding=True))
        for iso3, ind, flag, n, last in db.execute(fsql, {"isos": iso3_list, "restricted": p.can_access_restricted}):
            cell = out.get(iso3, {}).get(ind)
            if cell is not None:
                cell["flags"][flag] = {"n": int(n), "last_period": last}
    return out


def latest_flags(cell: dict) -> list[str]:
    """Flags carried by records of the latest reference period (what a 'latest value' card must repeat)."""
    return sorted(f for f, v in (cell.get("flags") or {}).items() if v["last_period"] == cell["last"])


def missing_reason(dataset_ids: list[str], datasets: dict[str, Dataset], runs: dict[tuple[str, str], IngestionRun],
                   iso3: str) -> dict:
    """Why a country has no available value for an indicator, as a category plus per-source detail.

    Categories: failed_retrieval | no_value_returned | blocked | not_acquired | no_source.
    A provider's silence is never reported as confirmed non-reporting: 'no_value_returned' means the Hub's own
    acquisition succeeded and returned no value for this country.
    """
    detail, cats = [], []
    for ds_id in dataset_ids:
        d = datasets.get(ds_id)
        if d is None:
            continue
        r = runs.get((ds_id, iso3)) or runs.get((ds_id, "AFRICA"))
        if r is not None and r.status in ("unavailable", "failed", "quarantined"):
            cats.append("failed_retrieval")
            detail.append({"dataset_id": ds_id, "category": "failed_retrieval", "run_status": r.status,
                           "at": r.started_at})
        elif r is not None and r.status in ("succeeded", "no_change"):
            cats.append("no_value_returned")
            detail.append({"dataset_id": ds_id, "category": "no_value_returned", "at": r.started_at})
        elif d.adapter_status == "blocked":
            cats.append("blocked")
            detail.append({"dataset_id": ds_id, "category": "blocked", "reason": d.blocked_reason})
        else:
            cats.append("not_acquired")
            detail.append({"dataset_id": ds_id, "category": "not_acquired", "adapter_status": d.adapter_status})
    for c in ("no_value_returned", "failed_retrieval", "not_acquired", "blocked"):
        if c in cats:
            return {"category": c, "sources": detail}
    return {"category": "no_source", "sources": detail}


def latest_runs_by_scope(db: Session) -> dict[tuple[str, str], IngestionRun]:
    """Most recent ingestion run per (dataset, scope). Bounded: one row per pair via DISTINCT ON."""
    rows = db.scalars(select(IngestionRun).distinct(IngestionRun.dataset_id, IngestionRun.scope)
                      .order_by(IngestionRun.dataset_id, IngestionRun.scope, IngestionRun.started_at.desc())).all()
    return {(r.dataset_id, r.scope): r for r in rows}


# --------------------------------------------------------------------------------------------- product readiness
# Indicators each product needs for a country before any result can be eligible. Products whose inputs are not
# indicators (rasters) carry `input_status` in the analytics registry instead. A tuple is a set of alternatives,
# in order of preference: any one of them satisfies the input.
PRODUCT_INPUTS: dict[str, list[str | tuple[str, ...]]] = {
    "price_change": ["market_price"],
    "basket_cost": ["market_price"],
    # Household resources give affordability; a market-reported casual-labour wage gives only wage terms of trade
    # (labour days per basket), which the method accepts without any household-income inference.
    "purchasing_power": ["market_price", ("household_resource", "wage_rate")],
    "price_pressure": ["market_price"],
    "import_dependence": ["production_quantity", "import_quantity", "export_quantity"],
    "supplier_concentration": ["import_value"],
    "import_bill_sensitivity": ["import_value", "import_quantity"],
    "rainfall_anomaly_summary": ["rainfall_1m_anomaly_pct"],
    "acute_fi_situation": ["acute_fi_phase3plus", "acute_fi_population_analysed"],
    "assessment_timeline": ["acute_fi_phase3plus"],
    "nutrition_diet_profile": [("stunting_prevalence", "stunting_prevalence_modelled"),
                               ("undernourishment_prevalence", "fies_moderate_severe_prevalence",
                                "healthy_diet_cost_ppp")],
    "source_comparison": [("acute_fi_phase3plus", "fies_moderate_severe_prevalence"),
                          ("undernourishment_prevalence", "healthy_diet_unaffordable_pct")],
    "ag_stress_exposure": [],
    "population_exposure": [],
}
PRODUCT_WORKFLOW = {"price_change": "price_affordability", "basket_cost": "price_affordability",
                    "purchasing_power": "price_affordability", "price_pressure": "price_affordability",
                    "import_dependence": "supply_import_risk", "supplier_concentration": "supply_import_risk",
                    "import_bill_sensitivity": "supply_import_risk",
                    "acute_fi_situation": "food_security_situation", "assessment_timeline": "food_security_situation",
                    "nutrition_diet_profile": "food_security_situation", "source_comparison": "food_security_situation"}
STAGES = ("not_implemented", "method_implemented", "inputs_available", "eligible_result", "published")


def _persisted_evaluation(db: Session) -> dict[str, dict]:
    """For products whose runs are persisted: when they last ran, accepted and ineligible runs, the checks that
    failed, the method versions used."""
    out: dict[str, dict] = {}
    for pid, status, n, last in db.execute(select(ProductRun.product_id, ProductRun.status, func.count(),
                                                  func.max(ProductRun.created_at))
                                           .group_by(ProductRun.product_id, ProductRun.status)).all():
        e = out.setdefault(pid, {"mode": "persisted", "last_calculated": None, "runs_by_status": {},
                                 "failed_checks": {}, "method_versions": []})
        e["runs_by_status"][status] = int(n)
        if last and (e["last_calculated"] is None or last.isoformat() > e["last_calculated"]):
            e["last_calculated"] = last.isoformat()
    for pid, elig in db.execute(select(ProductRun.product_id, ProductRun.eligibility)
                                .where(ProductRun.status == "ineligible")).all():
        fc = out[pid]["failed_checks"]
        for c in (elig or {}).get("checks") or []:
            if not c.get("passed"):
                fc[c["check"]] = fc.get(c["check"], 0) + 1
    for pid, v in db.execute(select(ProductRun.product_id, ProductRun.product_version)
                             .where(ProductRun.status == "accepted").distinct()).all():
        out[pid]["method_versions"].append(v)
    for e in out.values():
        e["eligible"] = e["runs_by_status"].get("accepted", 0)
        e["ineligible"] = e["runs_by_status"].get("ineligible", 0)
        e["method_versions"].sort()
    return out


def product_readiness(db: Session, cov_all: dict[str, dict], module_id: str | None = None) -> list[dict]:
    """Per product: the four readiness dimensions and the furthest stage reached in order, with how the result
    was evaluated. M1 products are computed on request (never persisted): they are evaluated for every member
    State here, as the dashboard computes them, so an eligible result is counted where one exists."""
    runs = dict(db.execute(select(ProductRun.product_id, func.count()).where(ProductRun.status == "accepted")
                           .group_by(ProductRun.product_id)).all())
    on_request = evaluate_products(db) if module_id in (None, "M1") else {}
    persisted = _persisted_evaluation(db)
    published = dict(db.execute(select(Brief.workflow, func.count(func.distinct(Brief.id)))
                                .join(Publication, Publication.brief_id == Brief.id)
                                .where(Publication.status == "current").group_by(Brief.workflow)).all())
    out = []
    for pid, prod in PRODUCTS.items():
        if module_id and prod["module_id"] != module_id:
            continue
        needs = PRODUCT_INPUTS.get(pid, [])
        slots = [n if isinstance(n, tuple) else (n,) for n in needs]
        flat = [i for slot in slots for i in slot]
        input_status = prod.get("input_status")
        if input_status or not needs:
            countries: list[str] = []
        else:
            countries = sorted(iso for iso, inds in cov_all.items() if all(any(i in inds for i in sl) for sl in slots))
        missing_everywhere = [i for i in flat if not any(i in inds for inds in cov_all.values())]
        # For inputs with alternatives: which one each country would use (the first available, by preference)
        basis = {iso: next(i for i in sl if i in cov_all[iso]) for sl in slots if len(sl) > 1 for iso in countries}
        ev = on_request.get(pid) or persisted.get(pid)
        n_runs = int(on_request[pid]["eligible"]) if pid in on_request else int(runs.get(pid, 0))
        n_pub = int(published.get(PRODUCT_WORKFLOW.get(pid, ""), 0))
        if ev is not None and (pid not in on_request or n_pub):
            ev = {**ev, "review_status": "reviewed in a brief" if n_pub else "not_reviewed",
                  "publication_status": (f"{n_pub} current publications" if n_pub else "not_published")
                  if PRODUCT_WORKFLOW.get(pid) else "no_brief_workflow"}
        stage = "not_implemented"
        if prod.get("implemented"):
            stage = "method_implemented"
            if countries:
                stage = "inputs_available"
                if n_runs:
                    stage = "eligible_result"
                    if n_pub:
                        stage = "published"
        out.append({"id": pid, "module_id": prod["module_id"], "version": prod["version"],
                    "method_implemented": bool(prod.get("implemented")), "input_indicators": flat,
                    "input_alternatives": [list(sl) for sl in slots if len(sl) > 1],
                    "input_basis_by_country": basis or None,
                    "input_status": input_status, "inputs_missing_everywhere": missing_everywhere,
                    "countries_with_inputs": countries, "eligible_results": n_runs,
                    "published_briefs": n_pub, "workflow": PRODUCT_WORKFLOW.get(pid), "stage": stage,
                    "evaluation": ev})
    return out


def today() -> date:
    return datetime.now(UTC).date()
