"""M1 policy briefs: a decision framed before any evidence is read, an evidence plan with recorded waivers, human
implications and recommendations, checks, author sign-off and reviewer clearance.

It extends the ordinary brief workflow (services/briefs.py, services/review.py) instead of replacing it. The decision
and the recommendations belong to a brief version and enter its content hash; a sign-off or a clearance names that hash,
so any edit makes it void. A brief whose version has no `decision` follows the ordinary rules only."""
import re
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AuditEvent, Brief, BriefClearance, BriefSignoff, BriefVersion, Country, DecisionQuestion, EvidencePack, Publication,
)
from app.registry import policy_briefs as R
from app.services.briefs import FEWS_RUN, M1_WORKFLOW, NOTICE_RUN, PREVIOUS_RUN, check_claims

LIMITS = {"question": (15, 500), "owner": (3, 200), "purpose": (10, 300), "why_now": (10, 800), "stakes": (0, 800),
          "persona": (0, 200)}
REC_LIMITS = {"actor": (3, 200), "action": (15, 600), "expected_effect": (10, 400)}
MAX_RECOMMENDATIONS = 8
REASON_MIN = 10
HUMAN_SECTIONS = ("implications",)
SYSTEM_SECTIONS = ("changes",)  # written from the frozen comparison; never edited by hand
CITE = re.compile(r"\[(c\d+)\]")
# Digits that name something or give a duration, not a statistic: allowed without a citation in human text
NAMING = re.compile(r"\b(?:(?:SDGs?|Goal|Target|IPC|Phase|Admin|Agenda|Pillar|ODD|Cible)\s?\d+(?:\.\d+)?\+?"
                    r"|under[- ]5s?|\d+(?:\s?(?:-|to|–)\s?\d+)?[- ](?:day|week|month|year)s?)\b\+?(?!\s*\[c)", re.I)


def _now() -> datetime:
    return datetime.now(UTC)


def _error(message: str, status: int = 422):
    from app.services.review import WorkflowError
    return WorkflowError(message, status)


def _text(field: str, value, limits: dict) -> str:
    lo, hi = limits[field]
    v = re.sub(r"[ \t]+", " ", str(value or "")).strip()
    if len(v) < lo:
        raise _error(f"'{field.replace('_', ' ')}' needs at least {lo} characters")
    if len(v) > hi:
        raise _error(f"'{field.replace('_', ' ')}' is {len(v)} characters long; the limit is {hi}")
    return v


# ------------------------------------------------------------------ 1-2. decision and evidence plan
def build_plan(domain: str, tiers: dict[str, str] | None, waivers: dict[str, str] | None, actor: str | None) -> list[dict]:
    """The domain's plan with the author's changes. Lowering or leaving out required evidence needs a reason."""
    defaults = R.DOMAINS[domain]["plan"]
    tiers, waivers = tiers or {}, waivers or {}
    if set(tiers) - set(defaults) or set(tiers.values()) - set(R.TIERS):
        raise _error("The evidence plan names an unknown product or tier")
    out = []
    for pid, default in defaults.items():
        tier = tiers.get(pid, default)
        row = {"product_id": pid, "tier": tier, "default_tier": default, "waiver": None}
        if default == R.REQUIRED and tier != R.REQUIRED:
            reason = (waivers.get(pid) or "").strip()
            if len(reason) < REASON_MIN:
                raise _error(f"'{R.PRODUCTS[pid]['en']}' is required for this decision: give a reason of at least "
                             f"{REASON_MIN} characters to lower or exclude it")
            row["waiver"] = {"reason": reason, "by": actor, "at": _now().isoformat(), "from": default, "to": tier}
        out.append(row)
    if all(r["tier"] == R.EXCLUDED for r in out):
        raise _error("The evidence plan must keep at least one product")
    return out


def frame(data: dict, actor: str | None, previous: dict | None = None) -> dict:
    """The stored decision. The checklist wording is kept with it. The plan is fixed once evidence is built, unless
    the evidence is rebuilt."""
    for field, allowed in (("domain", R.DOMAINS), ("audience_layer", R.LAYERS), ("edition", R.EDITIONS)):
        if data.get(field) not in allowed:
            raise _error(f"'{field.replace('_', ' ')}' must be one of: {', '.join(allowed)}")
    d = {"contract_version": R.CONTRACT_VERSION, "domain": data["domain"], "audience_layer": data["audience_layer"],
         "edition": data["edition"]}
    exempt = data["audience_layer"] == "L4" or data["edition"] == "retrospective"
    for f in LIMITS:
        limits = LIMITS if not (exempt and f in ("owner", "purpose", "why_now")) else {f: (0, LIMITS[f][1])}
        d[f] = _text(f, data.get(f), limits)
    d["plan"] = previous["plan"] if previous else build_plan(data["domain"], data.get("tiers"), data.get("waivers"), actor)
    d["checklist_version"] = previous["checklist_version"] if previous else R.CHECKLIST_VERSION
    d["checklist"] = previous["checklist"] if previous else R.CHECKLIST
    return d


