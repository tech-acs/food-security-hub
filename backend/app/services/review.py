"""Human review, versioning and publication of briefs (server-enforced state machine).

Brief states (`Brief.state`) describe the working (current) version:

    draft ──submit──▶ in_review ──all items approved──▶ approved ──publish──▶ published
      ▲                  │  ▲                              │                     │
      │        request changes │ edit reopens review        │ edit reopens        │ new version (edit/redraft)
      │                  ▼  │                              ▼                     ▼
      └──edit── changes_requested                       in_review              draft (published version stays live)

    published ──publish a correction──▶ corrected      published|corrected ──supersede──▶ superseded

Rules enforced here (never in the UI only):
- Only humans with the reviewer role (or higher) respond to review items; automated checks are stored on the
  version (`claim_check`) and can never set a review item's status.
- Review items are per stage and per section. An edit creates a new version; approvals carry forward only for
  sections whose text is unchanged, and the affected clearances are explicitly invalidated.
- Authors cannot clear their own brief unless `FSH_ALLOW_SELF_REVIEW` is set.
- Stage assignments route work to a named reviewer's queue. They are advisory: any reviewer may still respond.
  Only the brief's authors or a reviewer (or higher) may assign; the assignee must be an active reviewer (or
  higher) and, unless self-review is allowed, not an author.
- Publication requires the publisher role, an approved current version, a passing automated claim check, a
  non-restricted frozen evidence pack and no open blocking verification request. Published content is fixed:
  later changes create new versions, and a new publication marks the previous one corrected or superseded.
"""
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    AuditEvent, Brief, BriefVersion, EvidencePack, ObservationRevision, ProductRun, Publication, ReviewAssignment,
    ReviewComment, ReviewItem, User, VerificationRequest,
)
from app.models.common import ROLE_RANK, Role
from app.pipeline import object_store
from app.services import notices
from app.services.briefs import content_hash, generate_content

STAGES = ("technical", "statistical", "policy")  # fixed order; a brief uses a subset
SECTION_KEYS = ("findings", "gaps", "assumptions", "methods", "sources")
# A policy brief (a version with a `decision`) is cleared part by part in this order
POLICY_KEYS = ("decision", "summary", "findings", "changes", "implications", "recommendations", "gaps", "assumptions",
               "methods", "sources")
TRANSITIONS = {
    "draft": {"in_review"},
    "in_review": {"changes_requested", "approved", "in_review", "draft"},
    "changes_requested": {"draft", "in_review"},
    "approved": {"published", "corrected", "in_review", "draft"},
    "published": {"draft", "superseded"},
    "corrected": {"draft", "superseded"},
    "superseded": set(),
}


class WorkflowError(Exception):
    """A request that the workflow rules refuse. `status` maps to an HTTP status code."""

    def __init__(self, message: str, status: int = 409):
        super().__init__(message)
        self.status = status


def _now() -> datetime:
    return datetime.now(UTC)


def _audit(s: Session, actor: str | None, action: str, brief_id: str, **detail) -> None:
    s.add(AuditEvent(actor_id=actor, action=action, entity_type="brief", entity_id=brief_id, detail=detail))


def _transition(s: Session, b: Brief, to: str, actor: str | None, **detail) -> None:
    if to not in TRANSITIONS.get(b.state, set()):
        raise WorkflowError(f"A brief in state '{b.state}' cannot move to '{to}'")
    frm, b.state, b.updated_at = b.state, to, _now()
    _audit(s, actor, "brief.state", b.id, **{"from": frm, "to": to, **detail})


def _rank(role: str | Role) -> int:
    return ROLE_RANK[Role(role)]


def get_brief(s: Session, brief_id: str) -> Brief:
    b = s.get(Brief, brief_id)
    if b is None:
        raise WorkflowError("Brief not found", 404)
    return b


def current_version(s: Session, b: Brief, version: int | None = None) -> BriefVersion:
    return s.scalar(select(BriefVersion).where(BriefVersion.brief_id == b.id,
                                               BriefVersion.version == (version or b.current_version)))


def authors(s: Session, b: Brief) -> set[str]:
    ids = {b.created_by} | set(s.scalars(select(BriefVersion.created_by).where(BriefVersion.brief_id == b.id)))
    return {i for i in ids if i}


