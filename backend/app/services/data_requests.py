"""Public data requests: vocabularies, the fulfilment plan, and the "Collect" step that writes the files.

Fulfilment is two steps on purpose: Collect (write the files, show them to an administrator) then Send (email
them). Collect writes one CSV per indicator into its own run folder, `fulfilment/{REF}/{run_key}/`, and records the
run in `fulfil_runs` (outside process memory): a run that fails, or whose process dies, can never be sent as
though it were whole, and Send attaches only the files that run recorded (never a folder listing).

What goes out follows the export policy (services/exports.py): restricted and demonstration records never;
values from a dataset whose reuse terms do not permit redistribution are withheld and listed with the reason.
A missing value is an empty cell, never 0.
"""
from __future__ import annotations

import csv
import logging
import os
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    Commodity, Country, DataRequest, DataRequestEvent, Dataset, FulfilRun, Indicator, Market, Observation,
)
from app.services.exports import REDISTRIBUTABLE

log = logging.getLogger(__name__)

STATUSES = ("new", "in_review", "awaiting_clarification", "in_progress", "closed")
RESOLUTIONS = ("fulfilled", "already_available", "unavailable", "out_of_scope", "withdrawn", "duplicate", "spam")
PRIORITIES = ("low", "normal", "high", "urgent")
SPATIAL = ("country", "subnational", "regional", "continental")
FORMATS = ("csv", "xlsx", "json", "other")
SEEN = ("yes", "no", "not_sure")
MAX_ROWS = 1_000_000  # per run; a larger request is refused with a reason (narrow it), never truncated
PROCESS_OWNER = f"web:{uuid.uuid4().hex[:12]}"
WEB_RUN_STALE = timedelta(minutes=30)  # a web run still "running" after this belongs to a dead process
CLI_RUN_STALE = timedelta(hours=4)

COLUMNS = ["iso3", "country", "indicator_id", "indicator_name", "geography_level", "geography_label", "market",
           "commodity", "price_type", "flow", "partner_iso3", "period_start", "period_end", "value", "unit",
           "original_value", "original_unit", "currency", "availability", "missing_reason", "validation_status",
           "quality_flags", "evidence_type", "dataset_id", "dataset_name", "licence", "release_id", "method_version"]


def reference(number: int, year: int) -> str:
    return f"REQ-{year}-{number:06d}"


def add_event(s: Session, request_id: str, actor: str, event_type: str, old=None, new=None, note=None) -> None:
    s.add(DataRequestEvent(request_id=request_id, actor=actor, event_type=event_type,
                           old_value=None if old is None else str(old), new_value=None if new is None else str(new),
                           note=note))


def snapshot(r: DataRequest, indicator_names: dict | None = None) -> dict:
    """Plain values for background emails (never pass an ORM row to a background task)."""
    names = indicator_names or {}
    return {"id": r.id, "reference": r.reference, "name": r.name, "email": r.email, "organization": r.organization,
            "role_title": r.role_title, "country": r.country, "contact_ok": r.contact_ok, "language": r.language,
            "topic": r.topic, "indicator_ids": list(r.indicator_ids or []),
            "indicator_names": [names.get(i, i) for i in r.indicator_ids or []],
            "country_codes": list(r.country_codes or []), "spatial_scope": r.spatial_scope,
            "time_period": r.time_period, "format_preferred": r.format_preferred, "description": r.description,
            "seen_on_platform": r.seen_on_platform, "seen_link": r.seen_link, "reason": r.reason,
            "needed_by": r.needed_by}


def availability(s: Session, indicator_ids: list[str], countries: list[str]) -> list[dict]:
    """What the platform already holds for the request (public records), from the coverage view."""
    if not indicator_ids:
        return []
    q = ("SELECT indicator_id, count(DISTINCT iso3), min(first_period), max(last_period) FROM observation_coverage "
         "WHERE NOT restricted AND n_available > 0 AND indicator_id = ANY(:ind)")
    params: dict = {"ind": indicator_ids}
    if countries:
        q += " AND iso3 = ANY(:c)"
        params["c"] = countries
    rows = s.execute(text(q + " GROUP BY indicator_id"), params).all()
    return [{"indicator_id": i, "countries_with_data": n, "first_period": a, "last_period": b} for i, n, a, b in rows]


