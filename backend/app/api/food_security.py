"""M1 food security and nutrition: country summary and all-country overview (public), and persisted product runs
(analysts)."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import get_db, session_scope
from app.models.common import Role
from app.registry import country_groups
from app.registry.countries import ISO3
from app.security import Principal, require_role
from app.services import food_security as fs
from app.services import subnational as sn

router = APIRouter(prefix="/api/v1", tags=["food-security"])


def _iso3(c: str) -> str:
    c = c.upper()
    if c not in ISO3:
        raise HTTPException(404, f"{c} is not an ECA member State")
    return c


@router.get("/food-security/overview")
def overview(db: Session = Depends(get_db)):
    """Every member State's M1 series (compact points) and CH/IPC analyses, for the map and the cross-country
    comparison. Measures carry their map classes and the basis of those classes."""
    return fs.overview_public(db)


@router.get("/food-security/{iso3}/summary")
def summary(iso3: str, group: str | None = Query(None, description="country group id to benchmark against "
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
    return fs.country_summary(db, iso3, group=group)


@router.get("/food-security/{iso3}/subnational")
def subnational(iso3: str, db: Session = Depends(get_db)):
    """Every CH / IPC analysis of the country summed by COD-AB admin-1 unit (computed by the Hub from the areas'
    figures, not an official admin-1 classification), with the admin-1 boundaries (clipped to the UN country
    polygon, same projection as the country map), the crosswalk from CH admin 1 and the special population groups
    kept apart. A country without areas or boundaries gets empty lists and a reason."""
    return sn.subnational(db, _iso3(iso3))


@router.get("/food-security/{iso3}/areas")
def areas(iso3: str, situation: str = Query(..., pattern="^(current|projected)$"),
          period_start: date = Query(...), period_end: date = Query(...), db: Session = Depends(get_db)):
    """The analysed areas of one CH/IPC analysis (official area phase and people by phase), for an area table."""
    out = fs.analysis_areas(db, _iso3(iso3), situation, period_start, period_end)
    if out is None:
        raise HTTPException(404, "no analysis for this country, situation and reference period")
    return out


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
