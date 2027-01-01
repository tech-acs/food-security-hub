"""M1 food security and nutrition: country summary and all-country overview (public), and persisted product runs
(analysts)."""
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_db, session_scope
from app.models.common import Role
from app.registry import country_groups
from app.registry.countries import ISO3
from app.registry.source_notices import NOTICES
from app.security import Principal, current_principal, require_role
from app.services import food_security as fs
from app.services import notices, public_cache
from app.services import subnational as sn

router = APIRouter(prefix="/api/v1", tags=["food-security"])


def _iso3(c: str) -> str:
    c = c.upper()
    if c not in ISO3:
        raise HTTPException(404, f"{c} is not an ECA member State")
    return c


@router.get("/food-security/overview")
def overview(request: Request, db: Session = Depends(get_db)):
    """Every member State's M1 series (compact points) and CH/IPC analyses, for the map and the cross-country
    comparison. Measures carry their map classes and the basis of those classes."""
    return public_cache.answer(request, db, lambda: fs.overview_public(db))


@router.get("/food-security/{iso3}/summary")
def summary(request: Request, iso3: str, group: str | None = Query(None, description="country group id to benchmark against "
                                                                    "(default: all 54 member States)"),
            db: Session = Depends(get_db)):
    """Acute situation, assessment timeline, nutrition and diet profile, and source comparison for one country,
    with its series per measure and key findings against a comparison group. Computed on request from accepted
    observations; persist a run to cite it."""
    iso3 = _iso3(iso3)
    if group is not None:
        try:
            country_groups.group(group)
        except country_groups.GroupingError:
            raise HTTPException(404, f"no country group {group!r}")
    return public_cache.answer(request, db, lambda: fs.country_summary(db, iso3, group=group))


@router.get("/food-security/{iso3}/nutrition-groups")
def nutrition_groups(iso3: str, db: Session = Depends(get_db)):
    """Child nutrition by population group: the latest survey with breakdowns per measure (sex, residence, wealth
    quintile, mother's education) against that survey's national total, and the JME modelled series by sex."""
    return fs.nutrition_groups(db, _iso3(iso3))


@router.get("/food-security/{iso3}/household-surveys")
def household_surveys(iso3: str, db: Session = Depends(get_db)):
    """Food consumption and reduced coping per surveyed unit, latest FAO DIEM round. Never a national figure."""
    return fs.household_surveys(db, _iso3(iso3))


@router.get("/food-security/{iso3}/fews-net")
def fews_net(iso3: str, scenario: Literal["shown", "current", "near_term", "medium_term"] | None = None,
             db: Session = Depends(get_db)):
    """FEWS NET's own phase maps (current, near term, medium term) and monthly population ranges. An analyst's
    assessment, IPC-compatible: never a Cadre Harmonisé or IPC result. With `scenario`, only that map's outlines are
    given and the others' are null ("shown": the map whose period is running, else the last); without it, all of them."""
    return fs.fews_net(db, _iso3(iso3), scenario=scenario)


@router.get("/food-security/{iso3}/subnational")
def subnational(request: Request, iso3: str, db: Session = Depends(get_db)):
    """Every CH / IPC analysis of the country summed by COD-AB admin-1 unit (computed by the Hub from the areas'
    figures, not an official admin-1 classification), with the admin-1 boundaries (clipped to the UN country
    polygon, same projection as the country map), the crosswalk from CH admin 1 and the special population groups
    kept apart. A country without areas or boundaries gets empty lists and a reason."""
    iso3 = _iso3(iso3)
    return public_cache.answer(request, db, lambda: sn.subnational(db, iso3))


@router.get("/food-security/{iso3}/areas")
def areas(iso3: str, situation: str = Query(..., pattern="^(current|projected)$"),
          period_start: date = Query(...), period_end: date = Query(...), db: Session = Depends(get_db)):
    """The analysed areas of one CH/IPC analysis (official area phase and people by phase), for an area table."""
    out = fs.analysis_areas(db, _iso3(iso3), situation, period_start, period_end)
    if out is None:
        raise HTTPException(404, "no analysis for this country, situation and reference period")
    return out


