"""Idempotent seeding of reference data (safe to re-run; never overwrites adapter state learned at runtime)."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Country, Dataset, Indicator, Module, Rec, RecMembership, SourceFamily
from app.registry.countries import COUNTRIES, REC_MEMBERSHIPS, REC_NOTES, RECS
from app.registry.indicators import INDICATORS
from app.registry.sources import DATASETS, load_registry, planned_family_datasets, source_families

RUNTIME_FIELDS = {"adapter_status", "last_attempt_at", "last_success_at"}


def _upsert(s: Session, model, key: dict, values: dict, preserve: set[str] = frozenset()):
    obj = s.get(model, tuple(key.values()) if len(key) > 1 else next(iter(key.values())))
    if obj is None:
        obj = model(**key, **values)
        s.add(obj)
    else:
        for k, v in values.items():
            if k not in preserve:
                setattr(obj, k, v)
    return obj


def seed_reference(s: Session) -> dict:
    reg = load_registry()
    for i, m in enumerate(reg["modules"]):
        _upsert(s, Module, {"id": m["id"]}, dict(
            name=m["name"], kind=m["kind"], question=m["question"], analysis=m["analysis"], products=m["products"],
            minimum=m["minimum"], cadence=m["cadence"], pilot=m["pilot"], sort_order=i))
    for iso3, iso2, m49, en, fr, sub, island in COUNTRIES:
        _upsert(s, Country, {"iso3": iso3}, dict(iso2=iso2, m49=m49, name_en=en, name_fr=fr, eca_subregion=sub,
                                                   is_island=island))
    for code, (en, fr) in RECS.items():
        _upsert(s, Rec, {"code": code}, dict(name_en=en, name_fr=fr, verification_note=REC_NOTES.get(code)))
    s.flush()
    existing = {(m.rec_code, m.iso3, m.valid_from) for m in s.scalars(select(RecMembership))}
    for rec, iso3, vf, vt in REC_MEMBERSHIPS:
        if (rec, iso3, vf) not in existing:
            s.add(RecMembership(rec_code=rec, iso3=iso3, valid_from=vf, valid_to=vt))
    for ind in INDICATORS:
        _upsert(s, Indicator, {"id": ind["id"]}, {k: v for k, v in ind.items() if k != "id"})
    fams = source_families()
    for f in fams:
        _upsert(s, SourceFamily, {"id": f["id"]}, {k: v for k, v in f.items() if k != "id"})
    s.flush()
    for d in DATASETS + planned_family_datasets(fams):
        existing_ds = s.get(Dataset, d["id"])
        # A dataset promoted to operational by a successful run keeps that state on re-seed.
        preserve = RUNTIME_FIELDS if existing_ds is not None and existing_ds.adapter_status == "operational" else set()
        _upsert(s, Dataset, {"id": d["id"]}, {k: v for k, v in d.items() if k != "id"}, preserve)
    s.flush()
    # A '<family>-planned' placeholder becomes obsolete once its family has a concrete dataset; drop it if unused.
    wanted = {d["id"] for d in DATASETS + planned_family_datasets(fams)}
    from app.models import IngestionRun, Observation
    for ds in s.scalars(select(Dataset).where(Dataset.id.like("%-planned"))).all():
        if ds.id not in wanted and ds.adapter_status == "planned" \
                and s.scalar(select(Observation.id).where(Observation.dataset_id == ds.id).limit(1)) is None \
                and s.scalar(select(IngestionRun.id).where(IngestionRun.dataset_id == ds.id).limit(1)) is None:
            s.delete(ds)
    s.flush()
    return dict(modules=len(reg["modules"]), countries=len(COUNTRIES), recs=len(RECS),
                memberships=len(REC_MEMBERSHIPS), families=len(fams))
