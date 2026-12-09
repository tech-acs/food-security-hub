"""Pilot workflows: price/affordability (M3) and supply/import risk (M4); baskets, evidence packs, draft briefs."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db, session_scope
from app.models import AuditEvent, Basket, Brief, BriefVersion, EvidencePack, ProductRun
from app.models.common import Role
from app.registry.commodities import CROSSWALK
from app.registry.countries import ISO3, RECS
from app.security import Principal, current_principal, require_role

router = APIRouter(prefix="/api/v1", tags=["workflows"])


def _run_out(run: ProductRun) -> dict:
    return {"id": run.id, "product_id": run.product_id, "status": run.status, "params": run.params,
            "eligibility": run.eligibility, "outputs": run.outputs, "created_at": run.created_at}


def _commodity(c: str) -> str:
    if c not in CROSSWALK:
        raise HTTPException(400, f"commodity must be one of {sorted(CROSSWALK)}")
    return c


def _iso3(c: str) -> str:
    if c.upper() not in ISO3:
        raise HTTPException(400, "Not an ECA member State code")
    return c.upper()


# ------------------------------------------------------------------ M3
class PricePressureIn(BaseModel):
    iso3: str
    market_id: str
    commodity_id: str
    price_type: str = "retail"
    period: date
    min_years: int = Field(3, ge=2, le=20)
    watch_threshold_pct: float = Field(20.0, gt=0, le=500)


@router.post("/products/price_pressure/run")
def price_pressure(body: PricePressureIn, p: Principal = Depends(require_role(Role.analyst))):
    from app.services.products import run_price_pressure
    with session_scope() as s:
        return _run_out(run_price_pressure(s, actor_id=p.id, **(body.model_dump() | {"iso3": _iso3(body.iso3)})))


class BasketIn(BaseModel):
    basket_key: str = Field(pattern=r"^[a-z0-9\-_.]{3,80}$")
    name: str
    iso3: str
    kind: str = Field(pattern="^(official_meb|analyst_illustrative|programme)$")
    basis: str = Field(pattern="^(per_household_per_month|per_person_per_month|other)$")
    household_size: float | None = None
    currency: str = Field(pattern="^[A-Z]{3}$")
    items: list[dict] = Field(min_length=1, max_length=40)
    owner_institution: str
    source_reference: str | None = None
    non_food_assumption: str | None = None


@router.get("/baskets")
def list_baskets(iso3: str | None = None, db: Session = Depends(get_db)):
    q = select(Basket).where(Basket.status == "active").order_by(Basket.basket_key, Basket.version.desc())
    if iso3:
        q = q.where(Basket.iso3 == iso3.upper())
    return [{"id": b.id, "basket_key": b.basket_key, "version": b.version, "name": b.name, "iso3": b.iso3,
             "kind": b.kind, "basis": b.basis, "currency": b.currency, "items": b.items,
             "owner_institution": b.owner_institution, "source_reference": b.source_reference,
             "non_food_assumption": b.non_food_assumption, "created_at": b.created_at} for b in db.scalars(q)]


@router.post("/baskets", status_code=201)
def create_basket(body: BasketIn, p: Principal = Depends(require_role(Role.analyst))):
    for it in body.items:
        if not {"commodity_id", "quantity", "unit"} <= it.keys() or float(it["quantity"]) <= 0:
            raise HTTPException(400, "Each item needs commodity_id, positive quantity and unit")
    with session_scope() as s:
        latest = s.scalar(select(func.max(Basket.version)).where(Basket.basket_key == body.basket_key)) or 0
        b = Basket(**(body.model_dump() | {"iso3": _iso3(body.iso3)}), version=latest + 1, created_by=p.id)
        s.add(b)
        s.flush()
        s.add(AuditEvent(actor_id=p.id, actor_role=p.role.value, action="basket.version_created",
                         entity_type="basket", entity_id=b.id, detail={"key": b.basket_key, "version": b.version}))
        return {"id": b.id, "basket_key": b.basket_key, "version": b.version}


class BasketRunIn(BaseModel):
    basket_id: str
    market_id: str
    period: date


@router.post("/products/affordability/run-basket")
def affordability_basket(body: BasketRunIn, p: Principal = Depends(require_role(Role.analyst))):
    from app.services.products import run_affordability_for_basket
    with session_scope() as s:
        try:
            return run_affordability_for_basket(s, actor_id=p.id, **body.model_dump())
        except KeyError as e:
            raise HTTPException(404, str(e))


# ------------------------------------------------------------------ M4
class TradeRunIn(BaseModel):
    iso3: str
    commodity: str
    year: int = Field(ge=2000, le=2030)


class ConcentrationIn(TradeRunIn):
    basis: str = Field("value", pattern="^(value|quantity)$")
    min_coverage: float = Field(0.9, ge=0.5, le=1.0)


class DependenceIn(TradeRunIn):
    assume_zero_exports_when_unreported: bool = False


class ScenarioIn(BaseModel):
    name: str
    price_change_pct: float = Field(0, ge=-90, le=500)
    quantity_change_pct: float = Field(0, ge=-100, le=500)
    fx_change_pct: float = Field(0, ge=-90, le=500)


class ImportBillIn(TradeRunIn):
    scenarios: list[ScenarioIn] = Field(min_length=1, max_length=10)
    fx_observation_id: str | None = None


@router.post("/products/supplier_concentration/run")
def supplier_concentration(body: ConcentrationIn, p: Principal = Depends(require_role(Role.analyst))):
    from app.services.trade import run_supplier_concentration
    with session_scope() as s:
        return _run_out(run_supplier_concentration(s, actor_id=p.id, **(body.model_dump() | {
            "iso3": _iso3(body.iso3), "commodity": _commodity(body.commodity)})))


@router.post("/products/import_dependence/run")
def import_dependence(body: DependenceIn, p: Principal = Depends(require_role(Role.analyst))):
    from app.services.trade import run_import_dependence
    with session_scope() as s:
        return _run_out(run_import_dependence(s, actor_id=p.id, **(body.model_dump() | {
            "iso3": _iso3(body.iso3), "commodity": _commodity(body.commodity)})))


@router.post("/products/import_bill_sensitivity/run")
def import_bill(body: ImportBillIn, p: Principal = Depends(require_role(Role.analyst))):
    from app.services.trade import run_import_bill
    with session_scope() as s:
        data = body.model_dump() | {"iso3": _iso3(body.iso3), "commodity": _commodity(body.commodity)}
        return _run_out(run_import_bill(s, actor_id=p.id, **data))


class SupplyBriefingIn(BaseModel):
    rec: str
    commodity: str
    year: int = Field(ge=2000, le=2030)
    assume_zero_exports_when_unreported: bool = False


@router.post("/workflows/supply-import-risk")
def supply_import_risk(body: SupplyBriefingIn, p: Principal = Depends(require_role(Role.analyst))):
    """Persists per-member product runs, so it is a POST restricted to analysts."""
    rec, commodity, year = body.rec, body.commodity, body.year
    assume_zero_exports_when_unreported = body.assume_zero_exports_when_unreported
    from app.services.trade import regional_supply_briefing
    if rec.upper() not in RECS:
        raise HTTPException(404, "Unknown REC")
    with session_scope() as s:
        return regional_supply_briefing(s, rec=rec.upper(), commodity=_commodity(commodity), year=year,
                                        assume_zero_exports_when_unreported=assume_zero_exports_when_unreported,
                                        actor_id=p.id)


@router.get("/trade/coverage")
def trade_coverage(commodity: str, db: Session = Depends(get_db)):
    """Reporting matrix (country x year) for imports of a pilot commodity: reported / gap / not requested."""
    from app.models import Observation
    hs = CROSSWALK[_commodity(commodity)]["hs"]
    rows = db.execute(select(Observation.iso3, Observation.period_start, Observation.availability)
                      .where(Observation.commodity_id == f"hs:{hs}", Observation.partner_iso3 == "WLD",
                             Observation.flow == "import", Observation.indicator_id == "import_value")).all()
    return [{"iso3": i, "year": d.year, "status": "reported" if a == "available" else "gap"} for i, d, a in rows]


# ------------------------------------------------------------------ evidence packs and briefs
class PackIn(BaseModel):
    title: str
    product_run_ids: list[str] = Field(min_length=1, max_length=200)
    question_id: str | None = None


@router.post("/evidence-packs", status_code=201)
def create_pack(body: PackIn, p: Principal = Depends(require_role(Role.analyst))):
    from app.services.briefs import create_evidence_pack
    with session_scope() as s:
        try:
            pack = create_evidence_pack(s, actor_id=p.id, **body.model_dump())
        except (KeyError, ValueError) as e:
            raise HTTPException(400, str(e))
        return {"id": pack.id, "status": pack.status, "snapshot_hash": pack.snapshot_hash, "restricted": pack.restricted,
                "runs": len(pack.product_run_ids)}


@router.get("/evidence-packs/{pack_id}")
def get_pack(pack_id: str, db: Session = Depends(get_db), p: Principal = Depends(require_role(Role.analyst))):
    pack = db.get(EvidencePack, pack_id)
    if pack is None or (pack.restricted and not p.can_access_restricted):
        raise HTTPException(404, "Evidence pack not found")
    return {"id": pack.id, "title": pack.title, "status": pack.status, "frozen_at": pack.frozen_at,
            "snapshot_hash": pack.snapshot_hash, "restricted": pack.restricted, "snapshot": pack.snapshot}


class BriefIn(BaseModel):
    workflow: str = Field(pattern="^(price_affordability|supply_import_risk)$")
    pack_id: str
    title: str
    audience: str | None = None
    geography: dict = Field(default_factory=dict)
    period: dict = Field(default_factory=dict)
    question_id: str | None = None


@router.post("/briefs/draft", status_code=201)
def create_brief(body: BriefIn, p: Principal = Depends(require_role(Role.analyst))):
    from app.services.briefs import draft_brief
    with session_scope() as s:
        pack = s.get(EvidencePack, body.pack_id)
        if pack is None or (pack.restricted and not p.can_access_restricted):
            raise HTTPException(404, "Evidence pack not found")
        try:
            brief, v = draft_brief(s, actor_id=p.id, **body.model_dump())
        except ValueError as e:
            raise HTTPException(400, str(e))
        return _brief_out(brief, v, pack.snapshot_hash)


def _brief_out(b: Brief, v: BriefVersion, pack_hash: str | None = None) -> dict:
    return {"evidence_pack_snapshot_hash": pack_hash, "id": b.id, "workflow": b.workflow, "title": b.title, "audience": b.audience, "state": b.state,
            "geography": b.geography, "period": b.period, "version": v.version, "evidence_pack_id": v.evidence_pack_id,
            "sections": v.sections, "claims": v.claims, "assumptions": v.assumptions, "content_hash": v.content_hash,
            "generation": v.generation, "claim_check": v.claim_check, "published_version": b.published_version}


@router.get("/briefs")
def list_briefs(db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    q = select(Brief).order_by(Brief.created_at.desc()).limit(100)
    if not p.at_least(Role.analyst) or not p.is_authenticated:
        q = q.where(Brief.published_version.is_not(None))  # drafts are never public
    return [{"id": b.id, "title": b.title, "workflow": b.workflow, "state": b.state, "created_at": b.created_at,
             "published_version": b.published_version} for b in db.scalars(q)]


@router.get("/briefs/{brief_id}")
def get_brief(brief_id: str, db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    b = db.get(Brief, brief_id)
    internal = p.is_authenticated and p.at_least(Role.analyst)
    if b is None or (not internal and b.published_version is None):
        raise HTTPException(404, "Brief not found")
    version = b.current_version if internal else b.published_version
    v = db.scalar(select(BriefVersion).where(BriefVersion.brief_id == b.id, BriefVersion.version == version))
    pack = db.get(EvidencePack, v.evidence_pack_id)
    return _brief_out(b, v, pack.snapshot_hash if pack else None)
