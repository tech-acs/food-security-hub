"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { apiGet, apiRequest, type ApiResult } from "@/lib/api";
import { fmtDate, fmtDateTime, fmtInt, na } from "@/lib/format";
import { statusLabel } from "@/lib/i18n";
import { roleAtLeast } from "@/lib/roles";
import type { ActionItem, DecisionQuestion, DecisionRecord, EvidenceRef, Publication, RegisterSummary } from "@/lib/types";
import { useAuth, useI18n } from "../Providers";
import { StatusChip } from "../StatusChip";
import { EmptyState, ErrorState, LoadingState } from "../States";
import { HistoryTimeline } from "../HistoryTimeline";
import { OutcomeBox, RoleCallout, SignInCallout, type Outcome } from "../m5common";
import { OffsetPager } from "../OffsetPager";

type Loaded = {
  key: string;
  summary: ApiResult<RegisterSummary>;
  questions: ApiResult<DecisionQuestion[]>;
  decisions: ApiResult<DecisionRecord[]>;
  publications: ApiResult<Publication[]>;
};

const DECISION_PAGE = 50;
const ACTION_STATUSES = ["planned", "in_progress", "done", "blocked", "cancelled"] as const;
const EVIDENCE_KINDS = ["publication", "brief", "observation", "url", "note"] as const;
const WORKFLOWS = ["price_affordability", "supply_import_risk", "food_security_situation", "other"] as const;