def items_for(s: Session, b: Brief, version: int | None = None) -> list[ReviewItem]:
    v = version or b.current_version
    rows = s.scalars(select(ReviewItem).where(ReviewItem.brief_id == b.id, ReviewItem.brief_version == v)).all()
    return sorted(rows, key=lambda i: (STAGES.index(i.stage), POLICY_KEYS.index(i.target)
                                       if i.target in POLICY_KEYS else 99))


def _parts(v: BriefVersion) -> dict:
    """Everything a reviewer clears separately, by key: the sections and, in a policy brief, the framing and advice."""
    out = {sec["key"]: sec["body"] for sec in v.sections}
    return out if v.decision is None else out | {"decision": v.decision, "recommendations": v.recommendations or []}


# ------------------------------------------------------------------ review items
def _create_items(s: Session, b: Brief, v: BriefVersion) -> list[ReviewItem]:
    """Items for every configured stage x section of version v; carry approvals for unchanged sections.

    The reference is the most recent earlier version that was actually reviewed (it may be older than the parent
    when intermediate drafts were never submitted); sections are compared with that version's text."""
    ref_version = s.scalar(select(ReviewItem.brief_version).where(
        ReviewItem.brief_id == b.id, ReviewItem.brief_version < v.version).order_by(ReviewItem.brief_version.desc()).limit(1))
    prev_items = {(i.stage, i.target): i for i in items_for(s, b, ref_version)} if ref_version else {}
    changed = set(v.changed_sections or [])
    if ref_version and ref_version != v.parent_version:
        ref = current_version(s, b, ref_version)
        old = _parts(ref)
        changed = {k for k, x in _parts(v).items() if old.get(k) != x}
        if ref.evidence_pack_id != v.evidence_pack_id:
            changed.add("findings")
    out = []
    for stage in b.review_stages:
        for key in (SECTION_KEYS if v.decision is None else [k for k in POLICY_KEYS if k in _parts(v)]):
            prev = prev_items.get((stage, key))
            item = ReviewItem(brief_id=b.id, brief_version=v.version, content_hash=v.content_hash, stage=stage,
                              target=key, status="pending")
            if prev is not None and key in changed and prev.status in ("approved", "pending", "changes_requested"):
                prev.status = "invalidated"  # the reviewed content changed: clearance no longer applies
            elif prev is not None and prev.status == "approved" and key not in changed:
                item.status, item.reviewer_id, item.responded_at = "approved", prev.reviewer_id, prev.responded_at
                item.carried_forward_from = prev.id
            s.add(item)
            out.append(item)
    s.flush()
    return out


def submit_for_review(s: Session, brief_id: str, actor: str, stages: list[str] | None = None) -> Brief:
    b = get_brief(s, brief_id)
    if b.state not in ("draft", "changes_requested"):
        raise WorkflowError(f"Only a draft can be submitted for review (state is '{b.state}')")
    if stages:
        bad = [x for x in stages if x not in STAGES]
        if bad:
            raise WorkflowError(f"Unknown review stage(s): {bad}", 422)
        b.review_stages = [x for x in STAGES if x in stages]
        for a in s.scalars(select(ReviewAssignment).where(ReviewAssignment.brief_id == b.id,
                                                          ReviewAssignment.stage.not_in(b.review_stages))):
            s.delete(a)  # a stage dropped from the review takes its assignment with it
    v = current_version(s, b)
    if not (v.claim_check or {}).get("passed"):
        raise WorkflowError("The automated claim check must pass before human review; fix the reported problems first")
    if v.decision is not None:
        from app.services import policy_brief
        problems = policy_brief.submission_problems(s, b, v)
        if problems:
            raise WorkflowError("Not ready for review: " + "; ".join(problems))
    if any(i.status != "invalidated" for i in items_for(s, b)):
        for i in items_for(s, b):  # resubmission of the same version after requested changes: reset those items
            if i.status == "changes_requested":
                i.status, i.reviewer_id, i.responded_at = "pending", None, None
    else:
        _create_items(s, b, v)
    _transition(s, b, "in_review", actor, version=v.version, stages=b.review_stages)
    _maybe_approve(s, b, actor)
    return b


