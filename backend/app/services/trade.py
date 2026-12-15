"""Supply and import-risk services: persisted runs over accepted Comtrade and FAOSTAT observations."""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics import trade as T
from app.models import Observation, SourceRelease
from app.registry.commodities import CROSSWALK
from app.registry.country_groups import MEMBERSHIP, rec_members
from app.services.products import persist_run


def _year(y: int):
    return date(y, 1, 1)


def _trade_obs(s: Session, iso3: str, hs: str, year: int, flow: str, indicator: str) -> list[Observation]:
    return list(s.scalars(select(Observation).where(
        Observation.iso3 == iso3, Observation.commodity_id == f"hs:{hs}", Observation.flow == flow,
        Observation.indicator_id == indicator, Observation.period_start == _year(year),
        Observation.restricted.is_(False))))


def world(s: Session, iso3: str, hs: str, year: int, flow: str, indicator: str) -> Observation | None:
    return next((o for o in _trade_obs(s, iso3, hs, year, flow, indicator) if o.partner_iso3 == "WLD"), None)


def production(s: Session, iso3: str, fao_item: int, year: int) -> Observation | None:
    return s.scalar(select(Observation).where(
        Observation.iso3 == iso3, Observation.indicator_id == "production_quantity",
        Observation.commodity_id == f"fao:{fao_item}", Observation.period_start == _year(year)))


def run_supplier_concentration(s: Session, *, iso3: str, commodity: str, year: int, basis: str = "value",
                               actor_id: str | None = None, min_coverage: float = 0.9):
    c = CROSSWALK[commodity]
    ind = "import_value" if basis == "value" else "import_quantity"
    obs = _trade_obs(s, iso3, c["hs"], year, "import", ind)
    flows = [T.PartnerFlow(o.id, o.partner_iso3, (o.attrs or {}).get("partner_name"), o.value,
                           bool((o.attrs or {}).get("partner_is_group"))) for o in obs]
    res = T.supplier_concentration(flows, basis, min_coverage)
    params = dict(iso3=iso3, commodity=commodity, hs=c["hs"], year=year, basis=basis, min_coverage=min_coverage)
    return persist_run(s, "supplier_concentration", params, res, [("partner_flow", o) for o in obs], actor_id)


def run_import_dependence(s: Session, *, iso3: str, commodity: str, year: int,
                          assume_zero_exports_when_unreported: bool = False, actor_id: str | None = None):
    c = CROSSWALK[commodity]
    prod = production(s, iso3, c["fao_item"], year)
    imp = world(s, iso3, c["hs"], year, "import", "import_quantity")
    exp = world(s, iso3, c["hs"], year, "export", "export_quantity")
    exports_t = exp.value / 1000 if exp is not None and exp.value is not None else None
    assumptions = []
    if exports_t is None and assume_zero_exports_when_unreported:
        exports_t = 0.0
        assumptions.append("No export record returned by UN Comtrade; exports assumed zero (analyst assumption).")
    res = T.import_dependence(
        prod.value if prod is not None else None, imp.value / 1000 if imp is not None and imp.value is not None else None,
        exports_t, c["supply_comparable"], c["note"], prod.evidence_type if prod is not None else None)
    if res.get("outputs"):
        res["outputs"]["assumptions"] = assumptions
    params = dict(iso3=iso3, commodity=commodity, year=year,
                  assume_zero_exports_when_unreported=assume_zero_exports_when_unreported)
    inputs = [(r, o) for r, o in (("production", prod), ("imports_world", imp), ("exports_world", exp)) if o is not None]
    return persist_run(s, "import_dependence", params, res, inputs, actor_id)