def _question(s: Session, iso3: str, d: dict, actor: str | None, today: date) -> DecisionQuestion:
    q = DecisionQuestion(question=d["question"], workflow=M1_WORKFLOW, owner_id=actor, owner_institution=d["owner"] or None,
                         geography={"iso3": [iso3]}, period={"as_of": today.isoformat()},
                         evidence_requirements=[f"{r['product_id']}: {r['tier']}" for r in d["plan"]])
    s.add(q)
    s.flush()
    s.add(AuditEvent(actor_id=actor, action="decision.framed", entity_type="decision_question", entity_id=q.id,
                     detail={"iso3": iso3, "domain": d["domain"],
                             "waivers": [r["product_id"] for r in d["plan"] if r["waiver"]]}))
    return q


def store_decision(s: Session, iso3: str, data: dict, actor: str | None, today: date | None = None) -> tuple[str, dict]:
    """Stage 1: recorded, and committed by the caller, before any evidence is read."""
    d = frame(data, actor)
    return _question(s, iso3, d, actor, today or date.today()).id, d


def evidence_held(s: Session, iso3: str, today: date | None = None) -> list[dict]:
    """Which evidence M1 holds for a country (the keys of `policy_options.EVIDENCE`) and its period, so that the page
    offers only questions the brief can answer. Presence and periods only: the author frames the decision without
    seeing a figure."""
    from app.services import food_security as fs
    from app.services.brief_checks import ENDED_FAIL_DAYS
    month = lambda d: f"{d[5:7]}/{d[:4]}"  # noqa: E731  (reads the same in English and French)
    span = lambda a: f"{month(a['period_start'])}–{month(a['period_end'])}"  # noqa: E731
    today = today or date.today()
    out: dict[str, str | None] = {}
    acute = fs.compute(s, "acute_fi_situation", iso3, today)[1]
    if acute["eligible"]:
        cur, proj = acute["outputs"]["current"], acute["outputs"].get("projected")
        out["acute"] = span(cur)
        last = max((x for x in (cur, proj) if x), key=lambda x: x["period_end"])
        if (today - date.fromisoformat(last["period_end"])).days <= ENDED_FAIL_DAYS:
            out["acute_recent"] = span(last)
        if proj and date.fromisoformat(proj["period_end"]) >= today:
            out["projection"] = span(proj)
        periods = (fs.compute(s, "assessment_timeline", iso3, today)[1]["outputs"] or {}).get("periods") or []
        current = [p for p in periods if p["situation"] == "current"]
        if current and (current[-1].get("comparability") or {}).get("comparable"):  # as the brief's own finding
            out["trend"] = span(current[-1])
    else:
        out["acute_missing"] = None
    profile = fs.compute(s, "nutrition_diet_profile", iso3, today)[1]
    if profile["eligible"]:
        rows = {r["indicator"]: r for r in profile["outputs"]["rows"] if (r["latest"] or {}).get("value") is not None}
        for key, change, indicators in (
                ("child_survey", None, ("stunting_prevalence",)),
                ("stunting", "stunting_change", ("stunting_prevalence_modelled", "stunting_prevalence")),
                ("wasting", None, ("wasting_prevalence",)),
                ("overweight", None, ("overweight_prevalence_modelled", "overweight_prevalence")),
                ("undernourishment", "undernourishment_change", ("undernourishment_prevalence",)),
                ("fies", None, ("fies_moderate_severe_prevalence",)),
                ("diet_cost", None, ("healthy_diet_cost_ppp",)),
                ("unaffordable", "unaffordable_change", ("healthy_diet_unaffordable_pct",))):
            held = [rows[i] for i in indicators if i in rows]
            if held:
                out[key] = held[0]["latest"]["period"]
                before = next((r["earlier"]["period"] for r in held if (r.get("earlier") or {}).get("value") is not None), None)
                if change and before:
                    out[change] = before
    return [{"id": k, "period": p} for k, p in out.items()]


