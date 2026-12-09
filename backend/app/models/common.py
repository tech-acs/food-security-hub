"""Shared column helpers and controlled vocabularies (kept stable across API, UI and docs)."""
import uuid
from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import JSON, DateTime, String
from sqlalchemy.orm import mapped_column


def new_id() -> str:
    return uuid.uuid4().hex


def utcnow() -> datetime:
    return datetime.now(UTC)


def pk():
    return mapped_column(String(64), primary_key=True, default=new_id)


def created_at():
    return mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


JSONType = JSON


class EvidenceType(StrEnum):
    observation = "observation"
    official_statistic = "official_statistic"
    survey_estimate = "survey_estimate"
    analytical_assessment = "analytical_assessment"
    consensus_classification = "consensus_classification"
    reanalysis = "reanalysis"
    modelled_estimate = "modelled_estimate"
    forecast = "forecast"
    projection = "projection"
    scenario = "scenario"


class Availability(StrEnum):
    available = "available"
    missing = "missing"
    restricted = "restricted"
    not_applicable = "not_applicable"


class Freshness(StrEnum):
    current = "current"
    stale = "stale"
    expired = "expired"
    unknown = "unknown"


class Validation(StrEnum):
    reviewed = "reviewed"
    provisional = "provisional"
    not_assessed = "not_assessed"


class AdapterStatus(StrEnum):
    planned = "planned"
    sample_verified = "sample-verified"
    operational = "operational"
    blocked = "blocked"


class AccessMode(StrEnum):
    api = "automated_api"
    bulk = "bulk_download"
    manual_snapshot = "approved_manual_snapshot"
    none = "not_yet_determined"


class Role(StrEnum):
    viewer = "viewer"
    analyst = "analyst"
    reviewer = "reviewer"
    publisher = "publisher"
    admin = "admin"


ROLE_RANK = {Role.viewer: 0, Role.analyst: 1, Role.reviewer: 2, Role.publisher: 3, Role.admin: 4}
