"""Overview: insight cards (Where / What changed / Why it matters / Evidence) with review and publication
status, the alert review summary and upcoming deadlines.

Public visitors see cards only for published briefs (current publications). Signed-in analysts also see cards for
alerts an analyst has escalated, the count of alerts awaiting review, and action and verification deadlines.
Card text is taken from approved content or from the rule engine's own summary; nothing is generated here.
"""
from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    ActionItem, Brief, BriefVersion, DecisionQuestion, DecisionRecord, Publication, VerificationRequest, WatchAlert,
)
from app.registry.countries import COUNTRIES

NAMES = {c[0]: {"en": c[3], "fr": c[4]} for c in COUNTRIES}
CLAIM_MARK = re.compile(r"\s*\[c\d+\]")


def where_label(geo: dict | None, locale: str = "en") -> str:
    geo = geo or {}
    if geo.get("rec"):
        return str(geo["rec"])
    iso = geo.get("iso3")
    codes = iso if isinstance(iso, list) else [iso] if iso else []
    names = [NAMES.get(c, {}).get(locale, c) for c in codes]
    return ", ".join(names) if names else ("n.d." if locale == "fr" else "n/a")


def _first_line(text: str | None) -> str:
    for line in (text or "").splitlines():
        line = CLAIM_MARK.sub("", line).strip()
        if line:
            return line
    return ""


def publication_cards(s: Session, limit: int = 6, locale: str = "en") -> list[dict]:
    rows = s.execute(select(Publication, Brief).join(Brief, Brief.id == Publication.brief_id)
                     .where(Publication.status == "current").order_by(Publication.published_at.desc())
                     .limit(limit)).all()
    cards = []
    for pub, b in rows:
        v = s.scalar(select(BriefVersion).where(BriefVersion.brief_id == b.id,
                                                BriefVersion.version == pub.brief_version))
        sections = {x["key"]: x for x in (v.sections if v else [])}
        q = s.get(DecisionQuestion, b.question_id) if b.question_id else None
        gaps = _first_line((sections.get("gaps") or {}).get("body"))
        cards.append({
            "kind": "publication", "id": pub.id, "title": b.title,
            "where": where_label(b.geography, locale), "period": b.period,
            "what_changed": _first_line((sections.get("findings") or {}).get("body")) or b.title,
            "why_it_matters": q.question if q else (b.audience and f"Prepared for {b.audience}.") or b.title,
            "limitations": gaps if gaps and gaps not in ("None recorded.",) else None,
            "evidence": {"evidence_pack_id": pub.evidence_pack_id, "claims": len(v.claims) if v else 0,
                         "href": f"/briefs/{b.id}"},
            "review_status": "approved", "publication_status": pub.status, "publication_kind": pub.kind,
            "date": pub.published_at,
        })
    return cards


def alert_cards(s: Session, limit: int = 6, locale: str = "en") -> list[dict]:
    from app.services.watch import RULES
    cards = []
    for a in s.scalars(select(WatchAlert).where(WatchAlert.status == "escalated")
                       .order_by(WatchAlert.last_evaluated_at.desc().nulls_last()).limit(limit)):
        rule = RULES.get(a.rule_id, {})
        where = a.geography_label or where_label({"iso3": a.iso3}, locale)
        if a.geography_label and a.iso3 and a.iso3 not in a.geography_label:
            where = f"{a.geography_label} ({NAMES.get(a.iso3, {}).get(locale, a.iso3)})"
        cards.append({
            "kind": "alert", "id": a.id, "title": f"{a.rule_id}: {where}",
            "where": where, "period": {"start": a.period_start, "end": a.period_end},
            "what_changed": a.summary,
            "why_it_matters": rule.get("question") or "",
            "limitations": "Watch rule tested on past harvests, with many false alarms; referred for analyst review." if rule.get("evaluation")
            else "Experimental watch rule, not yet evaluated against outcomes; referred for analyst review.",
            "evidence": {"observations": len((a.evidence or {}).get("observation_ids") or []),
                         "href": f"/early-warning?rule_id={a.rule_id}&iso3={a.iso3}&status=escalated"},
            "review_status": a.status, "publication_status": "not_published",
            "date": a.last_evaluated_at or a.first_seen_at,
        })
    return cards


def alert_summary(s: Session) -> dict:
    rows = s.execute(select(WatchAlert.status, func.count()).group_by(WatchAlert.status)).all()
    by_status = dict(rows)
    return {"open": by_status.get("open", 0), "escalated": by_status.get("escalated", 0),
            "by_status": by_status}


def deadlines(s: Session, days: int = 30, today: date | None = None) -> list[dict]:
    today = today or datetime.now(UTC).date()
    horizon = today + timedelta(days=days)
    out = []
    q = (select(ActionItem, DecisionRecord).join(DecisionRecord, DecisionRecord.id == ActionItem.decision_id)
         .where(ActionItem.status.not_in(("done", "cancelled"))))
    for a, d in s.execute(q):
        for kind, when in (("action_deadline", a.deadline), ("action_follow_up", a.follow_up_date)):
            if when and when <= horizon:
                out.append({"kind": kind, "date": when, "overdue": when < today, "status": a.status,
                            "title": a.description, "owner": a.responsible_person or a.responsible_institution,
                            "href": f"/decisions#action-{a.id}", "decision_id": d.id})
    for v in s.scalars(select(VerificationRequest).where(VerificationRequest.status == "open",
                                                         VerificationRequest.due_date.is_not(None),
                                                         VerificationRequest.due_date <= horizon)):
        out.append({"kind": "verification_due", "date": v.due_date, "overdue": v.due_date < today,
                    "status": v.status, "title": v.question, "owner": v.addressed_to,
                    "href": f"/briefs/{v.brief_id}" if v.brief_id else "/review", "blocking": v.blocking})
    for qn in s.scalars(select(DecisionQuestion).where(DecisionQuestion.status == "open",
                                                       DecisionQuestion.deadline.is_not(None),
                                                       DecisionQuestion.deadline <= horizon)):
        out.append({"kind": "question_deadline", "date": qn.deadline, "overdue": qn.deadline < today,
                    "status": qn.status, "title": qn.question, "owner": qn.owner_institution,
                    "href": f"/decisions#question-{qn.id}"})
    return sorted(out, key=lambda x: x["date"])


def overview(s: Session, signed_in: bool, locale: str = "en") -> dict:
    cards = publication_cards(s, locale=locale)
    out: dict = {"insights": cards, "alerts": None, "deadlines": None}
    if signed_in:
        out["insights"] = cards + alert_cards(s, locale=locale)
        out["alerts"] = alert_summary(s)
        out["deadlines"] = deadlines(s)
    return out