# ------------------------------------------------------------------ 3. evidence
def build_pack(s: Session, iso3: str, d: dict, *, title: str, actor: str | None, today: date,
               question_id: str | None, brief_id: str | None = None) -> EvidencePack:
    from app.services import food_security as fs
    from app.services.briefs import create_evidence_pack
    runs = [fs.run_product(s, r["product_id"], iso3, actor, today) for r in d["plan"] if r["tier"] != R.EXCLUDED]
    if not any(r.status == "accepted" for r in runs):
        raise ValueError(f"none of the planned evidence is available for {iso3}: there is nothing to brief on")
    found: dict = {}

    def add_previous(snapshot: dict) -> None:
        try:
            with s.begin_nested():
                found["previous"] = previous_brief(s, iso3, d["domain"], today, snapshot, exclude=brief_id)
        except Exception as e:  # noqa: BLE001  (an unreadable old brief must not cost the new pack)
            found["previous"] = {"refusal": f"the previous brief could not be read ({type(e).__name__})"}
        if found["previous"]:
            snapshot[PREVIOUS_RUN] = found["previous"]
    return create_evidence_pack(s, title=title, product_run_ids=[r.id for r in runs], question_id=question_id,
                                actor_id=actor, extend=add_previous)


def create(s: Session, iso3: str, d: dict, question_id: str, *, title: str | None, actor: str | None,
           today: date | None = None) -> tuple[Brief, BriefVersion]:
    from app.services.briefs import draft_brief
    today = today or date.today()
    c = s.get(Country, iso3)
    title = (title or "").strip() or f"{c.name_en if c else iso3}: {R.DOMAINS[d['domain']]['en'].lower()}, {today:%B %Y}"
    pack = build_pack(s, iso3, d, title=title, actor=actor, today=today, question_id=question_id)
    return draft_brief(s, workflow=M1_WORKFLOW, pack_id=pack.id, title=title, audience=d["persona"] or d["owner"] or None,
                       geography={"iso3": iso3}, period={"as_of": today.isoformat()}, question_id=question_id,
                       actor_id=actor, decision=d)


# ------------------------------------------------------------------ the previous brief on the same question
def _run(snap: dict, pid: str) -> dict | None:
    return next((r for r in snap["runs"] if r["product_id"] == pid and r["status"] == "accepted"), None)


def _row(key, label, unit, then, now, then_period, now_period, nd=1) -> dict:
    """The printed change is the difference of the printed values, so the row adds up; the exact one is kept beside it."""
    a, b = round(then, nd), round(now, nd)
    return {"key": key, "label": label, "unit": unit, "decimals": nd, "then": then, "now": now, "then_period": then_period,
            "now_period": now_period, "change": round(b - a, nd), "change_size": abs(round(b - a, nd)),
            "change_exact": now - then}


def _comparable_chain(snap: dict, start: str, end: str, then: str) -> tuple[bool, str]:
    """Whether every current analysis from `then` to start/end is comparable with the one before it (the Hub's rule)."""
    r = _run(snap, "assessment_timeline")
    if r is None:
        return False, "the assessment timeline is not in this evidence pack, so comparability is not established"
    by = {f"{p['period_start']}/{p['period_end']}": p for p in r["outputs"].get("periods") or [] if p["situation"] == "current"}
    at, seen = f"{start}/{end}", set()
    while at != then:
        c = (by.get(at) or {}).get("comparability") or {}
        if at in seen or not c.get("previous"):
            return False, "the earlier analysis is no longer in the assessment timeline"
        if not c.get("comparable"):
            why = ", ".join(x.replace("_", " ") for x in c.get("reasons") or []) or "not recorded"
            return False, f"the analyses are not comparable ({why})"
        seen.add(at)
        at = c["previous"]
    return True, ""


