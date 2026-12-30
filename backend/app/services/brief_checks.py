"""Pre-clearance checks of an M1 policy brief. Each check names the section it concerns and what to do about it. The
same report is shown to the author, stored with the sign-off and run again at submission, clearance and publication."""
import re
from datetime import UTC, date, datetime

from sqlalchemy.orm import Session

from app.models import Brief, BriefVersion, EvidencePack
from app.registry import policy_briefs as R
from app.services import policy_brief as P
from app.services.briefs import PREVIOUS_RUN, _hash

SUMMARY_WORDS = 180
PACK_WARN_DAYS, PACK_FAIL_DAYS = 45, 75
ENDED_FAIL_DAYS = 183  # Cadre Harmonisé runs twice a year: longer than this after the period ended, a cycle was missed
AGE_CHECKS = {"evidence_age", "reference_period", "source_changes"}  # fail only because time passed

HEDGE = re.compile(r"\b(may|might|could|risk|if|unless|avoid|prevent|would|peut|pourrait|risque|si|éviter)\b", re.I)
NEGATED = re.compile(r"\b(no|not|none|never|nor|without|aucune?|pas|sans)\b", re.I)
FAMINE = re.compile(r"\bfamines?\b", re.I)
PROJECTED = re.compile(r"\b(project\w*|expected|forecast\w*|anticipated|prévu\w*|attendu\w*)\b", re.I)
PRESENT = re.compile(r"\b(currently|now|today|at present|are facing|is facing|actuellement|aujourd'hui)\b", re.I)
# "most" as a majority ("most households"), not as a superlative ("the most recent analysis", "most affected areas")
MOST = re.compile(r"(?<!\bat )(?<!\bthe )(?<!\bits )(?<!\btheir )\bmost\b(?!\s+(?:recent|recently|likely|probable|severe|severely|serious|"
                  r"urgent|urgently|important|affected|vulnerable|exposed|at[- ]risk|in need|food[- ]insecure|common|commonly|effective|"
                  r"relevant|reliable|critical|acute|pressing)\b)|\b(?:majority|la plupart|majorité)\b", re.I)
OF_ALL = re.compile(r"\bof (?:the (?:national |total |country's )?population|the country|all people|nigerians)\b(?!\s+(?:of the areas? )?analysed)", re.I)
CAUSE = re.compile(r"\b(?:caused by|because of|due to|driven by|result(?:s|ed|ing)? (?:of|from)|en raison de|à cause de)\b[^.]{0,60}"
                   r"\b(conflicts?|insecurity|drought|floods?|flooding|climate|prices?|inflation|displacement|conflits?|sécheresse|"
                   r"inondations?|climat|prix)\b", re.I)
SENTENCE = re.compile(r"(?<=[.;])\s+")


# How a check that did not pass can be put right: by a corrected text the AI may propose, by reading the evidence again,
# or by asking for a first suggestion of a part not written yet. The others are for a person to weigh.
FIX = {**dict.fromkeys(("wording_famine", "wording_projection", "wording_present", "wording_most", "wording_coverage", "wording_cause",
                        "claims", "gaps_named", "framing", "rec_evidence", "evidence_chain", "summary_length", "change", "one_page",
                        "reference_period"), "ai"),
       **dict.fromkeys(("snapshot", "required_evidence", "evidence_age", "source_changes"), "rebuild"),
       **dict.fromkeys(("implications", "recommendations"), "suggest")}
# the author says that the analysis used is over: "the period ended in August 2026", "no analysis covers today"
ENDED = re.compile(r"\b(?:(?:has|have|had)? ?ended|is over|expired|no (?:\w+ )?(?:analysis|classification|projection) covers|terminée?s?|"
                   r"échue?s?|expirée?s?|aucune (?:analyse|projection) ne couvre)\b", re.I)
RANK = {"pass": 0, "warn": 1, "fail": 2}


def _check(id_, group, title, status, detail, section, action=None) -> dict:
    return {"id": id_, "group": group, "title": title, "status": status, "detail": detail, "section": section,
            "action": action if status != "pass" else None, "fix": FIX.get(id_) if status != "pass" else None}


def _sentences(v: BriefVersion) -> list[tuple[str, str, str]]:
    """(section, sentence, its paragraph) of every section that states something about the country."""
    body = {x["key"]: x["body"] for x in v.sections}
    texts = [(k, body.get(k, "")) for k in ("summary", "findings", "implications")]
    texts += [("recommendations", P._rec_body(v.recommendations)), ("decision", v.decision.get("why_now", ""))]
    return [(k, t, line) for k, x in texts for line in x.splitlines() for t in SENTENCE.split(line) if t.strip()]


