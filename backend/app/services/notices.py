"""Source notices: published releases the Hub does not hold as data (app.registry.source_notices), shown only after a
reviewer approved them, and compared with what is loaded.

A review is tied to the entry's fingerprint: a changed entry is pending again. The newest review decides. A CH notice
retires when every one of its periods is loaded; the loaded totals are then reconciled with the published ones."""
import hashlib
import json
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import IngestionRun, Observation, SourceNoticeReview, SourceRelease
from app.models.products import AuditEvent
from app.registry.source_notices import NOTICES
from app.services.acute_sources import CH_DATASET as CH
from app.services.acute_sources import IPC_DATASET, one_distributor

DECISIONS = ("approved", "withdrawn")
RECONCILE_TOLERANCE_PCT = 1.0  # beyond the rounding of the published figure
OK = ("succeeded", "no_change")


def fingerprint(n: dict) -> str:
    return hashlib.sha256(json.dumps(n, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:40]


def _loaded_periods(s: Session, iso3: str) -> dict[tuple, dict]:
    """(situation, start, end) -> loaded CH/IPC totals, and the datasets that hold that period."""
    out: dict[tuple, dict] = {}
    for o in one_distributor(list(s.scalars(select(Observation).where(
            Observation.iso3 == iso3, Observation.indicator_id == "acute_fi_phase3plus",
            Observation.availability == "available", Observation.restricted.is_(False))))):
        k = ((o.attrs or {}).get("situation"), o.period_start.isoformat(), o.period_end.isoformat())
        d = out.setdefault(k, {"datasets": set()})
        d["datasets"].add(o.dataset_id)
        d.update(phase3plus=o.value, population_analysed=(o.denominator or {}).get("population_analysed"))
    return out


def duplicate_assessments(s: Session, iso3: str) -> list[dict]:
    """The same situation and period held from more than one distributor: one of them must be chosen, never both."""
    return [{"situation": k[0], "period_start": k[1], "period_end": k[2], "datasets": sorted(v["datasets"])}
            for k, v in sorted(_loaded_periods(s, iso3).items(), key=str) if len(v["datasets"]) > 1]


def reconcile(published: dict, loaded: dict) -> dict:
    """Loaded totals against the published, rounded ones: within half the rounding step plus the tolerance."""
    rows = {}
    for f in ("phase3plus", "population_analysed"):
        p, v = published.get(f), loaded.get(f)
        if p is None or v is None:
            continue
        rows[f] = {"published": p, "loaded": v, "difference": v - p,
                   "agrees": abs(v - p) <= published.get("rounded_to", 0) / 2 + p * RECONCILE_TOLERANCE_PCT / 100}
    return {"fields": rows, "agrees": bool(rows) and all(r["agrees"] for r in rows.values())}


def _latest_reviews(s: Session) -> dict[str, SourceNoticeReview]:
    out: dict[str, SourceNoticeReview] = {}
    for r in s.scalars(select(SourceNoticeReview).order_by(SourceNoticeReview.decided_at, SourceNoticeReview.id)):
        out[r.notice_id] = r
    return out


def _state(n: dict, r: SourceNoticeReview | None) -> str:
    if r is None or r.fingerprint != fingerprint(n):
        return "pending"
    return r.decision


def _annotate(s: Session, n: dict, today: date, loaded: dict) -> dict:
    from app.analytics.validity import acute_validity
    out = dict(n)
    if n["kind"] == "acute_food_insecurity":
        ps = []
        for p in n["periods"]:
            have = loaded.get((p["situation"], p["start"], p["end"]))
            ps.append(p | {"validity": acute_validity(p["situation"], p["start"], p["end"], today),
                           "loaded": have is not None, "reconciliation": reconcile(p, have) if have else None})
        out["periods"] = ps
        out["loaded"] = all(p["loaded"] for p in ps)
    if n["kind"] == "survey":
        # whether the JME release held has a survey of that year: read from the data, not assumed
        rows = s.scalars(select(Observation).where(
            Observation.iso3 == n["iso3"], Observation.dataset_id == n["dataset_id"],
            Observation.indicator_id.in_([e["measure"] for e in n["survey"]["estimates"]]))).all()
        first = int(n["survey"]["fieldwork"]["start"][:4])
        out["jme"] = {"included": any(first <= o.period_start.year <= n["survey"]["year"] for o in rows),
                      "latest_survey_year": max((o.period_start.year for o in rows), default=None),
                      "edition": next(((o.attrs or {}).get("jme_edition") for o in rows
                                       if (o.attrs or {}).get("jme_edition")), None)}
    return out


def for_country(s: Session, iso3: str, *, internal: bool = False, today: date | None = None) -> list[dict]:
    """Approved notices still needed for the public; for staff every entry with its review state."""
    today = today or date.today()
    entries = [n for n in NOTICES if n["iso3"] == iso3]
    if not entries:
        return []
    reviews, loaded, out = _latest_reviews(s), _loaded_periods(s, iso3), []
    for n in entries:
        r, state = reviews.get(n["id"]), None
        state = _state(n, r)
        a = _annotate(s, n, today, loaded)
        if not internal and (state != "approved" or a.get("loaded")):
            continue
        a["review"] = {"state": state, "reviewed_at": r.decided_at if r and state != "pending" else None}
        if internal:
            a["fingerprint"] = fingerprint(n)
            a["review"] |= {"reviewer_id": r.reviewer_id if r else None, "note": r.note if r else None}
        else:
            a.pop("transcribed_from", None)
        out.append(a)
    return out


def for_pack(s: Session, iso3s: set[str], today: date | None = None) -> list[dict]:
    """The approved notices of these countries as an evidence pack freezes them: JSON values, with the fingerprint that
    was approved, so a later change or withdrawal can be told (`changed_since`)."""
    out = []
    for iso3 in sorted(iso3s):
        for n in for_country(s, iso3, today=today):
            entry = next(x for x in NOTICES if x["id"] == n["id"])
            out.append(json.loads(json.dumps(n | {"fingerprint": fingerprint(entry)}, default=str)))
    return out


def changed_since(s: Session, frozen: list[dict]) -> dict[str, list[str]]:
    """Frozen notices that no longer stand: `withdrawn` (withdrawn, edited or removed since) and `loaded` (every period is
    now held as data)."""
    out: dict[str, list[str]] = {"withdrawn": [], "loaded": []}
    if not frozen:
        return out
    reviews = _latest_reviews(s)
    for f in frozen:
        n = next((x for x in NOTICES if x["id"] == f["id"]), None)
        if n is None or fingerprint(n) != f["fingerprint"] or _state(n, reviews.get(n["id"])) != "approved":
            out["withdrawn"].append(f["id"])
        elif _annotate(s, n, date.today(), _loaded_periods(s, n["iso3"])).get("loaded"):
            out["loaded"].append(f["id"])
    return out


def review(s: Session, notice_id: str, *, decision: str, seen_fingerprint: str, note: str | None, actor_id: str,
           actor_role: str) -> dict:
    n = next((x for x in NOTICES if x["id"] == notice_id), None)
    if n is None:
        raise KeyError(notice_id)
    if decision not in DECISIONS:
        raise ValueError(f"decision must be one of {DECISIONS}")
    if seen_fingerprint != fingerprint(n):
        raise ValueError("The notice changed since it was read; reload it and compare it with its document again.")
    s.add(SourceNoticeReview(notice_id=notice_id, fingerprint=seen_fingerprint, decision=decision, note=note,
                             reviewer_id=actor_id))
    s.add(AuditEvent(actor_id=actor_id, actor_role=actor_role, action=f"source_notice.{decision}",
                     entity_type="source_notice", entity_id=notice_id,
                     detail={"fingerprint": seen_fingerprint, "note": note}))
    s.flush()
    return next(x for x in for_country(s, n["iso3"], internal=True) if x["id"] == notice_id)


def availability(s: Session, iso3: str) -> dict:
    """What M1 holds, kept apart from whether an assessment applies today: when the source last published its file,
    when the Hub last imported and last checked it, and the newest reference period held."""
    held = _loaded_periods(s, iso3)
    cur = max((k for k in held if k[0] == "current"), key=lambda k: k[1], default=None)
    # the file this country's figures come from; without any, the IPC file, which covers every other country
    ds = (CH if CH in held[cur]["datasets"] else IPC_DATASET) if cur else IPC_DATASET
    rel = s.scalar(select(SourceRelease).where(SourceRelease.dataset_id == ds, SourceRelease.status == "accepted")
                   .order_by(SourceRelease.retrieved_at.desc()).limit(1))
    checked = s.scalar(select(func.max(IngestionRun.finished_at)).where(
        IngestionRun.dataset_id == ds, IngestionRun.status.in_(OK)))
    imported = s.scalar(select(func.max(IngestionRun.finished_at)).where(
        IngestionRun.dataset_id == ds, IngestionRun.status == "succeeded"))
    return {"dataset_id": ds, "source_published_at": rel.provider_modified_at if rel else None,
            "last_import_at": imported, "last_checked_at": checked,
            "latest_period": {"start": cur[1], "end": cur[2]} if cur else None}


def release_gaps(s: Session) -> list[dict]:
    """Registered CH/IPC releases not (or not fully) in the loaded data, or loaded with totals that disagree."""
    out = []
    for n in NOTICES:
        if n["kind"] != "acute_food_insecurity":
            continue
        a = _annotate(s, n, date.today(), _loaded_periods(s, n["iso3"]))
        missing = [f"{p['situation']} {p['start']} to {p['end']}" for p in a["periods"] if not p["loaded"]]
        differ = [f"{p['situation']} {p['start']} to {p['end']}" for p in a["periods"]
                  if p["reconciliation"] and not p["reconciliation"]["agrees"]]
        if missing or differ:
            out.append({"notice_id": n["id"], "iso3": n["iso3"], "dataset_id": n["dataset_id"],
                        "title": n["title"]["en"], "missing": missing, "differ": differ})
    return out