ASSIGNABLE_STATES = ("draft", "in_review", "changes_requested")


def assignments(s: Session, b: Brief) -> dict[str, str]:
    """stage -> reviewer user id."""
    return {a.stage: a.reviewer_id for a in s.scalars(select(ReviewAssignment).where(ReviewAssignment.brief_id == b.id))}


def assign(s: Session, brief_id: str, *, actor: str, actor_role: str, stage: str, reviewer_id: str | None) -> Brief:
    """Assign (or, with reviewer_id None, unassign) the reviewer expected to clear one stage of a brief."""
    b = get_brief(s, brief_id)
    if stage not in STAGES:
        raise WorkflowError(f"Unknown review stage '{stage}'", 422)
    if stage not in (b.review_stages or []):
        raise WorkflowError(f"This brief has no '{stage}' review stage", 422)
    if b.state not in ASSIGNABLE_STATES:
        raise WorkflowError(f"Reviewers cannot be assigned to a brief in state '{b.state}'")
    brief_authors = authors(s, b)
    if actor not in brief_authors and _rank(actor_role) < _rank(Role.reviewer):
        raise WorkflowError("Only the brief's authors or a reviewer can assign reviewers", 403)
    if reviewer_id:
        u = s.get(User, reviewer_id)
        if u is None or not u.is_active or _rank(u.role) < _rank(Role.reviewer):
            raise WorkflowError("The assignee must be an active user with the reviewer role or higher", 422)
        if u.id in brief_authors and not get_settings().allow_self_review:
            raise WorkflowError("An author of the brief cannot be assigned to review it", 422)
    row = s.scalar(select(ReviewAssignment).where(ReviewAssignment.brief_id == b.id, ReviewAssignment.stage == stage))
    previous = row.reviewer_id if row else None
    if previous == reviewer_id:
        return b
    if row and not reviewer_id:
        s.delete(row)
    elif row:
        row.reviewer_id, row.assigned_by, row.assigned_at = reviewer_id, actor, _now()
    else:
        s.add(ReviewAssignment(brief_id=b.id, stage=stage, reviewer_id=reviewer_id, assigned_by=actor))
    _audit(s, actor, "brief.assignment", b.id, stage=stage, **{"from": previous, "to": reviewer_id})
    return b


def _maybe_approve(s: Session, b: Brief, actor: str | None) -> None:
    items = [i for i in items_for(s, b) if i.status != "invalidated"]
    if items and all(i.status == "approved" for i in items) and b.state == "in_review":
        v = current_version(s, b)
        if v.decision is not None:  # approving the text is not authorizing its release
            from app.services import policy_brief
            if policy_brief.clearance_for(s, v) is None:
                return
        _transition(s, b, "approved", actor, version=b.current_version, note="all human review items approved")


def respond(s: Session, item_id: str, *, actor: str, actor_role: str, decision: str, comment: str | None) -> ReviewItem:
    item = s.get(ReviewItem, item_id)
    if item is None:
        raise WorkflowError("Review item not found", 404)
    if _rank(actor_role) < _rank(Role.reviewer):
        raise WorkflowError("Requires role 'reviewer' or higher", 403)
    b = get_brief(s, item.brief_id)
    if item.brief_version != b.current_version or item.status == "invalidated":
        raise WorkflowError("This review item belongs to an earlier version; review the current version")
    if b.state != "in_review":
        raise WorkflowError(f"The brief is not in review (state is '{b.state}')")
    if actor in authors(s, b) and not get_settings().allow_self_review:
        raise WorkflowError("Authors cannot clear their own brief", 403)
    earlier = [i for i in items_for(s, b) if STAGES.index(i.stage) < STAGES.index(item.stage)
               and i.status != "invalidated"]
    if any(i.status != "approved" for i in earlier):
        raise WorkflowError(f"Earlier review stages must be approved before the '{item.stage}' stage")
    v = current_version(s, b)
    if item.content_hash != v.content_hash:
        raise WorkflowError("The content changed after this item was created")
    if decision not in ("approve", "request_changes"):
        raise WorkflowError("decision must be 'approve' or 'request_changes'", 422)
    if decision == "request_changes" and not (comment or "").strip():
        raise WorkflowError("A comment is required when requesting changes", 422)
    item.status = "approved" if decision == "approve" else "changes_requested"
    item.reviewer_id, item.responded_at, item.carried_forward_from = actor, _now(), None
    if comment:
        s.add(ReviewComment(review_item_id=item.id, author_id=actor, body=comment.strip()))
    _audit(s, actor, f"review.{decision}", b.id, item=item.id, stage=item.stage, target=item.target,
           version=item.brief_version)
    s.flush()
    if decision == "request_changes":
        _transition(s, b, "changes_requested", actor, item=item.id)
    else:
        _maybe_approve(s, b, actor)
    return item