def _wording(v: BriefVersion, snap: dict) -> list[dict]:
    claims = {c["id"]: c for c in v.claims}
    product = {r["run_id"]: r["product_id"] for r in snap["runs"]}
    acute = P._run(snap, "acute_fi_situation")
    cur = (acute["outputs"].get("current") if acute else None) or {}
    famine_areas = max([((acute["outputs"].get(k) or {}).get("areas_by_phase") or {}).get("5") or 0
                        for k in ("current", "projected")] if acute else [0])
    ended = cur.get("validity") in ("historical", "expired_projection")
    found: dict[str, list] = {k: [] for k in ("famine", "projection", "present", "most", "coverage", "cause")}

    def refs(text):
        for i in P.CITE.findall(text):
            c = claims.get(i)
            if c and c["refs"]:
                yield c, product.get(c["refs"][0]["run_id"], ""), c["refs"][0]["path"]
    for section, t, paragraph in _sentences(v):
        cited = list(refs(t))
        if FAMINE.search(t) and not famine_areas and not NEGATED.search(t):
            found["famine"].append((section, t))
        if any(p == "acute_fi_situation" and path.startswith("outputs.projected.") for _, p, path in cited) and not PROJECTED.search(paragraph):
            found["projection"].append((section, t))
        if ended and PRESENT.search(t) and any(path.startswith("outputs.current.") for _, _, path in cited):
            found["present"].append((section, t))
        shares = [c["value"] for c, _, _ in cited if c.get("unit") == "%" and isinstance(c["value"], (int, float))]
        if MOST.search(t) and shares and max(shares) < 50:
            found["most"].append((section, t))
        if OF_ALL.search(t) and any(path.endswith("share_phase3plus_pct") for _, _, path in cited):
            found["coverage"].append((section, t))
        if CAUSE.search(t) and not HEDGE.search(t) and not NEGATED.search(t):
            found["cause"].append((section, t))
    rules = [
        ("famine", "Famine is named only where areas are classified", "fail", "no area in this evidence is classified in Phase 5 (Famine)",
         "Remove the word, or state that no area is classified in Famine."),
        ("projection", "Projections are worded as projections", "fail", "a projected figure is written as if observed",
         "Write that the figure was projected and give its period."),
        ("present", "An ended period is not called current", "fail", "the analysis period has ended but the text describes it as now",
         "Give the reference period instead of 'now' or 'currently'."),
        ("most", "'Most' is used only above half", "fail", "'most' is used for a share under 50%", "Give the share instead."),
        ("coverage", "Shares refer to the population analysed", "fail", "a Phase 3 share is given as a share of the whole population",
         "Write 'of the population analysed'."),
        ("cause", "Causes are supported by the evidence", "warn", "a cause is stated, but this evidence measures the situation and not its causes",
         "Word it as a possible cause, or name the source of the claim in the text."),
    ]
    out = []
    for key, title, level, detail, action in rules:
        hits = found[key]
        out.append(_check(f"wording_{key}", "wording", title, level if hits else "pass",
                          f"{detail}: \"{hits[0][1].strip()[:160]}\"" + (f" (and {len(hits) - 1} more)" if len(hits) > 1 else "")
                          if hits else "no problem found", hits[0][0] if hits else "findings", action))
    return out


def _parts(snap: dict) -> dict:
    bad = []
    r = P._run(snap, "acute_fi_situation")
    for k in ("current", "projected"):
        a = (r["outputs"].get(k) if r else None) or {}
        p3, p4, n = a.get("phase3plus"), a.get("phase4plus"), a.get("population_analysed")
        if None not in (p3, n) and p3 > n:
            bad.append(f"{k}: Phase 3 or above exceeds the population analysed")
        if None not in (p3, p4) and p4 > p3:
            bad.append(f"{k}: Phase 4 or above exceeds Phase 3 or above")
        if None not in (p3, n, a.get("share_phase3plus_pct")) and n and abs(100 * p3 / n - a["share_phase3plus_pct"]) > 0.15:
            bad.append(f"{k}: the share does not match the people it is computed from")
    return _check("parts", "consistency", "No part is larger than its whole", "fail" if bad else "pass",
                  "; ".join(bad) or "people and shares are consistent", "findings", "Report the source data, then rebuild the evidence.")


_FIT: dict[str, str | None] = {}  # content hash -> why the one-page note does not fit (rendering is the slow check)


