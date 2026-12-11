"""Evidence records. Every observation resolves to provider, platform, dataset, release and method."""
from datetime import date, datetime

from sqlalchemy import Date, DateTime, Float, ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.common import JSONType, created_at, pk


class Observation(Base):
    __tablename__ = "observations"
    __table_args__ = (
        UniqueConstraint("dataset_id", "record_key", name="uq_observation_natural_key"),
        Index("ix_obs_series", "indicator_id", "iso3", "commodity_id", "market_id", "period_start"),
        # newest-first listing in the evidence explorer without sorting the whole table
        Index("ix_obs_period_start_id", text("period_start DESC"), "id"),
        # the same listing filtered by one dataset, indicator or country (migration 0014): without these the
        # planner walks the newest-first index past millions of newer rows from other sources
        Index("ix_obs_dataset_period", "dataset_id", text("period_start DESC"), "id"),
        Index("ix_obs_indicator_period", "indicator_id", text("period_start DESC"), "id"),
        Index("ix_obs_iso3_period", "iso3", text("period_start DESC"), "id"),
    )
    id: Mapped[str] = pk()
    # provenance
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id"), index=True)
    release_id: Mapped[str] = mapped_column(ForeignKey("source_releases.id"), index=True)
    first_release_id: Mapped[str] = mapped_column(ForeignKey("source_releases.id"))
    ingestion_run_id: Mapped[str] = mapped_column(ForeignKey("ingestion_runs.id"))
    record_key: Mapped[str] = mapped_column(String(64))  # deterministic natural key hash
    source_record_id: Mapped[str | None] = mapped_column(String(200))
    original_provider: Mapped[str | None] = mapped_column(Text)
    upstream_key: Mapped[str | None] = mapped_column(String(200), index=True)  # shared-upstream lineage key
    # meaning
    indicator_id: Mapped[str] = mapped_column(ForeignKey("indicators.id"), index=True)
    evidence_type: Mapped[str] = mapped_column(String(40))
    # geography
    iso3: Mapped[str] = mapped_column(ForeignKey("countries.iso3"), index=True)
    geography_level: Mapped[str] = mapped_column(String(20), default="market")  # country|admin1|admin2|market|raster
    geography_label: Mapped[str | None] = mapped_column(Text)
    boundary_version: Mapped[str | None] = mapped_column(String(80))
    market_id: Mapped[str | None] = mapped_column(ForeignKey("markets.id"))
    represented_population: Mapped[float | None] = mapped_column(Float)
    denominator: Mapped[dict | None] = mapped_column(JSONType)
    # trade descriptors (bilateral flows)
    flow: Mapped[str | None] = mapped_column(String(10))  # import | export
    partner_iso3: Mapped[str | None] = mapped_column(String(8), index=True)  # 'WLD' = world total
    partner_m49: Mapped[int | None] = mapped_column()
    # commodity / price descriptors
    commodity_id: Mapped[str | None] = mapped_column(ForeignKey("commodities.id"))
    grade: Mapped[str | None] = mapped_column(String(120))
    price_type: Mapped[str | None] = mapped_column(String(40))  # retail|wholesale|farmgate|producer
    currency: Mapped[str | None] = mapped_column(String(3))
    # values
    original_value: Mapped[float | None] = mapped_column(Float)
    original_unit: Mapped[str | None] = mapped_column(String(60))
    value: Mapped[float | None] = mapped_column(Float)  # standardized; null => see missing_reason
    unit: Mapped[str | None] = mapped_column(String(60))
    transformation: Mapped[str | None] = mapped_column(Text)
    # time
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    publication_date: Mapped[date | None] = mapped_column(Date)
    forecast: Mapped[dict | None] = mapped_column(JSONType)  # centre/system/init/lead/validity/calibration
    # status dimensions (independent)
    availability: Mapped[str] = mapped_column(String(20), default="available")
    missing_reason: Mapped[str | None] = mapped_column(Text)
    suppression_reason: Mapped[str | None] = mapped_column(Text)
    validation_status: Mapped[str] = mapped_column(String(20), default="not_assessed")
    quality_flags: Mapped[list] = mapped_column(JSONType, default=list)
    uncertainty: Mapped[dict | None] = mapped_column(JSONType)
    method_version: Mapped[str] = mapped_column(String(40))
    attrs: Mapped[dict] = mapped_column(JSONType, default=dict)
    restricted: Mapped[bool] = mapped_column(default=False)
    is_demo: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ObservationRevision(Base):
    """Provider-side revision of a previously ingested record. Old values are preserved."""

    __tablename__ = "observation_revisions"
    id: Mapped[str] = pk()
    observation_id: Mapped[str] = mapped_column(ForeignKey("observations.id"), index=True)
    previous_release_id: Mapped[str] = mapped_column(ForeignKey("source_releases.id"))
    new_release_id: Mapped[str] = mapped_column(ForeignKey("source_releases.id"))
    previous: Mapped[dict] = mapped_column(JSONType)
    current: Mapped[dict] = mapped_column(JSONType)
    detected_at: Mapped[datetime] = created_at()