class M1BriefIn(BaseModel):
    title: str | None = Field(None, max_length=300)
    audience: str | None = Field(None, max_length=200)


@router.post("/food-security/{iso3}/brief", status_code=201)
def prepare_brief(iso3: str, body: M1BriefIn | None = None, p: Principal = Depends(require_role(Role.analyst))):
    """Persist the four M1 products for the country, freeze them into an evidence pack and draft a country brief
    (deterministic template, every figure cited to the pack). The draft then follows the ordinary review and
    publication rules; nothing is reviewed or published here."""
    from app.api.publishing import brief_out
    body = body or M1BriefIn()
    with session_scope() as s:
        try:
            b, v = fs.prepare_brief(s, _iso3(iso3), actor_id=p.id, title=body.title, audience=body.audience)
        except ValueError as e:
            raise HTTPException(422, str(e))
        return brief_out(s, b, v, p)


@router.get("/food-security/{iso3}/briefs")
def country_briefs(iso3: str, db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    """The country's M1 briefs, newest first, with their current publication: every state for analysts and
    above, published briefs only for everyone else."""
    internal = p.is_authenticated and p.at_least(Role.analyst)
    return fs.country_briefs(db, _iso3(iso3), internal=internal)


@router.get("/food-security/{iso3}/notices")
def source_notices(iso3: str, db: Session = Depends(get_db), p: Principal = Depends(current_principal)):
    """Published releases the Hub does not hold as data. Public: approved entries still needed. Analysts and above:
    every entry with its review state, and any assessment period held from more than one distributor."""
    iso3 = _iso3(iso3)
    internal = p.is_authenticated and p.at_least(Role.analyst)
    out = {"iso3": iso3, "notices": notices.for_country(db, iso3, internal=internal)}
    if internal:
        out["duplicate_assessments"] = notices.duplicate_assessments(db, iso3)
    return out


class NoticeReviewIn(BaseModel):
    decision: str = Field(pattern="^(approved|withdrawn)$")
    fingerprint: str = Field(max_length=64)
    note: str | None = Field(None, max_length=1000)


@router.post("/source-notices/{notice_id}/review")
def review_notice(notice_id: str, body: NoticeReviewIn, p: Principal = Depends(require_role(Role.reviewer))):
    """Approve a source notice after comparing it with its document, or withdraw it. The decision applies to the
    entry exactly as read (its fingerprint) and is recorded in the audit log."""
    n = next((x for x in NOTICES if x["id"] == notice_id), None)
    if n is not None and not p.can_see_country(n["iso3"]):
        raise HTTPException(403, "This source notice is for a country outside your scope")
    with session_scope() as s:
        try:
            return notices.review(s, notice_id, decision=body.decision, seen_fingerprint=body.fingerprint,
                                  note=body.note, actor_id=p.id, actor_role=str(p.role))
        except KeyError:
            raise HTTPException(404, "Unknown source notice")
        except ValueError as e:
            raise HTTPException(409, str(e))


class M1RunIn(BaseModel):
    iso3: str


def _runner(product_id: str):
    def run(body: M1RunIn, p: Principal = Depends(require_role(Role.analyst))):
        with session_scope() as s:
            r = fs.run_product(s, product_id, _iso3(body.iso3), actor_id=p.id)
            return {"id": r.id, "product_id": r.product_id, "status": r.status, "params": r.params,
                    "eligibility": r.eligibility, "outputs": r.outputs}
    run.__name__ = f"run_{product_id}"
    return run


for _pid in fs.M1_PRODUCTS:  # persisted with input lineage, so attributed to a signed-in analyst
    router.post(f"/products/{_pid}/run", summary=f"Run and persist {_pid}")(_runner(_pid))