def content_checks(s: Session, b: Brief, v: BriefVersion) -> list[dict]:
    """Checks whose result depends on the brief's content alone, never on the calendar."""
    pack = s.get(EvidencePack, v.evidence_pack_id)
    snap, d, recs = pack.snapshot, v.decision, v.recommendations or []
    body = {x["key"]: x["body"] for x in v.sections}
    out = [_check("snapshot", "evidence", "The frozen evidence is unchanged",
                  "pass" if _hash(snap) == pack.snapshot_hash else "fail", f"SHA-256 {pack.snapshot_hash[:12]}…", "evidence",
                  "Rebuild the evidence.")]
    status = {r["product_id"]: r["status"] for r in snap["runs"]}
    missing = [R.PRODUCTS[r["product_id"]]["en"] for r in d["plan"]
               if r["tier"] == R.REQUIRED and status.get(r["product_id"]) != "accepted"]
    out.append(_check("required_evidence", "evidence", "Required evidence is available", "warn" if missing else "pass",
                      f"not available: {', '.join(missing)}" if missing else "every required product gave a result", "evidence",
                      "Keep the gap stated in the brief, or rebuild once the source publishes."))
    unnamed = [r["product_id"] for r in snap["runs"] if r["status"] != "accepted" and (r["eligibility"].get("gaps") or [])
               and not any(g["requirement"] in body.get("gaps", "") for g in r["eligibility"]["gaps"])]
    out.append(_check("gaps_named", "evidence", "Every gap is named in the text", "fail" if unnamed else "pass",
                      f"not mentioned: {', '.join(R.PRODUCTS[x]['en'] for x in unnamed)}" if unnamed else "gaps are stated", "gaps",
                      "State the missing evidence in 'Evidence gaps and limitations'."))
    waived = [R.PRODUCTS[r["product_id"]]["en"] for r in d["plan"] if r["waiver"]]
    if waived:
        out.append(_check("waivers", "evidence", "Required evidence was waived", "warn", ", ".join(waived), "decision",
                          "The reviewer must agree with the reason given."))
    cc = P.full_check(v.sections, v.claims, snap, d, recs)
    out.append(_check("claims", "grounding", "Every figure matches its cited evidence", "pass" if cc["passed"] else "fail",
                      "; ".join(x["problem"] for x in cc["problems"][:4]) or f"{len(v.claims)} cited figures checked", "findings",
                      "Correct the figure or its citation, for example 12.3% [c1]."))
    out += _wording(v, snap)
    exempt = d["audience_layer"] == "L4" or d["edition"] == "retrospective"
    lacking = [f.replace("_", " ") for f in ("owner", "purpose", "why_now") if not d.get(f)]
    out.append(_check("framing", "judgment", "The decision is fully framed", "fail" if lacking and not exempt else "pass",
                      f"missing: {', '.join(lacking)}" if lacking else "owner, purpose and reason are given", "decision",
                      "Complete the decision."))
    has = bool(body.get("implications", "").strip())
    out.append(_check("implications", "judgment", "Implications are written", "pass" if has else "fail",
                      "written by a person" if has else "no implications yet", "implications", "Write what the findings mean for the decision."))
    out.append(_check("recommendations", "judgment", "There is at least one recommendation", "pass" if recs else "fail",
                      f"{len(recs)} recommendations" if recs else "none yet", "recommendations", "Add a recommendation."))
    bare = [r["id"] for r in recs if not r["evidence"]]
    out.append(_check("rec_evidence", "judgment", "Every recommendation cites evidence", "fail" if bare else "pass",
                      f"no evidence: {', '.join(bare)}" if bare else "all cite evidence", "recommendations",
                      "Select the figures the recommendation rests on."))
    carried = set(P.CITE.findall("\n".join(body.get(k, "") for k in ("summary", "findings", "implications", "changes"))))
    stray = [f"{r['id']} ({', '.join(i for i in r['evidence'] if i not in carried)})" for r in recs if set(r["evidence"]) - carried]
    out.append(_check("evidence_chain", "judgment", "Recommendations rest on evidence the brief presents", "fail" if stray else "pass",
                      f"cited nowhere else: {'; '.join(stray)}" if stray else "every cited figure is in a finding or an implication",
                      "recommendations", "Mention the figure in the implications, or cite another one."))
    n = len(P.CITE.sub("", body.get("summary", "")).split())
    out.append(_check("summary_length", "consistency", "The summary is short", "pass" if n <= SUMMARY_WORDS else "fail",
                      f"{n} words; the limit is {SUMMARY_WORDS}", "summary", "Shorten the summary."))
    out.append(_parts(snap))
    prev = snap.get(PREVIOUS_RUN) or {}
    if prev.get("rows"):
        ids = {c["id"] for c in v.claims if c["refs"] and c["refs"][0]["run_id"] == PREVIOUS_RUN}
        said = ids & set(P.CITE.findall("\n".join(body.get(k, "") for k in ("summary", "findings", "implications")))
                         + [i for r in recs for i in r["evidence"]])
        out.append(_check("change", "consistency", "The brief says what changed since the previous one", "pass" if said else "warn",
                          "a change is cited" if said else "the comparison is available but no text refers to it", "implications",
                          "Say what the change means for the decision."))

    if v.content_hash not in _FIT:
        from app.services import exports
        try:
            exports.one_page(exports.build_document(s, b, v))
            result = None
        except exports.DoesNotFit as e:
            result = str(e)
        while len(_FIT) >= 256:
            _FIT.pop(next(iter(_FIT)))
        _FIT[v.content_hash] = result
    problem = _FIT[v.content_hash]
    out.append(_check("one_page", "consistency", "The one-page note fits one page", "fail" if problem else "pass",
                      problem or "measured on the PDF", "recommendations",
                      "Shorten the first recommendation, the implications or the decision text."))
    return out


