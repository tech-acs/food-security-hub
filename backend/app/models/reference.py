"""Reference entities: geography, RECs, modules, commodities, markets and indicators."""
from datetime import date

from sqlalchemy import Boolean, Date, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.common import JSONType, pk


class Country(Base):
    __tablename__ = "countries"
    iso3: Mapped[str] = mapped_column(String(3), primary_key=True)
    iso2: Mapped[str] = mapped_column(String(2), unique=True)
    m49: Mapped[int] = mapped_column(Integer, unique=True)
    name_en: Mapped[str] = mapped_column(String(120))
    name_fr: Mapped[str] = mapped_column(String(120))
    eca_subregion: Mapped[str] = mapped_column(String(40))
    is_island: Mapped[bool] = mapped_column(Boolean, default=False)
    boundary_version: Mapped[str | None] = mapped_column(String(80))


class Rec(Base):
    __tablename__ = "recs"
    code: Mapped[str] = mapped_column(String(20), primary_key=True)
    name_en: Mapped[str] = mapped_column(String(160))
    name_fr: Mapped[str] = mapped_column(String(160))
    verification_note: Mapped[str | None] = mapped_column(Text)


class RecMembership(Base):
    __tablename__ = "rec_memberships"
    __table_args__ = (UniqueConstraint("rec_code", "iso3", "valid_from"),)
    id: Mapped[str] = pk()
    rec_code: Mapped[str] = mapped_column(ForeignKey("recs.code"))
    iso3: Mapped[str] = mapped_column(ForeignKey("countries.iso3"))
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(Text)


class Module(Base):
    __tablename__ = "modules"
    id: Mapped[str] = mapped_column(String(4), primary_key=True)  # M1..M9 (stable)
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(60))
    question: Mapped[str] = mapped_column(Text)
    analysis: Mapped[str] = mapped_column(Text)
    products: Mapped[str] = mapped_column(Text)
    minimum: Mapped[str] = mapped_column(Text)
    cadence: Mapped[str] = mapped_column(Text)
    pilot: Mapped[str] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class Indicator(Base):
    __tablename__ = "indicators"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    module_id: Mapped[str] = mapped_column(ForeignKey("modules.id"))
    definition: Mapped[str] = mapped_column(Text)
    standard_unit: Mapped[str | None] = mapped_column(String(40))
    evidence_type: Mapped[str] = mapped_column(String(40))
    expected_cadence_days: Mapped[int | None] = mapped_column(Integer)
    stale_after_days: Mapped[int | None] = mapped_column(Integer)
    expire_after_days: Mapped[int | None] = mapped_column(Integer)


class Commodity(Base):
    __tablename__ = "commodities"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)  # e.g. wfp:67
    name: Mapped[str] = mapped_column(String(160))
    category: Mapped[str | None] = mapped_column(String(120))
    hs_codes: Mapped[list | None] = mapped_column(JSONType)
    source_system: Mapped[str] = mapped_column(String(40))
    source_code: Mapped[str] = mapped_column(String(40))


class Market(Base):
    __tablename__ = "markets"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)  # e.g. wfp:ETH:480
    iso3: Mapped[str] = mapped_column(ForeignKey("countries.iso3"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    admin1: Mapped[str | None] = mapped_column(String(160))
    admin2: Mapped[str | None] = mapped_column(String(160))
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    source_system: Mapped[str] = mapped_column(String(40))
    source_code: Mapped[str] = mapped_column(String(40))