def add_comment(s: Session, item_id: str, actor: str, body: str) -> ReviewComment:
    item = s.get(ReviewItem, item_id)
    if item is None:
        raise WorkflowError("Review item not found", 404)
    if not body.strip():
        raise WorkflowError("Empty comment", 422)
    c = ReviewComment(review_item_id=item.id, author_id=actor, body=body.strip())
    s.add(c)
    _audit(s, actor, "review.comment", item.brief_id, item=item.id)
    s.flush()
    return c


# ------------------------------------------------------------------ new versions
def _new_version(s: Session, b: Brief, actor: str, *, pack: EvidencePack, sections: list, claims: list,
                 assumptions: list, generation: dict, edit_kind: str, note: str | None, decision: dict | None = None,
                 recommendations: list | None = None) -> BriefVersion:
    if b.state == "superseded":
        raise WorkflowError("A superseded brief cannot be changed; create a new brief")
    from app.services.policy_brief import full_check
    prev = current_version(s, b)
    if decision is None:  # an edit that does not concern them keeps the decision and the recommendations
        decision, recommendations = prev.decision, prev.recommendations
    old = _parts(prev)
    changed = [sec["key"] for sec in sections if old.get(sec["key"]) != sec["body"]]
    if decision is not None:
        changed += [k for k, x in (("decision", decision), ("recommendations", recommendations or [])) if old.get(k) != x]
    if prev.evidence_pack_id != pack.id:
        changed = sorted(set(changed) | {"findings"})  # different evidence always needs fresh findings review
    if not changed and claims == prev.claims and assumptions == prev.assumptions:
        raise WorkflowError("No change from the current version", 422)
    v = BriefVersion(brief_id=b.id, version=b.current_version + 1, evidence_pack_id=pack.id, sections=sections,
                     claims=claims, assumptions=assumptions, figures=prev.figures, generation=generation,
                     content_hash=content_hash(sections, claims, assumptions, pack.snapshot_hash, decision, recommendations),
                     claim_check=full_check(sections, claims, pack.snapshot, decision, recommendations),
                     decision=decision, recommendations=recommendations, created_by=actor,
                     edit_kind=edit_kind, parent_version=prev.version, changed_sections=changed, note=note)
    s.add(v)
    b.current_version, b.updated_at = v.version, _now()
    s.flush()
    _audit(s, actor, f"brief.{edit_kind}", b.id, version=v.version, changed_sections=changed,
           check_passed=v.claim_check["passed"])
    reviewing = b.state in ("in_review", "approved")
    if reviewing and decision is not None:  # the sign-off is void: back to the author, approvals carried on resubmission
        _transition(s, b, "draft", actor, version=v.version, reason="edited after sign-off")
    elif reviewing:
        _create_items(s, b, v)  # reopen: invalidates changed clearances, carries the rest
        _transition(s, b, "in_review", actor, version=v.version, reopened_by=edit_kind)
        if not v.claim_check["passed"]:
            _transition(s, b, "draft", actor, reason="automated claim check failed after edit")
        else:
            _maybe_approve(s, b, actor)
    elif b.state in ("published", "corrected", "changes_requested"):
        _transition(s, b, "draft", actor, version=v.version)
    return v