# ---------------------------------------------------------------- plan
class PlanError(ValueError):
    pass


def plan(s: Session, r: DataRequest, overrides: dict | None = None) -> dict:
    """Indicators, countries and period to collect. Refuses (PlanError) rather than guessing."""
    o = overrides or {}
    indicators = o.get("indicator_ids") or list(r.indicator_ids or [])
    if not indicators:
        raise PlanError("The request names no indicator. Choose at least one before collecting.")
    known = set(s.scalars(select(Indicator.id).where(Indicator.id.in_(indicators))))
    unknown = [i for i in indicators if i not in known]
    if unknown:
        raise PlanError(f"Unknown indicators: {', '.join(unknown)}")
    countries = [c.upper() for c in (o.get("country_codes") or list(r.country_codes or []))]
    if o.get("all_countries"):
        countries = sorted(s.scalars(select(Country.iso3)))
    if not countries:
        raise PlanError("The request names no country (which is not the same as every country). Choose the "
                        "countries, or tick 'all 54 member States', before collecting.")
    valid = set(s.scalars(select(Country.iso3).where(Country.iso3.in_(countries))))
    bad = [c for c in countries if c not in valid]
    if bad:
        raise PlanError(f"Not ECA member States: {', '.join(bad)}")
    start, end = o.get("start") or r.period_start, o.get("end") or r.period_end
    try:
        start = date.fromisoformat(start) if isinstance(start, str) and start else start or None
        end = date.fromisoformat(end) if isinstance(end, str) and end else end or None
    except ValueError:
        raise PlanError("The period could not be read; give dates as YYYY-MM-DD.") from None
    if start and end and start > end:
        raise PlanError("The period starts after it ends.")
    return {"indicator_ids": indicators, "country_codes": countries,
            "start": start.isoformat() if start else None, "end": end.isoformat() if end else None}


# ---------------------------------------------------------------- collect
def run_dir(r: DataRequest, run_key: str) -> Path:
    return get_settings().object_store_dir / "fulfilment" / r.reference / run_key


def start_run(s: Session, r: DataRequest, params: dict, actor: str, owner: str = PROCESS_OWNER) -> FulfilRun:
    active = latest_run(s, r.id)
    if active is not None and run_state(active) == "running":
        raise PlanError("A collection is already running for this request.")
    run = FulfilRun(request_id=r.id, run_key=datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ"), owner=owner,
                    requested_by=actor, status="running", params=params, files=[], withheld=[])
    s.add(run)
    s.flush()
    add_event(s, r.id, actor, "fulfilment_started", new=run.run_key,
              note=f"indicators {', '.join(params['indicator_ids'])}; countries {len(params['country_codes'])}; "
                   f"period {params['start'] or 'all'} to {params['end'] or 'latest'}")
    return run


def latest_run(s: Session, request_id: str) -> FulfilRun | None:
    return s.scalar(select(FulfilRun).where(FulfilRun.request_id == request_id)
                    .order_by(FulfilRun.started_at.desc()).limit(1))


def run_state(run: FulfilRun, now: datetime | None = None) -> str:
    """running | succeeded | failed | interrupted (a "running" row whose process is gone)."""
    if run.status != "running":
        return run.status
    now = now or datetime.now(UTC)
    started = run.started_at if run.started_at.tzinfo else run.started_at.replace(tzinfo=UTC)
    limit = CLI_RUN_STALE if run.owner.startswith("cli:") else WEB_RUN_STALE
    return "interrupted" if now - started > limit else "running"


def _safe(name: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in name)


def collect(run_id: str) -> None:
    """Background body of Collect. Writes the files, then records the outcome; any failure fails the run."""
    from app.db import session_scope
    try:
        with session_scope() as s:
            run = s.get(FulfilRun, run_id)
            r = s.get(DataRequest, run.request_id)
            params, folder = dict(run.params), run_dir(r, run.run_key)
            ref = r.reference
        folder.mkdir(parents=True, exist_ok=False)  # a fresh folder per run: no file from an earlier run can mix in
        files, withheld = _write_files(folder, ref, params)
        with session_scope() as s:
            run = s.get(FulfilRun, run_id)
            run.files, run.withheld = files, withheld
            run.status, run.finished_at = "succeeded", datetime.now(UTC)
            add_event(s, run.request_id, "system", "fulfilment_collected", new=run.run_key,
                      note=f"{len(files)} file(s), {sum(f['rows'] for f in files)} rows"
                           + (f"; withheld {sum(w['rows'] for w in withheld)} rows" if withheld else ""))
    except Exception as e:  # noqa: BLE001
        log.exception("fulfilment run %s failed", run_id)
        try:
            with session_scope() as s:
                run = s.get(FulfilRun, run_id)
                run.status, run.finished_at, run.error = "failed", datetime.now(UTC), f"{type(e).__name__}: {e}"[:2000]
                add_event(s, run.request_id, "system", "fulfilment_failed", new=run.run_key, note=run.error)
        except Exception:  # noqa: BLE001
            log.exception("could not record the failure of fulfilment run %s", run_id)