def compare(old: dict, new: dict) -> tuple[list[dict], list[dict]]:
    """(comparable rows, measures not compared and why) between two frozen packs. Like is compared only with like."""
    from app.services.briefs import _pct_unit, _span
    rows, skipped = [], []
    a, b = _run(old, "acute_fi_situation"), _run(new, "acute_fi_situation")
    if a and b and (a["outputs"].get("current")) and (b["outputs"].get("current")):
        x, y = a["outputs"]["current"], b["outputs"]["current"]
        label, then_key = "Share in Phase 3 or above, population analysed", f"{x['period_start']}/{x['period_end']}"
        if x["classification_system"] != y["classification_system"]:
            ok, why = False, "the classification systems differ"
        elif then_key == f"{y['period_start']}/{y['period_end']}":
            same = x["phase3plus"] == y["phase3plus"] and x["population_analysed"] == y["population_analysed"]
            ok, why = False, ("both briefs use the same analysis" if same else
                              "the same analysis was revised by its source, which is not a change in the situation")
        else:
            ok, why = _comparable_chain(new, y["period_start"], y["period_end"], then_key)
        if ok:
            rows.append(_row("acute_share", label, "%", x["share_phase3plus_pct"], y["share_phase3plus_pct"], _span(x), _span(y)))
            rows.append(_row("acute_people", "People in Phase 3 or above", "people", x["phase3plus"], y["phase3plus"],
                             _span(x), _span(y), 0))
        else:
            skipped.append({"label": label, "why": why})
    a, b = _run(old, "nutrition_diet_profile"), _run(new, "nutrition_diet_profile")
    before = {r["indicator"]: r.get("latest") for r in a["outputs"]["rows"]} if a else {}
    for r in (b["outputs"]["rows"] if b else []):
        x, y = before.get(r["indicator"]), r.get("latest")
        if not x or not y or x.get("value") is None or y.get("value") is None:
            continue
        nd = 2 if r["indicator"] == "healthy_diet_cost_ppp" else 1
        if x["period"] == y["period"] and round(x["value"], nd) == round(y["value"], nd):
            why = "no newer figure since the previous brief"
        elif x.get("unit") != y.get("unit") or x.get("dataset") != y.get("dataset") or x.get("evidence_type") != y.get("evidence_type"):
            why = "the unit, source or type of evidence differs"
        elif x["period"] == y["period"]:
            why = "the source revised the same figure, which is not a change in the situation"
        elif "model" in (y.get("evidence_type") or ""):
            why = "the source estimates its whole series again with each release"
        elif {"below_threshold"} & (set(x.get("flags") or []) | set(y.get("flags") or [])):
            why = "one value is only published as below a threshold"
        else:
            rows.append(_row(r["indicator"], r["label"], _pct_unit(y.get("unit")), x["value"], y["value"], x["period"], y["period"], nd))
            continue
        skipped.append({"label": r["label"], "why": why})
    return rows, skipped


def previous_brief(s: Session, iso3: str, domain: str, today: date, snapshot: dict, exclude: str | None = None) -> dict | None:
    """The latest published policy brief on the same country and domain, with earlier evidence. Never a draft."""
    q = (select(Publication, Brief).join(Brief, Brief.id == Publication.brief_id)
         .where(Brief.workflow == M1_WORKFLOW, Publication.status == "current").order_by(Publication.published_at.desc()))
    for pub, b in s.execute(q):
        if b.id == exclude or (b.geography or {}).get("iso3") != iso3 or (b.period or {}).get("as_of", "") >= today.isoformat():
            continue
        v = s.scalar(select(BriefVersion).where(BriefVersion.brief_id == b.id, BriefVersion.version == pub.brief_version))
        if not v or not v.decision or v.decision["domain"] != domain:
            continue
        rows, skipped = compare(s.get(EvidencePack, v.evidence_pack_id).snapshot, snapshot)
        return {"brief_id": b.id, "version": v.version, "title": b.title, "as_of": b.period["as_of"],
                "published_at": pub.published_at.isoformat(), "rows": rows, "not_compared": skipped,
                "actions": [{k: r[k] for k in ("id", "actor", "action", "horizon")} for r in v.recommendations or []]}
    return None


# ------------------------------------------------------------------ 5. human judgment
def clean_recommendations(rows: list[dict], claims: list[dict]) -> list[dict]:
    if len(rows) > MAX_RECOMMENDATIONS:
        raise _error(f"A brief carries at most {MAX_RECOMMENDATIONS} recommendations")
    known, out = {c["id"] for c in claims}, []
    for n, r in enumerate(rows, start=1):  # numbered P1..Pn on every save, so there is never a gap
        if r.get("horizon") not in R.HORIZONS:
            raise _error(f"P{n}: choose a time horizon")
        ids = list(dict.fromkeys(r.get("evidence") or []))
        if set(ids) - known:
            raise _error(f"P{n} cites evidence that is not in this brief: {', '.join(sorted(set(ids) - known))}")
        try:
            texts = {f: _text(f, r.get(f), REC_LIMITS) for f in REC_LIMITS}
        except Exception as e:
            raise _error(f"P{n}: {e}") from e
        out.append({"id": f"P{n}", **texts, "horizon": r["horizon"], "evidence": ids, "ai_assisted": bool(r.get("ai_assisted"))})
    return out