def edit_sections(s: Session, brief_id: str, actor: str, edits: dict[str, str], note: str | None) -> BriefVersion:
    b = get_brief(s, brief_id)
    prev = current_version(s, b)
    unknown = set(edits) - {sec["key"] for sec in prev.sections}
    if unknown:
        raise WorkflowError(f"Unknown section(s): {sorted(unknown)}", 422)
    if prev.decision is not None:
        from app.services.policy_brief import SYSTEM_SECTIONS
        if set(edits) & set(SYSTEM_SECTIONS):
            raise WorkflowError("The comparison with the previous brief is written from the frozen evidence and cannot be edited", 422)
    sections = [dict(sec, body=edits.get(sec["key"], sec["body"])) for sec in prev.sections]
    pack = s.get(EvidencePack, prev.evidence_pack_id)
    gen = {**(prev.generation or {}), "manual_edit": {"by": actor, "at": _now().isoformat(), "sections": sorted(edits)}}
    return _new_version(s, b, actor, pack=pack, sections=sections, claims=prev.claims, assumptions=prev.assumptions,
                        generation=gen, edit_kind="manual_edit", note=note)


def redraft(s: Session, brief_id: str, actor: str, pack_id: str, note: str | None, decision: dict | None = None) -> BriefVersion:
    b = get_brief(s, brief_id)
    pack = s.get(EvidencePack, pack_id)
    if pack is None:
        raise WorkflowError("Evidence pack not found", 404)
    prev = current_version(s, b)
    decision = decision or prev.decision
    if decision is not None:  # the author's own text stays; its citations follow the figures to the new pack
        from app.services.policy_brief import carry_judgment
        c = generate_content(b.workflow, pack, decision)
        body, recs, lost = carry_judgment(prev, s.get(EvidencePack, prev.evidence_pack_id).snapshot, c["claims"], pack.snapshot)
        c = generate_content(b.workflow, pack, decision, body, recs)
        if lost:
            note = f"{note or 'Redrafted'}. Citations with no counterpart in the new evidence: {', '.join(lost)}"
        return _new_version(s, b, actor, pack=pack, sections=c["sections"], claims=c["claims"], assumptions=c["assumptions"],
                            generation=c["generation"], edit_kind="redraft", note=note, decision=decision, recommendations=recs)
    c = generate_content(b.workflow, pack)
    return _new_version(s, b, actor, pack=pack, sections=c["sections"], claims=c["claims"],
                        assumptions=c["assumptions"], generation=c["generation"], edit_kind="redraft", note=note)


# ------------------------------------------------------------------ evidence freshness after publication
def evidence_status(s: Session, b: Brief) -> dict:
    """Whether any product run in the current version's pack was invalidated by a later source revision."""
    v = current_version(s, b)
    pack = s.get(EvidencePack, v.evidence_pack_id)
    stale = [r.id for r in s.scalars(select(ProductRun).where(ProductRun.id.in_(pack.product_run_ids)))
             if r.status == "stale"]
    # FEWS NET's assessment is frozen beside the runs, so a revision of it marks no run stale
    fews = [i["observation_id"] for i in (pack.snapshot.get("fews_net") or {}).get("inputs") or []]
    if fews and s.scalar(select(ObservationRevision.id).where(ObservationRevision.observation_id.in_(fews),
                                                              ObservationRevision.detected_at > pack.frozen_at).limit(1)):
        stale = [*stale, "fews_net"]
    moved = notices.changed_since(s, pack.snapshot.get("source_notices") or [])
    changed = moved["withdrawn"] + moved["loaded"]
    if changed and not stale:
        return {"updates_available": True, "stale_runs": [], "changed_notices": changed,
                "note": "A source notice cited in this brief was withdrawn or edited, or its release is now loaded as data. "
                        "Published content is unchanged; re-run the products, freeze a new pack and redraft to prepare a "
                        "new version."}
    return {"updates_available": bool(stale), "stale_runs": stale, "changed_notices": changed,
            "note": ("A source revision affected evidence in this brief. Published content is unchanged; re-run "
                     "the products, freeze a new pack and redraft to prepare a new version.") if stale else None}