/** Decision and action register (M9): questions, decisions linked to publications, actions and follow-up. */
export function DecisionRegister() {
  const { locale, t } = useI18n();
  const { auth } = useAuth();
  const router = useRouter();
  const pathname = usePathname() ?? "/decisions";
  const search = useSearchParams();
  const statusFilter = search.get("status") ?? "";
  const flagFilter = search.get("flag") ?? "";
  const oRaw = Number.parseInt(search.get("offset") ?? "0", 10);
  const offset = Number.isFinite(oRaw) && oRaw > 0 ? oRaw : 0;
  const token = auth?.token;
  const [tick, setTick] = useState(0);
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const key = `${token}|${tick}|${offset}`;

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    Promise.all([
      apiGet<RegisterSummary>("/api/v1/register/summary", undefined, token),
      apiGet<DecisionQuestion[]>("/api/v1/questions", undefined, token),
      apiGet<DecisionRecord[]>("/api/v1/decisions", { offset, limit: DECISION_PAGE }, token),
      apiGet<Publication[]>("/api/v1/publications", { include_history: "true" }),
    ]).then(([summary, questions, decisions, publications]) => {
      if (!cancelled) setLoaded({ key, summary, questions, decisions, publications });
    });
    return () => {
      cancelled = true;
    };
  }, [token, key, offset]);

  if (!auth) return <SignInCallout next="/decisions" body={t("reg.signin")} />;
  if (!roleAtLeast(auth.user.role, "analyst")) return <RoleCallout body={t("reg.signin")} />;
  if (!loaded) return <LoadingState label={t("state.loading")} />;

  const reload = () => setTick((n) => n + 1);
  const setFilter = (name: string, value: string) => {
    const p = new URLSearchParams(search.toString());
    if (value) p.set(name, value);
    else p.delete(name);
    const q = p.toString();
    router.replace(q ? `${pathname}?${q}` : pathname, { scroll: false });
  };
  const authErr = [loaded.summary, loaded.questions, loaded.decisions].find((r) => !r.ok && (r.status === 401 || r.status === 403));
  if (authErr && !authErr.ok) {
    return authErr.status === 401 ? <SignInCallout next="/decisions" body={t("reg.signin")} /> : <RoleCallout body={authErr.message} />;
  }

  const pubs = loaded.publications.ok ? loaded.publications.data : [];
  const questions = loaded.questions.ok ? loaded.questions.data : [];
  const decisions = loaded.decisions.ok ? loaded.decisions.data : [];
  const shown = decisions.filter(
    (d) =>
      (!statusFilter || d.status === statusFilter) &&
      (!flagFilter || d.actions.some((a) => (flagFilter === "overdue" ? a.overdue : a.follow_up_due))),
  );

  return (
    <>
      <div className="callout callout--info">
        <span className="callout__icon" aria-hidden="true">
          ○
        </span>
        <p>{t("reg.noCausal")}</p>
      </div>

      <section aria-labelledby="reg-sum-h">
        <h2 id="reg-sum-h">{t("reg.summary")}</h2>
        {!loaded.summary.ok ? (
          <ErrorState t={t} status={loaded.summary.status} message={loaded.summary.message} />
        ) : (
          <div className="stat-grid stat-grid--small">
            <Stat value={loaded.summary.data.decisions} label={t("reg.decisions")} />
            {ACTION_STATUSES.map((s) => (
              <Stat key={s} value={loaded.summary.ok ? loaded.summary.data.actions[s] ?? 0 : 0} label={`${t("reg.actions")} · ${statusLabel(locale, s)}`} />
            ))}
            <Stat value={loaded.summary.data.overdue} label={t("reg.overdue")} flag={loaded.summary.data.overdue > 0 ? "overdue" : undefined} />
            <Stat value={loaded.summary.data.follow_up_due} label={t("reg.followUpDue")} flag={loaded.summary.data.follow_up_due > 0 ? "follow_up_due" : undefined} />
            <Stat value={loaded.summary.data.open_verifications} label={t("reg.openVerifications")} />
            <Stat value={loaded.summary.data.in_review} label={t("reg.inReview")} />
          </div>
        )}
      </section>

      <section className="card" aria-labelledby="reg-q-h">
        <h2 id="reg-q-h">{t("reg.questions")}</h2>
        <p className="small muted">{t("reg.questionsIntro")}</p>
        <QuestionForm token={auth.token} onDone={reload} />
        {!loaded.questions.ok ? (
          <ErrorState t={t} status={loaded.questions.status} message={loaded.questions.message} />
        ) : questions.length === 0 ? (
          <EmptyState>{t("reg.questionsNone")}</EmptyState>
        ) : (
          <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="reg-q-h">
            <table className="data">
              <thead>
                <tr>
                  <th scope="col">{t("reg.question")}</th>
                  <th scope="col">{t("review.workflow")}</th>
                  <th scope="col">{t("reg.owner")}</th>
                  <th scope="col">{t("reg.deadline")}</th>
                  <th scope="col">{t("reg.evidenceReq")}</th>
                  <th scope="col">{t("common.status")}</th>
                  <th scope="col">{t("review.list")}</th>
                  <th scope="col">{t("m5.history")}</th>
                </tr>
              </thead>
              <tbody>
                {questions.map((q) => (
                  <tr key={q.id}>
                    <th scope="row">
                      {q.question}
                      <div className="small muted">
                        <code>{q.id.slice(0, 8)}</code> · {fmtDateTime(q.created_at, locale)}
                      </div>
                    </th>
                    <td>
                      <code>{q.workflow}</code>
                    </td>
                    <td>{q.owner_institution ?? na(locale)}</td>
                    <td className="nowrap">{fmtDate(q.deadline, locale)}</td>
                    <td className="small">
                      {q.evidence_requirements.length ? (
                        <ul className="plain-list">
                          {q.evidence_requirements.map((r, i) => (
                            <li key={i}>{r}</li>
                          ))}
                        </ul>
                      ) : (
                        na(locale)
                      )}
                    </td>
                    <td>
                      <StatusChip kind="question" value={q.status} locale={locale} label={t(`qst.${q.status}` as "qst.open")} />
                    </td>
                    <td className="small">
                      {q.briefs?.length
                        ? q.briefs.map((b) => (
                            <Link key={b.id} href={`/briefs/${b.id}`} style={{ display: "block" }}>
                              {b.title}
                            </Link>
                          ))
                        : na(locale)}
                    </td>
                    <td className="q-cell">
                      <details className="disclosure">
                        <summary className="small">
                          {t("m5.history")} ({q.history?.length ?? 0})
                        </summary>
                        <HistoryTimeline entries={q.history ?? []} t={t} locale={locale} />
                      </details>
                      <QuestionUpdateForm q={q} token={auth.token} onDone={reload} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="card" aria-labelledby="reg-d-h">
        <h2 id="reg-d-h">{t("reg.decisionsTitle")}</h2>
        <DecisionForm token={auth.token} pubs={pubs} questions={questions} onDone={reload} />
        <div className="filters filters--plain" role="group" aria-label={t("evidence.filters")}>
          <div className="field">
            <label htmlFor="dec-status">{t("common.status")}</label>
            <select id="dec-status" value={statusFilter} onChange={(e) => setFilter("status", e.target.value)}>
              <option value="">{t("common.all")}</option>
              {["recorded", "revised", "rescinded"].map((s) => (
                <option key={s} value={s}>
                  {statusLabel(locale, s)}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="dec-flag">{t("reg.actionFlag")}</label>
            <select id="dec-flag" value={flagFilter} onChange={(e) => setFilter("flag", e.target.value)}>
              <option value="">{t("common.all")}</option>
              <option value="overdue">{t("reg.withOverdue")}</option>
              <option value="follow_up">{t("reg.withFollowUp")}</option>
            </select>
          </div>
          <p className="small muted" aria-live="polite">
            {fmtInt(shown.length, locale)} / {fmtInt(decisions.length, locale)} {t("reg.decisionsShown")}
          </p>
        </div>
        {!loaded.decisions.ok ? (
          <ErrorState t={t} status={loaded.decisions.status} message={loaded.decisions.message} />
        ) : shown.length === 0 ? (
          <EmptyState>{decisions.length ? t("state.empty") : t("reg.decisionsNone")}</EmptyState>
        ) : (
          <ul className="record-list">
            {shown.map((d) => (
              <DecisionCard key={d.id} d={d} questions={questions} token={auth.token} onDone={reload} />
            ))}
          </ul>
        )}
        {loaded.decisions.ok ? (
          <OffsetPager
            t={t}
            locale={locale}
            offset={offset}
            limit={DECISION_PAGE}
            count={decisions.length}
            hrefFor={(o) => {
              const p = new URLSearchParams(search.toString());
              p.set("offset", String(o));
              return `${pathname}?${p.toString()}`;
            }}
          />
        ) : null}
      </section>
    </>
  );
}

function Stat({ value, label, flag }: { value: number; label: string; flag?: "overdue" | "follow_up_due" }) {
  const { locale } = useI18n();
  return (
    <div className={`stat stat--compact${flag ? ` stat--${flag}` : ""}`}>
      <p className="stat__value">{fmtInt(value, locale)}</p>
      <p className="stat__label">
        {flag ? (
          <span aria-hidden="true" className="stat__glyph">
            {flag === "overdue" ? "✕ " : "! "}
          </span>
        ) : null}
        {label}
      </p>
    </div>
  );
}

function QuestionForm({ token, onDone }: { token: string; onDone: () => void }) {
  const { t } = useI18n();
  const [question, setQuestion] = useState("");
  const [workflow, setWorkflow] = useState<string>("supply_import_risk");
  const [owner, setOwner] = useState("");
  const [deadline, setDeadline] = useState("");
  const [reqs, setReqs] = useState("");
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setOutcome(null);
    const res = await apiRequest<DecisionQuestion>("/api/v1/questions", {
      method: "POST",
      token,
      body: {
        question: question.trim(),
        workflow,
        owner_institution: owner.trim() || null,
        deadline: deadline || null,
        evidence_requirements: reqs
          .split("\n")
          .map((x) => x.trim())
          .filter(Boolean),
      },
    });
    setBusy(false);
    if (!res.ok) return setOutcome({ ok: false, status: res.status, message: res.message });
    setOutcome({ ok: true, message: `${t("reg.questionSaved")} ${res.data.id}` });
    setQuestion("");
    setReqs("");
    onDone();
  }

  return (
    <details className="disclosure">
      <summary>{t("reg.newQuestion")}</summary>
      <form onSubmit={save} className="stack-form">
        <div className="field">
          <label htmlFor="q-text">
            {t("reg.question")}
            <span aria-hidden="true"> *</span>
          </label>
          <textarea id="q-text" rows={2} required minLength={5} maxLength={2000} value={question} onChange={(e) => setQuestion(e.target.value)} />
        </div>
        <div className="filters filters--plain">
          <div className="field">
            <label htmlFor="q-wf">{t("review.workflow")}</label>
            <select id="q-wf" value={workflow} onChange={(e) => setWorkflow(e.target.value)}>
              {WORKFLOWS.map((w) => (
                <option key={w} value={w}>
                  {w}
                </option>
              ))}
            </select>
          </div>
          <div className="field field--grow">
            <label htmlFor="q-owner">{t("reg.owner")}</label>
            <input id="q-owner" type="text" value={owner} onChange={(e) => setOwner(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="q-deadline">{t("reg.deadline")}</label>
            <input id="q-deadline" type="date" value={deadline} onChange={(e) => setDeadline(e.target.value)} />
          </div>
        </div>
        <div className="field">
          <label htmlFor="q-reqs">{t("reg.evidenceReq")}</label>
          <textarea id="q-reqs" rows={3} value={reqs} onChange={(e) => setReqs(e.target.value)} aria-describedby="q-reqs-hint" />
          <p id="q-reqs-hint" className="small muted">
            {t("reg.onePerLine")}
          </p>
        </div>
        <button className="btn" type="submit" disabled={busy || question.trim().length < 5}>
          {busy ? t("wb.running") : t("reg.saveQuestion")}
        </button>
        <OutcomeBox outcome={outcome} />
      </form>
    </details>
  );
}

function QuestionUpdateForm({ q, token, onDone }: { q: DecisionQuestion; token: string; onDone: () => void }) {
  const { t } = useI18n();
  const [status, setStatus] = useState(q.status === "open" ? "answered" : "open");
  const [note, setNote] = useState("");
  const [deadline, setDeadline] = useState("");
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const idp = `qu-${q.id.slice(0, 8)}`;

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setOutcome(null);
    const res = await apiRequest<DecisionQuestion>(`/api/v1/questions/${encodeURIComponent(q.id)}`, {
      method: "PATCH",
      token,
      body: { status, note: note.trim(), deadline: deadline || null },
    });
    setBusy(false);
    if (!res.ok) return setOutcome({ ok: false, status: res.status, message: res.message });
    setOutcome({ ok: true, message: `${t("reg.questionUpdated")} ${t(`qst.${res.data.status}` as "qst.open")}` });
    setNote("");
    onDone();
  }

  return (
    <details className="disclosure">
      <summary className="small">{t("reg.updateQuestion")}</summary>
      <form onSubmit={save} className="stack-form">
        <div className="field">
          <label htmlFor={`${idp}-st`}>{t("reg.newStatus")}</label>
          <select id={`${idp}-st`} value={status} onChange={(e) => setStatus(e.target.value)}>
            {(["open", "answered", "closed"] as const).map((s) => (
              <option key={s} value={s}>
                {t(`qst.${s}`)}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor={`${idp}-dl`}>{t("reg.deadline")}</label>
          <input id={`${idp}-dl`} type="date" value={deadline} onChange={(e) => setDeadline(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor={`${idp}-note`}>
            {t("reg.note")}
            <span aria-hidden="true"> *</span>
          </label>
          <textarea id={`${idp}-note`} rows={2} required minLength={3} maxLength={4000} value={note} onChange={(e) => setNote(e.target.value)} />
        </div>
        <button className="btn btn--secondary btn--small" type="submit" disabled={busy || note.trim().length < 3}>
          {busy ? t("wb.running") : t("reg.saveUpdate")}
        </button>
        <OutcomeBox outcome={outcome} />
      </form>
    </details>
  );
}

function DecisionForm({ token, pubs, questions, onDone }: { token: string; pubs: Publication[]; questions: DecisionQuestion[]; onDone: () => void }) {
  const { locale, t } = useI18n();
  const [pub, setPub] = useState("");
  const [qid, setQid] = useState("");
  const [inst, setInst] = useState("");
  const [date, setDate] = useState("");
  const [summary, setSummary] = useState("");
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setOutcome(null);
    const res = await apiRequest<DecisionRecord>("/api/v1/decisions", {
      method: "POST",
      token,
      body: { publication_id: pub || null, question_id: qid || null, decided_by_institution: inst.trim(), decision_date: date, summary: summary.trim() },
    });
    setBusy(false);
    if (!res.ok) return setOutcome({ ok: false, status: res.status, message: res.message });
    setOutcome({ ok: true, message: `${t("reg.decisionSaved")} ${res.data.id}` });
    setSummary("");
    onDone();
  }

  return (
    <details className="disclosure">
      <summary>{t("reg.newDecision")}</summary>
      <form onSubmit={save} className="stack-form">
        <div className="field">
          <label htmlFor="d-pub">{t("reg.publication")}</label>
          <select id="d-pub" value={pub} onChange={(e) => setPub(e.target.value)} aria-describedby="d-pub-hint">
            <option value="">{pubs.length ? t("common.none") : t("reg.noPublications")}</option>
            {pubs.map((p) => (
              <option key={p.id} value={p.id}>
                {p.brief_title ?? p.brief_id} · v{p.brief_version} · {statusLabel(locale, p.kind)} · {statusLabel(locale, p.status)} · {fmtDate(p.published_at, locale)}
              </option>
            ))}
          </select>
          <p id="d-pub-hint" className="small muted">
            {t("reg.publicationHint")}
          </p>
        </div>
        <div className="field">
          <label htmlFor="d-q">{t("reg.question")}</label>
          <select id="d-q" value={qid} onChange={(e) => setQid(e.target.value)}>
            <option value="">{t("common.none")}</option>
            {questions.map((q) => (
              <option key={q.id} value={q.id}>
                {q.question.slice(0, 90)}
              </option>
            ))}
          </select>
        </div>
        <div className="filters filters--plain">
          <div className="field field--grow">
            <label htmlFor="d-inst">
              {t("reg.decidedBy")}
              <span aria-hidden="true"> *</span>
            </label>
            <input id="d-inst" type="text" required minLength={2} maxLength={200} value={inst} onChange={(e) => setInst(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="d-date">
              {t("reg.decisionDate")}
              <span aria-hidden="true"> *</span>
            </label>
            <input id="d-date" type="date" required value={date} onChange={(e) => setDate(e.target.value)} />
          </div>
        </div>
        <div className="field">
          <label htmlFor="d-sum">
            {t("reg.summaryField")}
            <span aria-hidden="true"> *</span>
          </label>
          <textarea id="d-sum" rows={3} required minLength={5} maxLength={8000} value={summary} onChange={(e) => setSummary(e.target.value)} />
        </div>
        <button className="btn" type="submit" disabled={busy}>
          {busy ? t("wb.running") : t("reg.saveDecision")}
        </button>
        <OutcomeBox outcome={outcome} />
      </form>
    </details>
  );
}

function DecisionCard({ d, questions, token, onDone }: { d: DecisionRecord; questions: DecisionQuestion[]; token: string; onDone: () => void }) {
  const { locale, t } = useI18n();
  const q = d.question_id ? questions.find((x) => x.id === d.question_id) : null;
  const [notice, setNotice] = useState<string | null>(null);
  return (
    <li className="record">
      <div className="record__head">
        <StatusChip kind="decision" value={d.status} locale={locale} prefix={t("common.status")} />
        <span className="small muted">
          {d.decided_by_institution} · {fmtDate(d.decision_date, locale)}
        </span>
      </div>
      <p className="record__title">{d.summary}</p>
      <dl className="kv kv--compact">
        <div>
          <dt>{t("reg.publication")}</dt>
          <dd>{d.brief_id ? <Link href={`/briefs/${d.brief_id}`}>{d.brief_title ?? d.brief_id}</Link> : t("common.none")}</dd>
        </div>
        {q ? (
          <div>
            <dt>{t("reg.question")}</dt>
            <dd>{q.question}</dd>
          </div>
        ) : null}
      </dl>
      <details className="disclosure">
        <summary className="small">
          {t("m5.history")} ({d.history.length})
        </summary>
        <HistoryTimeline entries={d.history} t={t} locale={locale} />
      </details>
      <OutcomeBox outcome={notice ? { ok: true, message: notice } : null} />
      {d.status !== "rescinded" ? (
        <ReviseForm
          d={d}
          token={token}
          onDone={(m) => {
            setNotice(m);
            onDone();
          }}
        />
      ) : null}

      <h3 className="record__sub">
        {t("reg.actions")} ({d.actions.length})
      </h3>
      {d.actions.length === 0 ? (
        <p className="small muted">{t("reg.actionsNone")}</p>
      ) : (
        <ul className="record-list record-list--nested">
          {d.actions.map((a) => (
            <ActionCard key={a.id} a={a} token={token} onDone={onDone} />
          ))}
        </ul>
      )}
      <ActionForm decisionId={d.id} token={token} onDone={onDone} />
    </li>
  );
}

function ReviseForm({ d, token, onDone }: { d: DecisionRecord; token: string; onDone: (message: string) => void }) {
  const { t } = useI18n();
  const [status, setStatus] = useState<"revised" | "rescinded">("revised");
  const [summary, setSummary] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const id = `rev-${d.id.slice(0, 8)}`;

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setOutcome(null);
    const res = await apiRequest<DecisionRecord>(`/api/v1/decisions/${encodeURIComponent(d.id)}`, {
      method: "PATCH",
      token,
      body: { status, summary: status === "revised" && summary.trim() ? summary.trim() : null, note: note.trim() },
    });
    setBusy(false);
    if (!res.ok) return setOutcome({ ok: false, status: res.status, message: res.message });
    setNote("");
    onDone(`${t("reg.decisionUpdated")} ${t(`reg.st.${res.data.status}` as "reg.st.revised")}`);
  }

  return (
    <details className="disclosure">
      <summary className="small">{t("reg.revise")}</summary>
      <form onSubmit={save} className="stack-form">
        <fieldset className="stage-fieldset">
          <legend>{t("common.status")}</legend>
          {(["revised", "rescinded"] as const).map((s) => (
            <label key={s} className="inline-check">
              <input type="radio" name={`${id}-st`} value={s} checked={status === s} onChange={() => setStatus(s)} />
              {t(`reg.st.${s}`)}
            </label>
          ))}
        </fieldset>
        {status === "revised" ? (
          <div className="field">
            <label htmlFor={`${id}-sum`}>{t("reg.newSummary")}</label>
            <textarea id={`${id}-sum`} rows={2} value={summary} onChange={(e) => setSummary(e.target.value)} />
          </div>
        ) : null}
        <div className="field">
          <label htmlFor={`${id}-note`}>
            {t("reg.note")}
            <span aria-hidden="true"> *</span>
          </label>
          <textarea id={`${id}-note`} rows={2} required minLength={3} maxLength={4000} value={note} onChange={(e) => setNote(e.target.value)} />
        </div>
        <button className="btn btn--secondary" type="submit" disabled={busy}>
          {busy ? t("wb.running") : t("reg.saveRevision")}
        </button>
        <OutcomeBox outcome={outcome} />
      </form>
    </details>
  );
}

function EvidenceList({ refs }: { refs: EvidenceRef[] }) {
  const { locale, t } = useI18n();
  if (!refs.length) return <span className="muted">{t("common.none")}</span>;
  return (
    <ul className="plain-list">
      {refs.map((r, i) => (
        <li key={i}>
          <span className="tag">{t(`ev.${r.kind}` as "ev.url")}</span>{" "}
          {r.kind === "url" ? (
            <a href={r.id} rel="noopener noreferrer" target="_blank">
              {r.id}
            </a>
          ) : r.kind === "brief" ? (
            <Link href={`/briefs/${r.id}`}>{r.id}</Link>
          ) : r.kind === "observation" ? (
            <Link href={`/evidence/${r.id}`}>{r.id}</Link>
          ) : r.kind === "publication" ? (
            <code>{r.id}</code>
          ) : (
            <span>{r.id}</span>
          )}
          {r.note ? <span className="muted"> · {r.note}</span> : null}
          {r.added_at ? <span className="small muted"> ({fmtDateTime(r.added_at, locale)})</span> : null}
        </li>
      ))}
    </ul>
  );
}

function ActionCard({ a, token, onDone }: { a: ActionItem; token: string; onDone: () => void }) {
  const { locale, t } = useI18n();
  const closed = a.status === "done" || a.status === "cancelled";
  return (
    <li className="record record--action">
      <div className="record__head">
        <StatusChip kind="action" value={a.status} locale={locale} prefix={t("common.status")} />
        {a.overdue ? <StatusChip kind="flag" value="overdue" locale={locale} /> : null}
        {a.follow_up_due ? <StatusChip kind="flag" value="follow_up_due" locale={locale} /> : null}
      </div>
      <p className="record__title">{a.description}</p>
      <dl className="kv kv--compact">
        <div>
          <dt>{t("reg.responsible")}</dt>
          <dd>
            {a.responsible_institution}
            {a.responsible_person ? ` · ${a.responsible_person}` : ""}
          </dd>
        </div>
        <div>
          <dt>{t("reg.deadline")}</dt>
          <dd>{fmtDate(a.deadline, locale)}</dd>
        </div>
        <div>
          <dt>{t("reg.followUp")}</dt>
          <dd>{fmtDate(a.follow_up_date, locale)}</dd>
        </div>
        <div>
          <dt>{t("reg.evidence")}</dt>
          <dd>
            <EvidenceList refs={a.supporting_evidence} />
          </dd>
        </div>
      </dl>
      <details className="disclosure">
        <summary className="small">
          {t("m5.history")} ({a.history.length})
        </summary>
        <HistoryTimeline entries={a.history} t={t} locale={locale} />
      </details>
      <UpdateActionForm a={a} closed={closed} token={token} onDone={onDone} />
    </li>
  );
}

function EvidenceFields({
  idp,
  kind,
  setKind,
  ref_,
  setRef,
  note,
  setNote,
}: {
  idp: string;
  kind: string;
  setKind: (v: string) => void;
  ref_: string;
  setRef: (v: string) => void;
  note: string;
  setNote: (v: string) => void;
}) {
  const { t } = useI18n();
  return (
    <fieldset className="items-fieldset">
      <legend>{t("reg.addEvidence")}</legend>
      <div className="filters filters--plain">
        <div className="field">
          <label htmlFor={`${idp}-kind`}>{t("reg.evidenceKind")}</label>
          <select id={`${idp}-kind`} value={kind} onChange={(e) => setKind(e.target.value)}>
            {EVIDENCE_KINDS.map((k) => (
              <option key={k} value={k}>
                {t(`ev.${k}`)}
              </option>
            ))}
          </select>
        </div>
        <div className="field field--grow">
          <label htmlFor={`${idp}-ref`}>{kind === "url" ? "URL" : kind === "note" ? t("reg.evidenceText") : t("reg.evidenceId")}</label>
          <input id={`${idp}-ref`} type="text" value={ref_} onChange={(e) => setRef(e.target.value)} aria-describedby={`${idp}-ref-hint`} />
        </div>
        <div className="field field--grow">
          <label htmlFor={`${idp}-note`}>{t("reg.evidenceNote")}</label>
          <input id={`${idp}-note`} type="text" value={note} onChange={(e) => setNote(e.target.value)} />
        </div>
      </div>
      <p id={`${idp}-ref-hint`} className="small muted">
        {t("reg.evidenceHint")}
      </p>
    </fieldset>
  );
}

function ActionForm({ decisionId, token, onDone }: { decisionId: string; token: string; onDone: () => void }) {
  const { t } = useI18n();
  const [desc, setDesc] = useState("");
  const [inst, setInst] = useState("");
  const [person, setPerson] = useState("");
  const [deadline, setDeadline] = useState("");
  const [follow, setFollow] = useState("");
  const [kind, setKind] = useState("publication");
  const [ref, setRef] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const idp = `act-${decisionId.slice(0, 8)}`;

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setOutcome(null);
    const res = await apiRequest<ActionItem>(`/api/v1/decisions/${encodeURIComponent(decisionId)}/actions`, {
      method: "POST",
      token,
      body: {
        description: desc.trim(),
        responsible_institution: inst.trim(),
        responsible_person: person.trim() || null,
        deadline: deadline || null,
        follow_up_date: follow || null,
        supporting_evidence: ref.trim() ? [{ kind, id: ref.trim(), note: note.trim() || null }] : [],
      },
    });
    setBusy(false);
    if (!res.ok) return setOutcome({ ok: false, status: res.status, message: res.message });
    setOutcome({ ok: true, message: `${t("reg.actionSaved")} ${res.data.id}` });
    setDesc("");
    setRef("");
    setNote("");
    onDone();
  }

  return (
    <details className="disclosure">
      <summary className="small">{t("reg.newAction")}</summary>
      <form onSubmit={save} className="stack-form">
        <div className="field">
          <label htmlFor={`${idp}-desc`}>
            {t("reg.actionDesc")}
            <span aria-hidden="true"> *</span>
          </label>
          <textarea id={`${idp}-desc`} rows={2} required minLength={3} maxLength={4000} value={desc} onChange={(e) => setDesc(e.target.value)} />
        </div>
        <div className="filters filters--plain">
          <div className="field field--grow">
            <label htmlFor={`${idp}-inst`}>
              {t("reg.responsibleInst")}
              <span aria-hidden="true"> *</span>
            </label>
            <input id={`${idp}-inst`} type="text" required minLength={2} maxLength={200} value={inst} onChange={(e) => setInst(e.target.value)} />
          </div>
          <div className="field field--grow">
            <label htmlFor={`${idp}-person`}>{t("reg.responsiblePerson")}</label>
            <input id={`${idp}-person`} type="text" maxLength={200} value={person} onChange={(e) => setPerson(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor={`${idp}-deadline`}>{t("reg.deadline")}</label>
            <input id={`${idp}-deadline`} type="date" value={deadline} onChange={(e) => setDeadline(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor={`${idp}-follow`}>{t("reg.followUp")}</label>
            <input id={`${idp}-follow`} type="date" value={follow} onChange={(e) => setFollow(e.target.value)} />
          </div>
        </div>
        <EvidenceFields idp={idp} kind={kind} setKind={setKind} ref_={ref} setRef={setRef} note={note} setNote={setNote} />
        <button className="btn" type="submit" disabled={busy}>
          {busy ? t("wb.running") : t("reg.saveAction")}
        </button>
        <OutcomeBox outcome={outcome} />
      </form>
    </details>
  );
}

function UpdateActionForm({ a, closed, token, onDone }: { a: ActionItem; closed: boolean; token: string; onDone: () => void }) {
  const { locale, t } = useI18n();
  const [status, setStatus] = useState("");
  const [note, setNote] = useState("");
  const [follow, setFollow] = useState("");
  const [deadline, setDeadline] = useState("");
  const [kind, setKind] = useState("publication");
  const [ref, setRef] = useState("");
  const [evNote, setEvNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const idp = `upd-${a.id.slice(0, 8)}`;

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setOutcome(null);
    const res = await apiRequest<ActionItem>(`/api/v1/actions/${encodeURIComponent(a.id)}`, {
      method: "PATCH",
      token,
      body: {
        status: status || null,
        note: note.trim() || null,
        follow_up_date: follow || null,
        deadline: deadline || null,
        add_evidence: ref.trim() ? [{ kind, id: ref.trim(), note: evNote.trim() || null }] : [],
      },
    });
    setBusy(false);
    if (!res.ok) return setOutcome({ ok: false, status: res.status, message: res.message });
    setOutcome({ ok: true, message: `${t("reg.actionUpdated")} ${statusLabel(locale, res.data.status)}` });
    setStatus("");
    setNote("");
    setRef("");
    setEvNote("");
    onDone();
  }

  return (
    <details className="disclosure">
      <summary className="small">{t("reg.updateAction")}</summary>
      <form onSubmit={save} className="stack-form">
        {closed ? <p className="small muted">{t("reg.closedAction")}</p> : null}
        <div className="filters filters--plain">
          <div className="field">
            <label htmlFor={`${idp}-status`}>{t("reg.newStatus")}</label>
            <select id={`${idp}-status`} value={status} onChange={(e) => setStatus(e.target.value)} aria-describedby={`${idp}-rules`}>
              <option value="">{t("reg.keepStatus")}</option>
              {ACTION_STATUSES.map((s) => (
                <option key={s} value={s}>
                  {statusLabel(locale, s)}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor={`${idp}-follow`}>{t("reg.followUp")}</label>
            <input id={`${idp}-follow`} type="date" value={follow} onChange={(e) => setFollow(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor={`${idp}-deadline`}>{t("reg.deadline")}</label>
            <input id={`${idp}-deadline`} type="date" value={deadline} onChange={(e) => setDeadline(e.target.value)} />
          </div>
        </div>
        <p id={`${idp}-rules`} className="small muted">
          {t("reg.statusRules")}
        </p>
        <div className="field">
          <label htmlFor={`${idp}-note`}>{t("reg.note")}</label>
          <textarea id={`${idp}-note`} rows={2} maxLength={4000} value={note} onChange={(e) => setNote(e.target.value)} />
        </div>
        <EvidenceFields idp={idp} kind={kind} setKind={setKind} ref_={ref} setRef={setRef} note={evNote} setNote={setEvNote} />
        <button className="btn btn--secondary" type="submit" disabled={busy}>
          {busy ? t("wb.running") : t("reg.saveUpdate")}
        </button>
        <OutcomeBox outcome={outcome} />
      </form>
    </details>
  );
}
