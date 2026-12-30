"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { apiGet, apiRequest, type ApiResult } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { statusLabel } from "@/lib/i18n";
import { DecisionBody, RecommendationList } from "@/components/policy/parts";
import { REVIEW_STAGES, SECTION_KEYS, roleAtLeast } from "@/lib/roles";
import type { Brief, BriefReview, ReviewItem, ReviewQueueEntry } from "@/lib/types";
import { useAuth, useI18n } from "../Providers";
import { StatusChip } from "../StatusChip";
import { EmptyState, ErrorState, LoadingState } from "../States";
import { BriefBody } from "../briefs/BriefBody";
import { DisabledReason, OutcomeBox, RoleCallout, SignInCallout, type Outcome } from "../m5common";
import { StageAssignment, useReviewers } from "./assignees";

type Detail = { key: string; brief: ApiResult<Brief>; review: ApiResult<BriefReview> };
type QueueView = "all" | "me" | "unassigned";
const VIEWS: QueueView[] = ["me", "unassigned", "all"];

const hasOpenStage = (q: ReviewQueueEntry) => q.review_stages.some((s) => !q.assignments.some((a) => a.stage === s));

/** Reviewer queue (GET /review/queue) and the per-item review of one brief (?brief=ID). */
export function ReviewWorkspace() {
  const { locale, t } = useI18n();
  const { auth } = useAuth();
  const router = useRouter();
  const pathname = usePathname() ?? "/review";
  const search = useSearchParams();
  const selectedParam = search.get("brief");
  const token = auth?.token;
  const reviewer = roleAtLeast(auth?.user.role, "reviewer");
  const [tick, setTick] = useState(0);
  const [queue, setQueue] = useState<{ key: string; res: ApiResult<ReviewQueueEntry[]> } | null>(null);
  const [detail, setDetail] = useState<Detail | null>(null);
  const [announce, setAnnounce] = useState<Outcome | null>(null);

  const queueKey = `${token}|${tick}`;
  useEffect(() => {
    if (!token || !reviewer) return;
    let cancelled = false;
    apiGet<ReviewQueueEntry[]>("/api/v1/review/queue", undefined, token).then((res) => {
      if (!cancelled) setQueue({ key: queueKey, res });
    });
    return () => {
      cancelled = true;
    };
  }, [token, reviewer, queueKey]);

  const allRows = queue?.res.ok ? queue.res.data : [];
  const counts: Record<QueueView, number> = {
    all: allRows.length,
    me: allRows.filter((q) => q.assigned_to_me.length > 0).length,
    unassigned: allRows.filter(hasOpenStage).length,
  };
  // Without an explicit choice, open on "assigned to me" whenever something is assigned to the caller.
  const viewParam = search.get("queue");
  const view: QueueView = VIEWS.includes(viewParam as QueueView) ? (viewParam as QueueView) : counts.me > 0 ? "me" : "all";
  const queueRows = view === "me" ? allRows.filter((q) => q.assigned_to_me.length > 0) : view === "unassigned" ? allRows.filter(hasOpenStage) : allRows;
  const selected = selectedParam ?? (queueRows[0]?.brief_id || null);
  const detailKey = `${token}|${selected}|${tick}`;

  useEffect(() => {
    if (!token || !selected) return;
    let cancelled = false;
    Promise.all([
      apiGet<Brief>(`/api/v1/briefs/${encodeURIComponent(selected)}`, undefined, token),
      apiGet<BriefReview>(`/api/v1/briefs/${encodeURIComponent(selected)}/review`, undefined, token),
    ]).then(([brief, review]) => {
      if (!cancelled) setDetail({ key: detailKey, brief, review });
    });
    return () => {
      cancelled = true;
    };
  }, [token, selected, detailKey]);

  if (!auth) return <SignInCallout next="/review" body={t("rv.signin")} />;
  if (!roleAtLeast(auth.user.role, "analyst")) return <RoleCallout body={t("rv.needsReviewer")} />;

  const changed = (o: Outcome) => {
    setAnnounce(o);
    setTick((n) => n + 1);
    router.refresh();
  };
  const select = (id: string) => {
    const p = new URLSearchParams(search.toString());
    p.set("brief", id);
    router.replace(`${pathname}?${p.toString()}`, { scroll: false });
  };
  const setView = (v: QueueView) => {
    const p = new URLSearchParams(search.toString());
    p.set("queue", v);
    p.delete("brief");
    router.replace(`${pathname}?${p.toString()}`, { scroll: false });
  };
  const viewLabel = { all: t("rv.filterAll"), me: t("rv.filterMine"), unassigned: t("rv.filterUnassigned") };

  return (
    <>
      <div className="callout callout--info">
        <span className="callout__icon" aria-hidden="true">
          ○
        </span>
        <div>
          <p className="callout__title">{t("rv.humanOnly")}</p>
          <p className="small">{t("rv.humanOnlyBody")}</p>
        </div>
      </div>

      <section>
        <h2 id="rq-h">{t("rv.queue")}</h2>
        {reviewer && queue?.res.ok ? (
          <div className="seg" role="group" aria-label={t("rv.queue")}>
            {VIEWS.map((v) => (
              <button key={v} type="button" className="seg__btn" aria-pressed={view === v} onClick={() => setView(v)}>
                {viewLabel[v]} <span className="seg__count">{counts[v]}</span>
              </button>
            ))}
          </div>
        ) : null}
        {!reviewer ? (
          <RoleCallout body={`${t("rv.needsReviewer")} (${t("auth.role")}: ${auth.user.role})`} />
        ) : !queue ? (
          <LoadingState label={t("state.loading")} />
        ) : !queue.res.ok ? (
          <ErrorState t={t} status={queue.res.status} message={queue.res.message} />
        ) : queueRows.length === 0 ? (
          <EmptyState>{view === "me" ? t("rv.queueMineEmpty") : view === "unassigned" ? t("rv.queueUnassignedEmpty") : t("rv.queueEmpty")}</EmptyState>
        ) : (
          <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="rq-h">
            <table className="data" aria-labelledby="rq-h">
              <thead>
                <tr>
                  <th scope="col">{t("wb.briefTitle")}</th>
                  <th scope="col">{t("review.workflow")}</th>
                  <th scope="col" className="num">
                    {t("brief.version")}
                  </th>
                  <th scope="col">{t("rv.progress")}</th>
                  <th scope="col">{t("rv.assigned")}</th>
                  <th scope="col">{t("rv.youCan")}</th>
                  <th scope="col">
                    <span className="visually-hidden">{t("common.open")}</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {queueRows.map((q) => (
                  <tr key={q.brief_id} aria-current={q.brief_id === selected ? "true" : undefined} className={q.brief_id === selected ? "row--selected" : undefined}>
                    <th scope="row">
                      <Link href={`/briefs/${q.brief_id}`}>{q.title}</Link>
                      <div className="small muted">{fmtDateTime(q.updated_at, locale)}</div>
                    </th>
                    <td>
                      <code>{q.workflow}</code>
                    </td>
                    <td className="num">v{q.version}</td>
                    <td className="nowrap">
                      {q.approved}/{q.total} {t("rv.approved")} · {q.pending} {t("rv.pending")}
                      {q.my_pending ? (
                        <div className="small">
                          <strong>{q.my_pending}</strong> {t("rv.forYou")}
                        </div>
                      ) : null}
                    </td>
                    <td>
                      <ul className="assign-list">
                        {q.review_stages.map((s) => {
                          const a = q.assignments.find((x) => x.stage === s);
                          const mine = a?.reviewer_id === auth.user.id;
                          return (
                            <li key={s} className="small">
                              {t(`stage.${s}` as "stage.technical")}:{" "}
                              {a ? mine ? <strong>{t("rv.you")}</strong> : a.reviewer_name ?? a.reviewer_id : <span className="muted">{t("rv.nobody")}</span>}
                            </li>
                          );
                        })}
                      </ul>
                    </td>
                    <td>
                      {q.can_review ? (
                        <StatusChip kind="check" value="passed" locale={locale} label={t("rv.canReview")} />
                      ) : (
                        <StatusChip kind="check" value="failed" locale={locale} label={t("rv.authorBlocked")} />
                      )}
                    </td>
                    <td>
                      <button type="button" className="btn btn--secondary btn--small" onClick={() => select(q.brief_id)} aria-pressed={q.brief_id === selected}>
                        {t("rv.openReview")}
                        <span className="visually-hidden">: {q.title}</span>
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <OutcomeBox outcome={announce} />

      {selected ? (
        !detail || detail.key.split("|")[1] !== selected ? (
          <LoadingState label={t("state.loading")} />
        ) : (
          <ReviewDetail detail={detail} canRespondRole={reviewer} token={auth.token} selfId={auth.user.id} onChanged={changed} />
        )
      ) : null}
    </>
  );
}

/** The section-by-section review of one brief, for use inside its own page. */
export function BriefReviewPanel({ briefId, onChanged }: { briefId: string; onChanged: (message: string) => void }) {
  const { t } = useI18n();
  const { auth } = useAuth();
  const token = auth?.token;
  const [tick, setTick] = useState(0);
  const [detail, setDetail] = useState<Detail | null>(null);
  useEffect(() => {
    if (!token) return;
    let live = true;
    void Promise.all([
      apiGet<Brief>(`/api/v1/briefs/${encodeURIComponent(briefId)}`, undefined, token),
      apiGet<BriefReview>(`/api/v1/briefs/${encodeURIComponent(briefId)}/review`, undefined, token),
    ]).then(([brief, review]) => {
      if (live) setDetail({ key: briefId, brief, review });
    });
    return () => {
      live = false;
    };
  }, [briefId, token, tick]);
  if (!auth || !token) return null;
  if (!detail) return <LoadingState label={t("state.loading")} />;
  return (
    <ReviewDetail
      detail={detail}
      canRespondRole={roleAtLeast(auth.user.role, "reviewer")}
      token={token}
      selfId={auth.user.id}
      embedded
      onChanged={(o) => {
        setTick((n) => n + 1);
        onChanged(o.message);
      }}
    />
  );
}

function ReviewDetail({
  detail,
  canRespondRole,
  token,
  selfId,
  onChanged,
  embedded = false,
}: {
  detail: Detail;
  canRespondRole: boolean;
  token: string;
  selfId: string;
  onChanged: (o: Outcome) => void;
  /** On the brief's own page: no title, and no pointer to the checklist that follows. */
  embedded?: boolean;
}) {
  const { locale, t } = useI18n();
  const canAssign = detail.review.ok && detail.review.data.can_assign;
  const reviewers = useReviewers(token, canAssign);
  if (!detail.brief.ok) return <ErrorState t={t} status={detail.brief.status} message={detail.brief.message} />;
  if (!detail.review.ok) return <ErrorState t={t} status={detail.review.status} message={detail.review.message} />;
  const b = detail.brief.data;
  const r = detail.review.data;
  const claims = new Map(b.claims.map((c) => [c.id, c]));
  const items = r.items.filter((i) => i.current && i.status !== "invalidated");
  const invalidated = r.items.filter((i) => i.status === "invalidated").length;
  const sections = new Map(b.sections.map((s) => [s.key, s]));
  const authorBlocked = r.is_author && !r.self_review_allowed;
  const notInReview = r.state !== "in_review";
  const Wrap = embedded ? "div" : "section"; // on the brief page the step around it is already the landmark
  const stages = REVIEW_STAGES.filter((s) => r.review_stages.includes(s) || items.some((i) => i.stage === s));

  return (
    <Wrap className={embedded ? "review-detail" : "card review-detail"} aria-labelledby={embedded ? undefined : "rd-h"}>
      {embedded ? null : (
        <h2 id="rd-h" style={{ marginTop: 0 }}>
          <Link href={`/briefs/${b.id}`}>{b.title}</Link>
        </h2>
      )}
      <p className="chip-row" style={{ alignItems: "center" }}>
        <StatusChip kind="brief" value={r.state} locale={locale} prefix={t("brief.state")} />
        <span className="tag">
          {t("brief.version")} {r.current_version}
        </span>
        <span className="small muted">
          {items.filter((i) => i.status === "approved").length}/{items.length} {t("rv.approved")}
          {invalidated ? ` · ${invalidated} ${t("rv.invalidated")}` : ""}
        </span>
      </p>

      {b.decision && !embedded ? (
        <p>
          {t("pb.r.after")} <Link href={`/briefs/${b.id}#pb-review`}>{t("pb.r.checklist")}</Link>
        </p>
      ) : null}
      {!canRespondRole ? <DisabledReason id="rd-role">{t("rv.needsReviewer")}</DisabledReason> : null}
      {authorBlocked ? <DisabledReason id="rd-author">{t("rv.authorExplain")}</DisabledReason> : null}
      {notInReview ? (
        <DisabledReason id="rd-state">
          {t("rv.notInReview")} ({statusLabel(locale, r.state)})
        </DisabledReason>
      ) : null}
      {r.publication_blockers.length ? (
        <details className="disclosure">
          <summary className="small">
            {t("pub.blockers")} ({r.publication_blockers.length})
          </summary>
          <ul className="small">
            {r.publication_blockers.map((x, i) => (
              <li key={i}>{x}</li>
            ))}
          </ul>
        </details>
      ) : null}

      {items.length === 0 ? <EmptyState>{t("rv.noItems")}</EmptyState> : null}
      {r.can_assign ? <p className="small muted">{t("rv.assignHint")}</p> : null}

      {stages.map((stage) => {
        const earlier = items.filter((i) => REVIEW_STAGES.indexOf(i.stage as (typeof REVIEW_STAGES)[number]) < REVIEW_STAGES.indexOf(stage));
        const earlierOpen = earlier.some((i) => i.status !== "approved");
        const stageItems = items.filter((i) => i.stage === stage);
        const assignment = r.assignments.find((a) => a.stage === stage);
        if (!stageItems.length && !r.can_assign && !assignment) return null;
        return (
          <section key={stage} className="review-stage" aria-labelledby={`st-${stage}`}>
            <h3 id={`st-${stage}`}>
              {t("rv.stage")}: {t(`stage.${stage}`)}{" "}
              {stageItems.length ? (
                <span className="small muted">
                  ({stageItems.filter((i) => i.status === "approved").length}/{stageItems.length} {t("rv.approved")})
                </span>
              ) : null}
            </h3>
            <StageAssignment
              briefId={b.id}
              stage={stage}
              current={assignment}
              reviewers={reviewers}
              selfId={selfId}
              canAssign={r.can_assign}
              token={token}
              onChanged={onChanged}
            />
            {earlierOpen ? <DisabledReason id={`st-${stage}-why`}>{t("rv.earlierFirst")}</DisabledReason> : null}
            {SECTION_KEYS.map((key) => {
              const item = stageItems.find((i) => i.target === key);
              if (!item) return null;
              const sec = sections.get(key);
              const heading = key === "decision" ? t("pb.s.decision") : key === "recommendations" ? t("pb.j.recs") : (sec?.heading ?? key);
              const reasons = [
                !canRespondRole ? "rd-role" : null,
                authorBlocked ? "rd-author" : null,
                notInReview ? "rd-state" : null,
                earlierOpen ? `st-${stage}-why` : null,
              ].filter((x): x is string => !!x);
              return (
                <div key={item.id} className="review-row">
                  <div className="review-row__text">
                    <h4>{heading}</h4>
                    <div className="section-text" tabIndex={0} role="group" aria-label={heading}>
                      {sec ? <BriefBody text={sec.body} claims={claims} locale={locale} linkClaims={false} /> : null}
                      {key === "decision" && b.decision ? <DecisionBody d={b.decision} claims={claims} t={t} locale={locale} linkClaims={false} /> : null}
                      {key === "recommendations" && b.decision ? <RecommendationList recs={b.recommendations ?? []} claims={claims} t={t} locale={locale} linkClaims={false} /> : null}
                    </div>
                  </div>
                  <ItemCard item={item} token={token} disabledBy={reasons} onChanged={onChanged} />
                </div>
              );
            })}
          </section>
        );
      })}
    </Wrap>
  );
}

function ItemCard({
  item,
  token,
  disabledBy,
  onChanged,
}: {
  item: ReviewItem;
  token: string;
  disabledBy: string[];
  onChanged: (o: Outcome) => void;
}) {
  const { locale, t } = useI18n();
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const disabled = disabledBy.length > 0;
  const cid = `c-${item.id.slice(0, 10)}`;

  async function respond(decision: "approve" | "request_changes") {
    if (decision === "request_changes" && !comment.trim()) {
      setOutcome({ ok: false, status: 422, message: t("rv.commentRequired") });
      return;
    }
    setBusy(true);
    setOutcome(null);
    const res = await apiRequest<{ status: string; brief_state: string }>(`/api/v1/review-items/${encodeURIComponent(item.id)}/respond`, {
      method: "POST",
      token,
      body: { decision, comment: comment.trim() || null },
    });
    setBusy(false);
    if (!res.ok) return setOutcome({ ok: false, status: res.status, message: res.message });
    setComment("");
    onChanged({
      ok: true,
      message: `${t(`stage.${item.stage}` as "stage.technical")} · ${item.target}: ${statusLabel(locale, res.data.status)}. ${t("brief.state")}: ${statusLabel(locale, res.data.brief_state)}`,
    });
  }

  async function addComment() {
    if (!comment.trim()) {
      setOutcome({ ok: false, status: 422, message: t("rv.commentEmpty") });
      return;
    }
    setBusy(true);
    setOutcome(null);
    const res = await apiRequest<{ id: string }>(`/api/v1/review-items/${encodeURIComponent(item.id)}/comments`, {
      method: "POST",
      token,
      body: { body: comment.trim() },
    });
    setBusy(false);
    if (!res.ok) return setOutcome({ ok: false, status: res.status, message: res.message });
    setComment("");
    onChanged({ ok: true, message: `${t("rv.commentAdded")} (${item.target})` });
  }

  return (
    <div className="review-item">
      <p className="chip-row" style={{ alignItems: "center" }}>
        <StatusChip kind="review" value={item.status} locale={locale} prefix={t("common.status")} />
        {item.carried_forward_from ? <span className="tag tag--carried">{t("rv.carried")}</span> : null}
      </p>
      {item.carried_forward_from ? <p className="small muted">{t("rv.carriedExplain")}</p> : null}
      {item.reviewer ? (
        <p className="small">
          {t("rv.by")} <strong>{item.reviewer}</strong> · {fmtDateTime(item.responded_at, locale)}
        </p>
      ) : null}
      {item.comments.length ? (
        <ol className="comment-thread" aria-label={t("rv.thread")}>
          {item.comments.map((c) => (
            <li key={c.id}>
              <p className="small muted">
                <strong>{c.author}</strong> · {fmtDateTime(c.created_at, locale)}
              </p>
              <p className="comment-body">{c.body}</p>
            </li>
          ))}
        </ol>
      ) : (
        <p className="small muted">{t("rv.noComments")}</p>
      )}
      <div className="field">
        <label htmlFor={cid}>{t("rv.comment")}</label>
        <textarea id={cid} rows={2} maxLength={8000} value={comment} onChange={(e) => setComment(e.target.value)} />
      </div>
      <div className="btn-row">
        <button
          type="button"
          className="btn btn--small"
          disabled={busy || disabled || item.status === "approved"}
          aria-describedby={disabledBy.join(" ") || undefined}
          onClick={() => respond("approve")}
        >
          <span aria-hidden="true">✓ </span>
          {t("rv.approve")}
        </button>
        <button
          type="button"
          className="btn btn--secondary btn--small"
          disabled={busy || disabled}
          aria-describedby={disabledBy.join(" ") || undefined}
          onClick={() => respond("request_changes")}
        >
          <span aria-hidden="true">▲ </span>
          {t("rv.requestChanges")}
        </button>
        <button type="button" className="btn btn--secondary btn--small" disabled={busy} onClick={addComment}>
          {t("rv.addComment")}
        </button>
      </div>
      {item.status === "approved" && !disabled ? <p className="small muted">{t("rv.alreadyApproved")}</p> : null}
      <OutcomeBox outcome={outcome} />
    </div>
  );
}