def age_checks(s: Session, b: Brief, v: BriefVersion, today: date | None = None) -> list[dict]:
    from app.services import review
    today = today or datetime.now(UTC).date()
    snap, d = s.get(EvidencePack, v.evidence_pack_id).snapshot, v.decision
    now = d["edition"] != "retrospective"
    age = (today - date.fromisoformat((b.period or {}).get("as_of") or snap["frozen_at"][:10])).days
    level = "fail" if now and age > PACK_FAIL_DAYS else "warn" if now and age > PACK_WARN_DAYS else "pass"
    out = [_check("evidence_age", "freshness", "The evidence was read recently", level, f"{age} days ago", "evidence", "Rebuild the evidence.")]
    if ref := reference_check(snap, v, today):
        out.append(ref)
    st = review.evidence_status(s, b) if v.version == b.current_version else {"updates_available": False}
    out.append(_check("source_changes", "freshness", "No source changed since the evidence was frozen",
                      "fail" if st["updates_available"] else "pass", st.get("note") or "no revision found", "evidence", "Rebuild the evidence."))
    return out


def reference_check(snap: dict, v: BriefVersion, today: date) -> dict | None:
    """Does the acute analysis still cover today? A recently ended one may be used if the implications say so."""
    d, now = v.decision, v.decision["edition"] != "retrospective"
    r = P._run(snap, "acute_fi_situation")
    cur = (r["outputs"].get("current") if r else None) or None
    if cur and next((x["tier"] for x in d["plan"] if x["product_id"] == "acute_fi_situation"), None) == R.REQUIRED:
        proj = r["outputs"].get("projected") or {}
        last = max(date.fromisoformat(x["period_end"]) for x in (cur, proj) if x)
        gone = (today - last).days
        body = next((x["body"] for x in v.sections if x["key"] == "implications"), "")
        said = gone > 0 and now and bool(ENDED.search(body))
        level = "pass" if gone <= 0 or not now else "fail" if gone > ENDED_FAIL_DAYS else "pass" if said else "warn"
        c = _check("reference_period", "freshness", "The acute analysis still applies", level,
                          f"the latest period, projection included, ends {last.isoformat()}" + (f", {gone} days ago" if gone > 0 else "")
                   + ("; the implications say so" if said else ""),
                   "decision" if level == "fail" else "implications",
                   "Rebuild the evidence once a newer analysis is loaded, or set the edition to 'Looking back at a past period'."
                   if level == "fail" else "Say in the implications when the analysis period ended (month and year) and that no analysis covers today.")
        return c | {"fix": "rebuild"} if level == "fail" else c
    return None


def text_checks(s: Session, b: Brief, v: BriefVersion) -> list[dict]:
    """The checks a change of the text can settle or upset, for trying a correction."""
    ref = reference_check(s.get(EvidencePack, v.evidence_pack_id).snapshot, v, datetime.now(UTC).date())
    return content_checks(s, b, v) + ([ref] if ref else [])


def run(s: Session, b: Brief, v: BriefVersion, today: date | None = None) -> list[dict]:
    return content_checks(s, b, v) + age_checks(s, b, v, today)


def since_clearance(s: Session, b: Brief, v: BriefVersion) -> list[dict]:
    """For a cleared brief: the content checks it fails today, because they were added or tightened after its
    clearance. The clearance stands; ageing alone is not a fault."""
    if v.decision is None or P.clearance_for(s, v) is None:
        return []
    return [c for c in content_checks(s, b, v) if c["status"] == "fail"]
