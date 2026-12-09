"""Shared response shaping, including the concise evidence panel every metric exposes."""
from app.models import Dataset, Indicator, Observation, SourceRelease
from app.services.status import freshness


def evidence_panel(o: Observation, ind: Indicator, ds: Dataset, rel: SourceRelease) -> dict:
    meta = rel.provider_metadata or {}
    return {
        "observation_id": o.id,
        "indicator": {"id": ind.id, "name": ind.name, "definition": ind.definition},
        "value": o.value, "unit": o.unit, "original_value": o.original_value, "original_unit": o.original_unit,
        "transformation": o.transformation,
        "period": {"start": o.period_start.isoformat(), "end": o.period_end.isoformat(),
                   "publication_date": o.publication_date.isoformat() if o.publication_date else None},
        "geography": {"iso3": o.iso3, "level": o.geography_level, "label": o.geography_label,
                      "market_id": o.market_id, "boundary_version": o.boundary_version},
        "commodity_id": o.commodity_id, "price_type": o.price_type, "currency": o.currency, "grade": o.grade,
        "status": {"evidence_type": o.evidence_type, "availability": o.availability,
                   "freshness": freshness(o.period_end, ind.stale_after_days, ind.expire_after_days),
                   "validation": o.validation_status, "missing_reason": o.missing_reason,
                   "suppression_reason": o.suppression_reason},
        "quality_flags": o.quality_flags or [], "uncertainty": o.uncertainty,
        "source": {"dataset_id": ds.id, "dataset_name": ds.name, "family_id": ds.family_id,
                   "original_provider": o.original_provider or ds.original_provider,
                   "distributing_platform": ds.distributing_platform, "source_record_id": o.source_record_id,
                   "source_url": rel.source_url, "dataset_page": meta.get("dataset_page"),
                   "release_id": rel.id, "release_label": rel.release_label,
                   "retrieved_at": rel.retrieved_at.isoformat(), "checksum_sha256": rel.checksum_sha256,
                   "license": rel.license or ds.license, "redistribution": ds.redistribution},
        "method_version": o.method_version, "upstream_key": o.upstream_key,
        "is_demo": o.is_demo,
    }