def run_import_bill(s: Session, *, iso3: str, commodity: str, year: int, scenarios: list[dict],
                    fx_observation_id: str | None = None, actor_id: str | None = None):
    c = CROSSWALK[commodity]
    q = world(s, iso3, c["hs"], year, "import", "import_quantity")
    v = world(s, iso3, c["hs"], year, "import", "import_value")
    fx = s.get(Observation, fx_observation_id) if fx_observation_id else None
    if fx is not None and fx.indicator_id != "exchange_rate":
        fx = None
    res = T.import_bill_sensitivity(q.value / 1000 if q is not None and q.value else None,
                                    v.value if v is not None else None, [T.Scenario(**sc) for sc in scenarios],
                                    fx.value if fx is not None else None,
                                    f"observation {fx.id} ({fx.unit}, {fx.period_start})" if fx is not None else None)
    params = dict(iso3=iso3, commodity=commodity, year=year, scenarios=scenarios, fx_observation_id=fx_observation_id)
    inputs = [(r, o) for r, o in (("import_quantity", q), ("import_value", v), ("exchange_rate", fx)) if o is not None]
    return persist_run(s, "import_bill_sensitivity", params, res, inputs, actor_id)


def regional_supply_briefing(s: Session, *, rec: str, commodity: str, year: int, on: date | None = None,
                             assume_zero_exports_when_unreported: bool = False, actor_id: str | None = None) -> dict:
    """Assemble per-member runs and a regional view that counts each member once."""
    c = CROSSWALK[commodity]
    # ECAStats REC classification (ECA country groupings); `on` is kept for callers but no longer changes membership
    members = sorted(rec_members(rec))
    rows, run_ids = [], []
    for iso3 in members:
        dep = run_import_dependence(s, iso3=iso3, commodity=commodity, year=year, actor_id=actor_id,
                                    assume_zero_exports_when_unreported=assume_zero_exports_when_unreported)
        hhi = run_supplier_concentration(s, iso3=iso3, commodity=commodity, year=year, actor_id=actor_id)
        imp = world(s, iso3, c["hs"], year, "import", "import_quantity")
        imp_value = world(s, iso3, c["hs"], year, "import", "import_value")
        reported = imp_value is not None and imp_value.availability == "available"  # value defines reporting
        acquired = s.scalar(select(SourceRelease.id).where(
            SourceRelease.dataset_id == "comtrade-annual-bilateral", SourceRelease.scope == iso3,
            SourceRelease.status == "accepted").limit(1)) is not None
        # The Hub only knows what the API returned at retrieval: silence may be non-reporting, a release not yet
        # published, or zero trade left unreported, so it is never labelled as confirmed non-reporting.
        reporting_status = ("reported" if reported else
                            "no_record_at_retrieval" if acquired else "not_yet_acquired_by_hub")
        rows.append({"iso3": iso3, "import_reported": reported, "reporting_status": reporting_status,
                     # a reported zero stays 0.0 (a value), only an absent record is None
                     "imports_t": imp.value / 1000 if imp is not None and imp.value is not None else None,
                     "import_quantity_reported": imp is not None and imp.availability == "available",
                     "dependence_run": dep.id, "dependence_status": dep.status,
                     "import_dependence_pct": (dep.outputs or {}).get("import_dependence_pct"),
                     "concentration_run": hhi.id, "concentration_status": hhi.status,
                     "hhi": (hhi.outputs or {}).get("hhi"), "band": (hhi.outputs or {}).get("band"),
                     "top_partners": (hhi.outputs or {}).get("top_partners", [])[:3],
                     "gaps": (dep.eligibility.get("gaps") or []) + (hhi.eligibility.get("gaps") or [])})
        run_ids += [dep.id, hhi.id]
    reporting = [r for r in rows if r["import_reported"]]
    return {"rec": rec, "commodity": commodity, "hs": c["hs"], "year": year, "members": members, "membership": MEMBERSHIP,
            "assumptions": {"assume_zero_exports_when_unreported": assume_zero_exports_when_unreported},
            "rows": rows, "product_run_ids": run_ids,
            "regional": {"members_reporting_imports": len(reporting), "members_total": len(members),
                         "imports_t_reporting_members": round(sum(r["imports_t"] or 0 for r in reporting), 1),
                         "note": "Sum covers reporting members only, each counted once; it is not a regional total "
                                 "when any member is missing."},
            "reporting_gaps": [r["iso3"] for r in rows if r["reporting_status"] == "no_record_at_retrieval"],
            "not_yet_acquired": [r["iso3"] for r in rows if r["reporting_status"] == "not_yet_acquired_by_hub"]}