def _rec_body(recs: list[dict] | None) -> str:
    return "\n".join(f"{r['actor']}: {r['action']} Expected effect: {r['expected_effect']}" for r in recs or [])


def full_check(sections: list[dict], claims: list[dict], snapshot: dict, decision: dict | None = None,
               recommendations: list[dict] | None = None) -> dict:
    """The one claim check, for drafts, human text and AI suggestions alike: at drafting and at every gate."""
    if decision is None:
        return check_claims(sections, claims, snapshot)
    human = [{"key": "implications", "body": next((x["body"] for x in sections if x["key"] == "implications"), "")},
             {"key": "recommendations", "body": _rec_body(recommendations)},
             {"key": "decision", "body": decision.get("why_now", "")}]
    human = [dict(h, heading=h["key"], body=NAMING.sub("", h["body"])) for h in human]
    rest = [x for x in sections if x["key"] != "implications"]
    out = check_claims(rest + human, claims, snapshot,
                       numeric_sections=("summary", "findings", "implications", "recommendations", "decision"))
    for p in out["problems"]:
        p["problem"] = p["problem"].replace("uncited number in findings", "number without a citation")
    return out


def _version_for_edit(s: Session, brief_id: str, base_version: int) -> tuple[Brief, BriefVersion, EvidencePack]:
    from app.services import review
    b = review.get_brief(s, brief_id)
    s.refresh(b, with_for_update=True)
    v = review.current_version(s, b)
    if v.decision is None:
        raise _error("This brief was not framed as a policy brief", 409)
    if v.version != base_version:
        raise _error("The brief changed since this page was loaded; reload it before saving", 409)
    return b, v, s.get(EvidencePack, v.evidence_pack_id)


def save_judgment(s: Session, brief_id: str, actor: str, *, base_version: int, implications: str | None = None,
                  recommendations: list[dict] | None = None) -> BriefVersion:
    """Either part may be saved without the other: None keeps what is stored."""
    from app.services import review
    b, v, pack = _version_for_edit(s, brief_id, base_version)
    recs = v.recommendations if recommendations is None else clean_recommendations(recommendations, v.claims)
    sections = [dict(x, body=implications.strip()) if x["key"] == "implications" and implications is not None else x
                for x in v.sections]
    return review._new_version(s, b, actor, pack=pack, sections=sections, claims=v.claims, assumptions=v.assumptions,
                               generation=v.generation, edit_kind="judgment", note=None, decision=v.decision,
                               recommendations=recs)


def save_decision(s: Session, brief_id: str, actor: str, *, base_version: int, data: dict) -> BriefVersion:
    from app.services import review
    b, v, pack = _version_for_edit(s, brief_id, base_version)
    d = frame(data | {"domain": v.decision["domain"]}, actor, previous=v.decision)
    _follow_question(s, b, d, actor)
    nv = review._new_version(s, b, actor, pack=pack, sections=v.sections, claims=v.claims, assumptions=v.assumptions,
                             generation=v.generation, edit_kind="framing", note=None, decision=d,
                             recommendations=v.recommendations)
    b.audience = d["persona"] or d["owner"] or None
    return nv


def _follow_question(s: Session, b: Brief, d: dict, actor: str) -> None:
    """The decision question on record follows the framing; what it said before is kept in its history."""
    q = s.get(DecisionQuestion, b.question_id) if b.question_id else None
    if q and (q.question, q.owner_institution or "") != (d["question"], d["owner"]):
        q.history = [*(q.history or []), {"question": q.question, "owner_institution": q.owner_institution, "by": actor,
                                          "at": _now().isoformat()}]
        q.question, q.owner_institution = d["question"], d["owner"] or None


# ------------------------------------------------------------------ corrections proposed for failed checks
FIX_SECTIONS = ("summary", "findings", "gaps", "implications")
FIX_DECISION = ("owner", "purpose", "why_now")


def fix_targets(v: BriefVersion) -> dict[str, str]:
    """What a correction may replace, and its present text. `P1.evidence` is a list of claim ids."""
    out = {x["key"]: x["body"] for x in v.sections if x["key"] in FIX_SECTIONS}
    out |= {k: v.decision.get(k, "") for k in FIX_DECISION}
    for r in v.recommendations or []:
        out |= {f"{r['id']}.{k}": r[k] for k in REC_LIMITS} | {f"{r['id']}.evidence": ", ".join(r["evidence"])}
    return out