# ------------------------------------------------------------------ publication
def publication_blockers(s: Session, b: Brief) -> list[str]:
    v = current_version(s, b)
    pack = s.get(EvidencePack, v.evidence_pack_id)
    out = []
    if b.state != "approved":
        out.append(f"brief state is '{b.state}', not 'approved'")
    items = [i for i in items_for(s, b) if i.status != "invalidated"]
    if not items or any(i.status != "approved" for i in items):
        out.append("not every human review item for the current version is approved")
    if any(i.content_hash != v.content_hash for i in items):
        out.append("review items do not match the current content")
    if not (v.claim_check or {}).get("passed"):
        out.append("automated claim check has not passed")
    if pack is None or pack.status != "frozen":
        out.append("evidence pack is not frozen")
    elif pack.restricted:
        out.append("evidence pack contains restricted data and cannot be published")
    gone = notices.changed_since(s, pack.snapshot.get("source_notices") or [])["withdrawn"] if pack else []
    if gone:
        out.append(f"a cited source notice is no longer approved as frozen ({', '.join(gone)}); freeze a new pack and redraft")
    open_vr = s.scalars(select(VerificationRequest).where(
        VerificationRequest.brief_id == b.id, VerificationRequest.blocking.is_(True),
        VerificationRequest.status.in_(("open", "disputed")))).all()
    if open_vr:
        out.append(f"{len(open_vr)} blocking verification request(s) are open or disputed")
    if v.decision is not None and b.published_version != b.current_version:
        from app.services import brief_checks, policy_brief
        if policy_brief.clearance_for(s, v) is None:
            out.append("a reviewer has not authorized the release of this version")
        out += [f"check failed: {c['title']}" for c in brief_checks.run(s, b, v) if c["status"] == "fail"]
    if b.published_version == b.current_version:
        out.append("this version is already published")
    return out


def publish(s: Session, brief_id: str, *, actor: str, actor_role: str, kind: str | None = None,
            note: str | None = None) -> Publication:
    from app.services import exports
    if _rank(actor_role) < _rank(Role.publisher):
        raise WorkflowError("Requires role 'publisher' or higher", 403)
    b = get_brief(s, brief_id)
    blockers = publication_blockers(s, b)
    if blockers:
        raise WorkflowError("Publication refused: " + "; ".join(blockers))
    previous = s.scalar(select(Publication).where(Publication.brief_id == b.id, Publication.status == "current"))
    if previous is None:
        kind = "original"
    else:
        kind = kind or "update"
        if kind not in ("correction", "update"):
            raise WorkflowError("A later publication must be a 'correction' or an 'update'", 422)
        if kind == "correction" and not (note or "").strip():
            raise WorkflowError("A correction notice is required", 422)
    v = current_version(s, b)
    pub = Publication(brief_id=b.id, brief_version=v.version, evidence_pack_id=v.evidence_pack_id,
                      content_hash=v.content_hash, published_by=actor, kind=kind, status="current",
                      supersedes_id=previous.id if previous else None, note=note)
    s.add(pub)
    s.flush()
    doc = exports.build_document(s, b, v, publication=pub, audience_scope="public")
    artifacts = {}
    for fmt, (data, suffix, _mime) in exports.render_all(doc).items():  # a policy brief adds its shorter editions
        key, digest = object_store.put_immutable(f"publications/{b.id}/v{v.version}", data, suffix)
        artifacts[fmt] = {"key": key, "sha256": digest, "bytes": len(data)}
    pub.artifacts = artifacts
    if previous is not None:
        previous.status = "corrected" if kind == "correction" else "superseded"
    b.published_version = v.version
    _transition(s, b, "corrected" if kind == "correction" else "published", actor, version=v.version,
                publication=pub.id, kind=kind)
    s.flush()
    return pub


def supersede(s: Session, brief_id: str, *, actor: str, actor_role: str, by_brief_id: str, note: str) -> Brief:
    if _rank(actor_role) < _rank(Role.publisher):
        raise WorkflowError("Requires role 'publisher' or higher", 403)
    b, newer = get_brief(s, brief_id), get_brief(s, by_brief_id)
    if newer.published_version is None or newer.id == b.id:
        raise WorkflowError("The superseding brief must be a different, published brief")
    if b.published_version is None:
        raise WorkflowError("Only a published brief can be superseded")
    _transition(s, b, "superseded", actor, by=newer.id, note=note)
    b.superseded_by_id = newer.id
    for p in s.scalars(select(Publication).where(Publication.brief_id == b.id, Publication.status == "current")):
        p.status = "superseded"
    return b
