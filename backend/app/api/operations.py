"""Source catalogue, ingestion jobs, quarantine queue, product runs and authentication."""
import math
import subprocess
import sys
from datetime import UTC, date, datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.adapters.base import implemented_adapters, uses_africa_scope
from app.analytics.registry import PRODUCTS
from app.config import get_settings
from app.db import get_db, session_scope
from app.models import (
    AuditEvent, Dataset, IngestionRun, ProductRun, ProductRunInput, QuarantineItem, SourceFamily,
    SourceRelease, User,
)
from app.models.common import Role
from app.registry.countries import ISO3
from app.registry.indicators import INDICATOR_SOURCES
from app.services import login_limits, public_cache
from app.services.readiness import family_connection
from app.security import Principal, current_principal, issue_token, require_role, verify_dummy, verify_password

router = APIRouter(prefix="/api/v1", tags=["operations"])


# ---------------------------------------------------------------- auth
class LoginIn(BaseModel):
    email: str
    password: str


@router.post("/auth/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    ip = request.client.host if request.client else None
    wait = login_limits.blocked_for(db, email, ip)
    if wait:
        raise HTTPException(429, f"Too many failed sign-in attempts. Try again in {math.ceil(wait / 60)} minute(s).",
                            headers={"Retry-After": str(wait)})
    u = db.scalar(select(User).where(User.email == email))
    if u is None:
        verify_dummy(body.password)  # same time as a wrong password, so unknown addresses cannot be told apart
    if u is None or not verify_password(body.password, u.password_hash):
        login_limits.record(db, email, ip, succeeded=False)
        db.add(AuditEvent(actor_id=None, actor_role=None, action="auth.login_failed", entity_type="user",
                          entity_id=u.id if u else None, detail={"ip": ip}))
        db.commit()
        raise HTTPException(401, "Invalid credentials")
    # Only the right password reaches these answers, so they reveal nothing to someone guessing.
    if u.status == "pending":
        db.commit()
        raise HTTPException(403, "Confirm your email address first (see the link we sent)." if not u.email_verified_at
                            else "Your account is awaiting administrator approval.")
    if u.status != "active":
        db.commit()
        raise HTTPException(403, "This account is disabled. Contact an administrator.")
    login_limits.record(db, email, ip, succeeded=True)
    u.last_login_at = datetime.now(UTC)
    db.add(AuditEvent(actor_id=u.id, actor_role=u.role, action="auth.login", entity_type="user", entity_id=u.id))
    db.commit()
    return {"token": issue_token(u), "user": {"id": u.id, "name": u.name, "email": u.email, "role": u.role,
                                              "must_change_password": u.must_change_password}}


@router.get("/auth/me")
def me(p: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    u = db.get(User, p.id) if p.id else None
    return {"id": p.id, "name": p.name, "email": p.email, "role": p.role.value, "authenticated": p.is_authenticated,
            "country_scope": p.country_scope, "can_access_restricted": p.can_access_restricted,
            "must_change_password": bool(u and u.must_change_password)}


# ---------------------------------------------------------------- sources
@router.get("/sources")
def sources(request: Request, db: Session = Depends(get_db)):
    """Families, their datasets, and each family's connection summary derived from named components.

    `observations` counts accepted records with an available value (the evidence explorer's
    `availability=available` view); `records` also counts placeholders for values the source did not return.
    Both come from the precomputed coverage view, so this endpoint never scans the observations table.
    """
    return public_cache.answer(request, db, lambda: _sources(db))


def _sources(db: Session) -> list[dict]:
    fams = db.scalars(select(SourceFamily).order_by(SourceFamily.id)).all()
    ds = db.scalars(select(Dataset)).all()
    counts = {r[0]: r[1:] for r in db.execute(text("""
        SELECT dataset_id, sum(n_available), sum(n_records),
               count(DISTINCT iso3) FILTER (WHERE n_available > 0), min(first_period), max(last_period)
        FROM observation_coverage GROUP BY dataset_id"""))}
    last_runs = {r.dataset_id: r for r in db.scalars(
        select(IngestionRun).distinct(IngestionRun.dataset_id)
        .order_by(IngestionRun.dataset_id, IngestionRun.started_at.desc()))}
    impl = set(implemented_adapters())
    out = []
    for f in fams:
        items = []
        for d in ds:
            if d.family_id != f.id:
                continue
            n_avail, n_rec, n_iso, first, last = counts.get(d.id, (0, 0, 0, None, None))
            run = last_runs.get(d.id)
            items.append({
                "id": d.id, "name": d.name, "description": d.description, "adapter_status": d.adapter_status,
                "adapter_implemented": d.id in impl, "access_mode": d.access_mode, "auth_required": d.auth_required,
                "auth_note": d.auth_note, "license": d.license, "redistribution": d.redistribution,
                "restricted": d.restricted, "modules": d.modules,
                "original_provider": d.original_provider, "distributing_platform": d.distributing_platform,
                "docs_url": d.docs_url, "cadence": d.cadence, "blocked_reason": d.blocked_reason,
                "next_step": d.next_step, "last_attempt_at": d.last_attempt_at, "last_success_at": d.last_success_at,
                "observations": int(n_avail or 0), "records": int(n_rec or 0), "countries_with_data": int(n_iso or 0),
                "first_period": first, "last_period": last,
                "indicators": sorted(i for i, srcs in INDICATOR_SOURCES.items() if d.id in srcs),
                "verification_evidence": d.verification_evidence,
                "last_run": ({"id": run.id, "status": run.status, "scope": run.scope, "started_at": run.started_at,
                              "finished_at": run.finished_at} if run else None),
            })
        out.append({"id": f.id, "name": f.name, "group": f.group, "entry_url": f.entry_url, "modules": f.modules,
                    "role": f.role, "priority": f.priority, "datasets": items,
                    "connection": family_connection(f.id, f.name, items)})
    return out


@router.get("/sources/datasets/{dataset_id}/releases")
def releases(dataset_id: str, db: Session = Depends(get_db)):
    return [{"id": r.id, "scope": r.scope, "label": r.release_label, "status": r.status,
             "retrieved_at": r.retrieved_at, "provider_modified_at": r.provider_modified_at,
             "checksum_sha256": r.checksum_sha256, "byte_size": r.byte_size, "row_count": r.row_count,
             "license": r.license, "source_url": r.source_url}
            for r in db.scalars(select(SourceRelease).where(SourceRelease.dataset_id == dataset_id)
                                .order_by(SourceRelease.retrieved_at.desc()))]


# ---------------------------------------------------------------- jobs
@router.get("/ingestion/runs")
def ingestion_runs(dataset_id: str | None = None, limit: int = Query(50, le=200), db: Session = Depends(get_db),
                   _: Principal = Depends(require_role(Role.analyst))):
    q = select(IngestionRun).order_by(IngestionRun.started_at.desc()).limit(limit)
    if dataset_id:
        q = q.where(IngestionRun.dataset_id == dataset_id)
    return [{"id": r.id, "dataset_id": r.dataset_id, "scope": r.scope, "trigger": r.trigger, "status": r.status,
             "started_at": r.started_at, "finished_at": r.finished_at, "release_id": r.release_id,
             "stats": {k: v for k, v in (r.stats or {}).items() if k != "trace"}, "error": r.error,
             "next_step": r.next_step} for r in db.scalars(q)]


class IngestIn(BaseModel):
    dataset_id: str
    countries: list[str] = Field(min_length=1, max_length=10)


def _run_bg(dataset_id: str, countries: list[str], actor: str):
    """Each scope runs in its own process, one after the other, as scheduled jobs do. A large file parsed inside
    the API process held it long enough to fail health checks and could exhaust its memory; a child process can
    neither stall the API nor take it down."""
    cfg = get_settings()
    for c in countries:
        started = datetime.now(UTC)
        try:
            p = subprocess.run([sys.executable, "-m", "app.cli", "ingest", dataset_id, "--country", c,
                                "--trigger", "api", "--actor", actor], capture_output=True, text=True,
                               timeout=cfg.job_timeout_minutes * 60)
            code, tail = p.returncode, (p.stderr or "")[-600:].strip()
        except subprocess.TimeoutExpired:
            code, tail = -1, f"timed out after {cfg.job_timeout_minutes} minutes"
        # A child that died (out of memory, killed, crashed) leaves its run 'running': record what happened.
        with session_scope() as s:
            for r in s.scalars(select(IngestionRun).where(
                    IngestionRun.dataset_id == dataset_id, IngestionRun.scope == c,
                    IngestionRun.status == "running", IngestionRun.started_at >= started)):
                r.status, r.finished_at = "failed", datetime.now(UTC)
                r.error = f"Ingestion process exited with code {code} before recording a result. {tail}"[:2000]
                r.next_step = ("Check the instance's memory and logs, then re-run; accepted data was not modified "
                               "(the harmonize stage is a single transaction).")


@router.post("/ingestion/run", status_code=202)
def start_ingestion(body: IngestIn, bg: BackgroundTasks, p: Principal = Depends(require_role(Role.admin))):
    if body.dataset_id not in implemented_adapters():
        raise HTTPException(400, f"No adapter implemented for {body.dataset_id}")
    # Sources published as one file for every member State take the single scope AFRICA
    allowed = {"AFRICA"} if uses_africa_scope(body.dataset_id) else ISO3
    bad = [c for c in body.countries if c.upper() not in allowed]
    if bad:
        raise HTTPException(400, f"Not ECA member State codes: {bad}")
    bg.add_task(_run_bg, body.dataset_id, [c.upper() for c in body.countries], p.id)
    return {"accepted": True, "dataset_id": body.dataset_id, "countries": body.countries}


@router.get("/quarantine")
def quarantine(status: str = "open", rule: str | None = None, limit: int = Query(100, le=500),
               db: Session = Depends(get_db), _: Principal = Depends(require_role(Role.analyst))):
    q = select(QuarantineItem).where(QuarantineItem.status == status)
    if rule:
        q = q.where(QuarantineItem.rule == rule)
    summary = db.execute(select(QuarantineItem.rule, QuarantineItem.severity, func.count())
                         .where(QuarantineItem.status == status)
                         .group_by(QuarantineItem.rule, QuarantineItem.severity)).all()
    return {"summary": [{"rule": r, "severity": s, "count": n} for r, s, n in summary],
            "items": [{"id": i.id, "dataset_id": i.dataset_id, "run_id": i.run_id, "severity": i.severity,
                       "rule": i.rule, "message": i.message, "row_ref": i.row_ref, "created_at": i.created_at}
                      for i in db.scalars(q.order_by(QuarantineItem.created_at.desc()).limit(limit))]}


# ---------------------------------------------------------------- products
@router.get("/products")
def product_definitions():
    return [{"id": k, **v} for k, v in PRODUCTS.items()]


class PriceChangeIn(BaseModel):
    iso3: str
    market_id: str
    commodity_id: str
    price_type: str = "retail"
    current_period: date
    reference_period: date
    reference_market_id: str | None = None
    reference_commodity_id: str | None = None
    reference_price_type: str | None = None


@router.post("/products/price_change/run")
def run_price_change(body: PriceChangeIn, p: Principal = Depends(require_role(Role.analyst))):
    """Deterministic and persisted with input lineage, so it is attributed to a signed-in analyst."""
    from app.services.products import run_price_change as svc
    with session_scope() as s:
        run = svc(s, actor_id=p.id, **body.model_dump())
        return _run_out(s, run)


class BasketLine(BaseModel):
    commodity_id: str
    quantity: float = Field(gt=0)
    unit: str


class AffordabilityIn(BaseModel):
    iso3: str
    market_id: str
    period: date
    basket_name: str = Field(description="Name of the basket definition; label analyst baskets as such")
    basket: list[BasketLine] = Field(min_length=1, max_length=40)
    basket_basis: str = "per_household_per_month"
    currency: str
    price_type: str = "retail"
    non_food_assumption: str | None = None


@router.post("/products/affordability/run")
def run_affordability(body: AffordabilityIn, p: Principal = Depends(require_role(Role.analyst))):
    from app.services.products import run_affordability as svc
    with session_scope() as s:
        data = body.model_dump()
        data["basket"] = [b for b in data["basket"]]
        return svc(s, actor_id=p.id, **data)


@router.get("/products/runs/{run_id}")
def get_run(run_id: str, db: Session = Depends(get_db)):
    run = db.get(ProductRun, run_id)
    if run is None:
        raise HTTPException(404, "Run not found")
    return _run_out(db, run)


@router.get("/products/runs")
def list_runs(product_id: str | None = None, status: str | None = None, limit: int = Query(50, le=200),
              db: Session = Depends(get_db)):
    q = select(ProductRun).order_by(ProductRun.created_at.desc()).limit(limit)
    if product_id:
        q = q.where(ProductRun.product_id == product_id)
    if status:
        q = q.where(ProductRun.status == status)
    return [_run_out(db, r, with_inputs=False) for r in db.scalars(q)]


def _run_out(s: Session, run: ProductRun, with_inputs: bool = True) -> dict:
    out = {"id": run.id, "product_id": run.product_id, "product_version": run.product_version,
           "module_id": run.module_id, "status": run.status, "params": run.params, "eligibility": run.eligibility,
           "outputs": run.outputs, "stale_reason": run.stale_reason, "created_at": run.created_at,
           "inputs_hash": run.inputs_hash, "method": PRODUCTS[run.product_id]["method"]}
    if with_inputs:
        out["inputs"] = [{"observation_id": i.observation_id, "role": i.role, "value_used": i.value_used,
                          "release_id": i.release_id}
                         for i in s.scalars(select(ProductRunInput).where(ProductRunInput.run_id == run.id))]
    return out