def corrected(v: BriefVersion, changes: list[dict], actor: str | None) -> tuple[list, dict, list]:
    """(sections, decision, recommendations) of `v` with the changes made, by the rules of an ordinary edit."""
    known = fix_targets(v)
    new = {}
    for c in changes:
        if c["target"] not in known:
            raise _error(f"Unknown part of the brief: {c['target']}")
        new[c["target"]] = str(c["text"]).strip()
    empty = [k for k, x in new.items() if not x and k in FIX_SECTIONS]
    if empty:
        raise _error(f"A correction cannot empty a section: {', '.join(empty)}")
    sections = [dict(x, body=new[x["key"]]) if x["key"] in new else x for x in v.sections]
    framing = {k: new[k] for k in FIX_DECISION if k in new}
    decision = frame(v.decision | framing, actor, previous=v.decision) if framing else v.decision
    recs = []
    for r in v.recommendations or []:
        mine = {k.split(".")[1]: x for k, x in new.items() if k.startswith(f"{r['id']}.")}
        if "evidence" in mine:
            mine["evidence"] = re.findall(r"c\d+", mine["evidence"])
        recs.append(r | mine | {"ai_assisted": True} if any(r[k] != x for k, x in mine.items()) else r)
    return sections, decision, clean_recommendations(recs, v.claims)


def as_version(v: BriefVersion, pack: EvidencePack, sections: list, decision: dict, recs: list) -> BriefVersion:
    """The version these texts would make, for checking only: never added to the session."""
    from app.services.briefs import content_hash
    return BriefVersion(brief_id=v.brief_id, version=v.version, evidence_pack_id=pack.id, sections=sections, claims=v.claims,
                        assumptions=v.assumptions, figures=v.figures, generation=v.generation, created_by=v.created_by,
                        content_hash=content_hash(sections, v.claims, v.assumptions, pack.snapshot_hash, decision, recs),
                        decision=decision, recommendations=recs)


def save_fix(s: Session, brief_id: str, actor: str, *, base_version: int, changes: list[dict],
             request_id: str | None = None) -> BriefVersion:
    """A person accepts corrections, as proposed or reworded. They become an ordinary new version."""
    from app.models import AIRequest
    from app.services import review
    b, v, pack = _version_for_edit(s, brief_id, base_version)
    r = s.get(AIRequest, request_id) if request_id else None
    if request_id and (r is None or r.brief_id != b.id or r.task != "fix" or r.status != "succeeded"):
        raise _error("The AI suggestion was not found for this brief", 404)
    sections, decision, recs = corrected(v, changes, actor)
    if decision is not v.decision:
        _follow_question(s, b, decision, actor)
    gen = v.generation or {}
    if r:
        gen = gen | {"ai_fixes": [*gen.get("ai_fixes", []), {
            "request_id": r.id, "model": r.served_model or r.model, "checks": (r.output or {}).get("checks"),
            "targets": [c["target"] for c in changes], "applied_by": actor, "applied_at": _now().isoformat()}]}
    nv = review._new_version(s, b, actor, pack=pack, sections=sections, claims=v.claims, assumptions=v.assumptions, generation=gen,
                             edit_kind="ai_fix", note=None, decision=decision, recommendations=recs)
    b.audience = decision["persona"] or decision["owner"] or None
    if r:
        r.applied_version, r.applied_by, r.applied_at = nv.version, actor, _now()
    return nv


def _claim_keys(claims: list[dict], snap: dict) -> dict[str, tuple]:
    """Claim id -> what it measures, whatever its number: product, path and indicator."""
    product = {r["run_id"]: r["product_id"] for r in snap["runs"]}
    # The position of a labelled row may shift between packs; a source notice's periods share one label, so stay as they are
    return {c["id"]: (product.get(c["refs"][0]["run_id"], c["refs"][0]["run_id"]),
                      re.sub(r"\.\d+\.", ".*.", c["refs"][0]["path"]) if c.get("label") and c["refs"][0]["run_id"] != NOTICE_RUN
                      else c["refs"][0]["path"], c.get("label")) for c in claims if c.get("refs")}