def _write_files(folder: Path, ref: str, params: dict) -> tuple[list[dict], list[dict]]:
    from app.db import session_scope
    files, withheld, total = [], [], 0
    with session_scope() as s:
        names = {c.iso3: c.name_en for c in s.scalars(select(Country))}
        datasets = {d.id: d for d in s.scalars(select(Dataset))}
        for ind_id in params["indicator_ids"]:
            ind = s.get(Indicator, ind_id)
            q = (select(Observation, Market.name, Commodity.name)
                 .outerjoin(Market, Market.id == Observation.market_id)
                 .outerjoin(Commodity, Commodity.id == Observation.commodity_id)
                 .where(Observation.indicator_id == ind_id, Observation.iso3.in_(params["country_codes"]),
                        Observation.restricted.is_(False), Observation.is_demo.is_(False)))
            if params.get("start"):
                q = q.where(Observation.period_end >= date.fromisoformat(params["start"]))
            if params.get("end"):
                q = q.where(Observation.period_start <= date.fromisoformat(params["end"]))
            q = q.order_by(Observation.iso3, Observation.period_start, Observation.id).execution_options(yield_per=5000)
            name = _safe(f"{ref}_{ind_id}.csv")
            tmp = folder / (name + ".part")
            rows, held, countries, first, last = 0, {}, set(), None, None
            with tmp.open("w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(COLUMNS)
                for o, market, commodity in s.execute(q):
                    ds = datasets.get(o.dataset_id)
                    if ds is None or ds.redistribution not in REDISTRIBUTABLE:
                        key = (o.dataset_id, ds.redistribution if ds else "unknown")
                        held[key] = held.get(key, 0) + 1
                        continue
                    total += 1
                    if total > MAX_ROWS:
                        raise RuntimeError(f"More than {MAX_ROWS:,} rows; narrow the countries, period or indicators")
                    rows += 1
                    countries.add(o.iso3)
                    first = min(first, o.period_start) if first else o.period_start
                    last = max(last, o.period_end) if last else o.period_end
                    w.writerow([o.iso3, names.get(o.iso3, ""), ind_id, ind.name if ind else "", o.geography_level,
                                o.geography_label or "", market or "", commodity or "", o.price_type or "",
                                o.flow or "", o.partner_iso3 or "", o.period_start.isoformat(),
                                o.period_end.isoformat(), "" if o.value is None else repr(o.value), o.unit or "",
                                "" if o.original_value is None else repr(o.original_value), o.original_unit or "",
                                o.currency or "", o.availability, o.missing_reason or "", o.validation_status,
                                ";".join(o.quality_flags or []), o.evidence_type, o.dataset_id,
                                ds.name, ds.license or "", o.release_id, o.method_version])
            os.replace(tmp, folder / name)
            files.append({"name": name, "bytes": (folder / name).stat().st_size, "rows": rows, "indicator_id": ind_id,
                          "indicator_name": ind.name if ind else ind_id, "countries": sorted(countries),
                          "period": f"{first.isoformat()} to {last.isoformat()}" if first else ""})
            withheld += [{"indicator_id": ind_id, "dataset_id": d, "redistribution": red, "rows": n}
                         for (d, red), n in sorted(held.items())]
    return files, withheld


def file_path(r: DataRequest, run: FulfilRun, name: str) -> Path | None:
    """Only a file the run recorded, inside the run's own folder."""
    if name not in {f["name"] for f in run.files or []}:
        return None
    p = run_dir(r, run.run_key) / name
    return p if p.is_file() else None