def carry_judgment(old: BriefVersion, old_snap: dict, claims: list[dict], snap: dict) -> tuple[str, list[dict], list[str]]:
    """The author's text moved to a rebuilt pack: each citation follows its measure to its new number. A citation with
    no counterpart is written `[c5: no longer in the evidence]`, which the claim check refuses until it is resolved."""
    new = {k: cid for cid, k in _claim_keys(claims, snap).items()}
    follow = {cid: new.get(k) for cid, k in _claim_keys(old.claims, old_snap).items()}
    lost: set[str] = set()

    def sub(text: str) -> str:
        def one(m):
            if follow.get(m[1]):
                return f"[{follow[m[1]]}]"
            lost.add(m[1])
            return f"[{m[1]}: no longer in the evidence]"
        return CITE.sub(one, text)
    body = sub(next((x["body"] for x in old.sections if x["key"] == "implications"), ""))
    recs = []
    for r in old.recommendations or []:
        lost |= {i for i in r["evidence"] if not follow.get(i)}
        recs.append(r | {k: sub(r[k]) for k in REC_LIMITS} | {"evidence": [follow[i] for i in r["evidence"] if follow.get(i)]})
    return body, recs, sorted(lost)


def rebuild_evidence(s: Session, brief_id: str, actor: str, *, base_version: int, tiers: dict | None = None,
                     waivers: dict | None = None, today: date | None = None) -> BriefVersion:
    """Read the planned evidence again and write the evidence sections afresh. The author's judgment is kept."""
    from app.services import review
    b, v, _ = _version_for_edit(s, brief_id, base_version)
    today = today or date.today()
    d = v.decision
    if tiers is not None:
        d = d | {"plan": build_plan(d["domain"], tiers, waivers, actor)}
    b.period = dict(b.period or {}, as_of=today.isoformat())
    pack = build_pack(s, b.geography["iso3"], d, title=b.title, actor=actor, today=today, question_id=b.question_id,
                      brief_id=b.id)
    return review.redraft(s, b.id, actor, pack.id, "Evidence rebuilt", decision=d)


# ------------------------------------------------------------------ 7. sign-off
def signable(v: BriefVersion) -> list[str]:
    return ["decision", *(x["key"] for x in v.sections), "recommendations"]


def signoff_for(s: Session, v: BriefVersion) -> BriefSignoff | None:
    return s.scalar(select(BriefSignoff).where(BriefSignoff.brief_id == v.brief_id, BriefSignoff.content_hash == v.content_hash)
                    .order_by(BriefSignoff.signed_at.desc()).limit(1))


def sign_off(s: Session, brief_id: str, actor: str, *, content_hash: str, sections: list[str]) -> BriefSignoff:
    from app.services import brief_checks, review
    b = review.get_brief(s, brief_id)
    v = review.current_version(s, b)
    if v.decision is None:
        raise _error("This brief was not framed as a policy brief", 409)
    if actor not in review.authors(s, b):
        raise _error("Only an author of the brief can sign it off", 403)
    if b.state not in ("draft", "changes_requested"):
        raise _error(f"A brief in state '{b.state}' cannot be signed off", 409)
    if content_hash != v.content_hash:
        raise _error("The brief changed after this page was loaded; read the current text before signing it", 409)
    missing = [x for x in signable(v) if x not in sections]
    if missing:
        raise _error(f"Confirm every section before signing off; still open: {', '.join(missing)}")
    row = BriefSignoff(brief_id=b.id, version=v.version, content_hash=v.content_hash, signed_by=actor,
                       sections=signable(v), checks=brief_checks.run(s, b, v))
    s.add(row)
    s.add(AuditEvent(actor_id=actor, action="brief.signed_off", entity_type="brief", entity_id=b.id,
                     detail={"version": v.version, "content_hash": v.content_hash}))
    s.flush()
    return row


def submission_problems(s: Session, b: Brief, v: BriefVersion) -> list[str]:
    from app.services import brief_checks
    out = [f"{c['title']}: {c['detail']}" for c in brief_checks.run(s, b, v) if c["status"] == "fail"]
    if signoff_for(s, v) is None:
        out.append("the author has not signed off this version")
    return out


# ------------------------------------------------------------------ 8-9. clearance
def judged_products(snap: dict) -> list[str]:
    return [r["product_id"] for r in snap["runs"] if r["status"] == "accepted"] + [k for k in (NOTICE_RUN, FEWS_RUN) if snap.get(k)]


def clearance_for(s: Session, v: BriefVersion, *, authorized: bool = True, reviewer_id: str | None = None) -> BriefClearance | None:
    q = select(BriefClearance).where(BriefClearance.brief_id == v.brief_id, BriefClearance.content_hash == v.content_hash)
    if authorized:
        q = q.where(BriefClearance.authorized.is_(True))
    if reviewer_id:
        q = q.where(BriefClearance.reviewer_id == reviewer_id)
    return s.scalar(q.order_by(BriefClearance.updated_at.desc()).limit(1))


def clearance_problems(d: dict, products: list[str], answers: dict, suitability: dict) -> list[str]:
    out = []
    for it in d["checklist"]:
        a = answers.get(it["id"]) or {}
        verdict, reason, label = a.get("answer"), (a.get("reason") or "").strip(), it["label"]["en"]
        if verdict not in ("acceptable", "changes_required", "not_applicable"):
            out.append(f"not answered: {label}")
        elif verdict == "changes_required":
            out.append(f"changes required: {label}" + ("" if len(reason) >= REASON_MIN else " (say what must change)"))
        elif verdict == "not_applicable" and not it["allow_na"]:
            out.append(f"'not applicable' is not possible for: {label}")
        elif verdict == "not_applicable" and len(reason) < REASON_MIN:
            out.append(f"say why it does not apply: {label}")
        elif it["needs_source"] and verdict == "acceptable" and len(reason) < 20:
            out.append(f"say what was checked, from which source and when: {label}")
    for pid in products:
        x, name = suitability.get(pid) or {}, R.PRODUCTS.get(pid, {"en": "Source notices"})["en"]
        if x.get("verdict") not in ("suitable", "limited", "unsuitable"):
            out.append(f"evidence not judged: {name}")
        elif x["verdict"] == "unsuitable":
            out.append(f"evidence judged unsuitable: {name}")
        elif x["verdict"] == "limited" and len((x.get("reason") or "").strip()) < REASON_MIN:
            out.append(f"say what limits the evidence: {name}")
    return out


def save_clearance(s: Session, brief_id: str, *, actor: str, actor_role: str, content_hash: str, checklist_fingerprint: str,
                   answers: dict, suitability: dict, note: str | None, authorize: bool) -> BriefClearance:
    """A reviewer's explained answers. Answering is not authorizing: release needs `authorize`, complete answers, every
    section approved and checks that still pass."""
    from app.config import get_settings
    from app.models.common import Role
    from app.services import brief_checks, review
    b = review.get_brief(s, brief_id)
    v = review.current_version(s, b)
    if v.decision is None:
        raise _error("This brief was not framed as a policy brief", 409)
    if review._rank(actor_role) < review._rank(Role.reviewer):
        raise _error("Requires role 'reviewer' or higher", 403)
    if actor in review.authors(s, b) and not get_settings().allow_self_review:
        raise _error("Authors cannot clear their own brief", 403)
    if b.state != "in_review":
        raise _error(f"The brief is not in review (state is '{b.state}')", 409)
    if content_hash != v.content_hash or checklist_fingerprint != R.fingerprint(v.decision["checklist"]):
        raise _error("The brief or its checklist changed after this page was loaded; reload before answering", 409)
    ids, products = {i["id"] for i in v.decision["checklist"]}, judged_products(s.get(EvidencePack, v.evidence_pack_id).snapshot)
    row = clearance_for(s, v, authorized=False, reviewer_id=actor)
    if row is None:
        row = BriefClearance(brief_id=b.id, version=v.version, content_hash=v.content_hash, reviewer_id=actor,
                             checklist_version=v.decision["checklist_version"], checklist_fingerprint=checklist_fingerprint)
        s.add(row)
    row.answers = {k: x for k, x in answers.items() if k in ids}
    row.suitability = {k: x for k, x in suitability.items() if k in products}
    row.note, row.updated_at, row.authorized = (note or "").strip() or None, _now(), False
    if authorize:
        problems = clearance_problems(v.decision, products, row.answers, row.suitability)
        problems += [f"{c['title']}: {c['detail']}" for c in brief_checks.run(s, b, v) if c["status"] == "fail"]
        if signoff_for(s, v) is None:
            problems.append("the author's sign-off is missing for this version")
        if any(i.status != "approved" for i in review.items_for(s, b) if i.status != "invalidated"):
            problems.append("not every section is approved")
        if problems:
            raise _error("Release cannot be authorized: " + "; ".join(problems), 409)
        row.authorized = True
        s.add(AuditEvent(actor_id=actor, action="brief.release_authorized", entity_type="brief", entity_id=b.id,
                         detail={"version": v.version, "content_hash": v.content_hash, "checklist": row.checklist_version,
                                 "self_review": actor in review.authors(s, b)}))
    s.flush()
    if authorize:
        review._maybe_approve(s, b, actor)
    return row
