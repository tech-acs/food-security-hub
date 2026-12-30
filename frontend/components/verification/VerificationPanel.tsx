"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { apiGet, apiRequest, type ApiResult } from "@/lib/api";
import { fmtDate, fmtDateTime } from "@/lib/format";
import type { Brief, BriefClaim, BriefSummary, VerificationRequest } from "@/lib/types";
import { useAuth, useI18n } from "../Providers";
import { StatusChip } from "../StatusChip";
import { EmptyState, LoadingState } from "../States";
import { HistoryTimeline } from "../HistoryTimeline";
import { OutcomeBox, SignInCallout, type Outcome } from "../m5common";
import { claimShort } from "../briefs/BriefBody";

const VR_PAGE = 25;
const STATUSES = ["open", "disputed", "confirmed", "withdrawn"] as const;

/**
 * Verification requests to data owners. With `briefId` the panel is scoped to one brief (brief page); without
 * it the analyst chooses a brief (workbench). The Hub records requests and responses; it sends nothing.
 */
export function VerificationPanel({ briefId, headingId = "vr-h" }: { briefId?: string; headingId?: string }) {
  const { locale, t } = useI18n();
  const { auth } = useAuth();
  const router = useRouter();
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const [reload, setReload] = useState(0);
  // Kept at panel level: the response form unmounts once a request is confirmed or withdrawn.
  const [notice, setNotice] = useState<string | null>(null);
  const [loaded, setLoaded] = useState<{ key: string; res: ApiResult<VerificationRequest[]> } | null>(null);
  const token = auth?.token;
  const key = `${token}|${status}|${briefId ?? ""}|${reload}|${offset}`;

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    apiGet<VerificationRequest[]>("/api/v1/verification-requests", { status, brief_id: briefId, offset, limit: VR_PAGE }, token).then((res) => {
      if (!cancelled) setLoaded({ key, res });
    });
    return () => {
      cancelled = true;
    };
  }, [token, status, briefId, offset, key]);

  const res = loaded?.res ?? null;
  const rows = res && res.ok ? res.data : res ? [] : null;
  const loadError: Outcome | null = res && !res.ok ? { ok: false, status: res.status, message: res.message } : null;
  const refreshing = loaded !== null && loaded.key !== key;

  const changed = (message?: string) => {
    if (message) setNotice(message);
    setReload((n) => n + 1);
    if (briefId) router.refresh(); // publication blockers on the brief page depend on open blocking requests
  };

  return (
    <section className="card" aria-labelledby={headingId}>
      <h2 id={headingId} style={{ marginTop: 0 }}>
        {t("vr.title")}
      </h2>
      <div className="callout callout--info">
        <span className="callout__icon" aria-hidden="true">
          ○
        </span>
        <p>{t("vr.recordOnly")}</p>
      </div>
      {!auth ? (
        <SignInCallout next={briefId ? `/briefs/${briefId}` : "/workbench"} body={t("vr.signin")} />
      ) : (
        <>
          <CreateForm token={auth.token} briefId={briefId} onCreated={() => changed()} />
          <h3>{t("vr.list")}</h3>
          <OutcomeBox outcome={notice ? { ok: true, message: notice } : null} />
          <div className="filters filters--plain">
            <div className="field">
              <label htmlFor={`${headingId}-status`}>{t("common.status")}</label>
              <select id={`${headingId}-status`} value={status} onChange={(e) => {
                  setStatus(e.target.value);
                  setOffset(0);
                }}>
                <option value="">{t("common.all")}</option>
                {STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {t(`vrs.${s}`)}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <OutcomeBox outcome={loadError} />
          {refreshing ? <LoadingState label={t("state.loading")} /> : null}
          {rows === null ? (
            <LoadingState label={t("state.loading")} />
          ) : rows.length === 0 ? (
            <EmptyState>{t("vr.none")}</EmptyState>
          ) : (
            <ul className="record-list">
              {rows.map((r) => (
                <li key={r.id} className="record">
                  <div className="record__head">
                    <StatusChip kind="verification" value={r.status} locale={locale} prefix={t("common.status")} />
                    {r.overdue ? <StatusChip kind="flag" value="overdue" locale={locale} /> : null}
                    <StatusChip kind="flag" value={r.blocking ? "blocking" : "non_blocking"} locale={locale} />
                    <span className="small muted">
                      {t("vr.created")} {fmtDateTime(r.created_at, locale)}
                    </span>
                  </div>
                  <p className="record__title">{r.question}</p>
                  <dl className="kv kv--compact">
                    <div>
                      <dt>{t("vr.addressedTo")}</dt>
                      <dd>
                        {r.addressed_to}
                        {r.contact ? ` · ${r.contact}` : ""}
                      </dd>
                    </div>
                    {!briefId && r.brief_id ? (
                      <div>
                        <dt>{t("vr.brief")}</dt>
                        <dd>
                          <Link href={`/briefs/${r.brief_id}`}>
                            <code>{r.brief_id}</code>
                          </Link>
                        </dd>
                      </div>
                    ) : null}
                    <div>
                      <dt>{t("vr.claims")}</dt>
                      <dd>{r.claim_ids.length ? r.claim_ids.map((c) => <code key={c}>{c} </code>) : t("common.none")}</dd>
                    </div>
                    <div>
                      <dt>{t("brief.observations")}</dt>
                      <dd>{r.observation_ids.length}</dd>
                    </div>
                    <div>
                      <dt>{t("vr.due")}</dt>
                      <dd>{fmtDate(r.due_date, locale)}</dd>
                    </div>
                    {r.response ? (
                      <div>
                        <dt>{t("vr.response")}</dt>
                        <dd>
                          {r.response} <span className="small muted">({fmtDateTime(r.responded_at, locale)})</span>
                        </dd>
                      </div>
                    ) : null}
                  </dl>
                  <details className="disclosure">
                    <summary className="small">{t("m5.history")}</summary>
                    <HistoryTimeline entries={r.history} t={t} locale={locale} />
                  </details>
                  {r.status === "open" || r.status === "disputed" ? <RespondForm key={r.status} vr={r} token={auth.token} onDone={changed} /> : null}
                </li>
              ))}
            </ul>
          )}
          {rows && (offset > 0 || rows.length >= VR_PAGE) ? (
            <nav className="pager" aria-label={t("common.page")}>
              <span role="status">
                {t("pager.records")} {rows.length ? offset + 1 : 0}–{offset + rows.length}
                {rows.length >= VR_PAGE ? ` · ${t("pager.more")}` : ""}
              </span>
              <span className="pager__links">
                <button type="button" className="btn btn--secondary btn--small" disabled={offset === 0} onClick={() => setOffset((o) => Math.max(0, o - VR_PAGE))}>
                  <span className="dir-arrow" aria-hidden="true">←</span> {t("common.previous")}
                </button>
                <button type="button" className="btn btn--secondary btn--small" disabled={rows.length < VR_PAGE} onClick={() => setOffset((o) => o + VR_PAGE)}>
                  {t("common.next")} <span className="dir-arrow" aria-hidden="true">→</span>
                </button>
              </span>
            </nav>
          ) : null}
        </>
      )}
    </section>
  );
}

function CreateForm({ token, briefId, onCreated }: { token: string; briefId?: string; onCreated: () => void }) {
  const { locale, t } = useI18n();
  const [briefs, setBriefs] = useState<BriefSummary[] | null>(null);
  const [chosen, setChosen] = useState(briefId ?? "");
  const [claims, setClaims] = useState<BriefClaim[] | null>(null);
  const [claimIds, setClaimIds] = useState<string[]>([]);
  const [addressedTo, setAddressedTo] = useState("");
  const [contact, setContact] = useState("");
  const [question, setQuestion] = useState("");
  const [blocking, setBlocking] = useState(true);
  const [due, setDue] = useState("");
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const formId = briefId ? `vr-${briefId.slice(0, 6)}` : "vr-wb";

  useEffect(() => {
    if (briefId) return;
    let live = true;
    apiGet<BriefSummary[]>("/api/v1/briefs", undefined, token).then((r) => {
      if (live) setBriefs(r.ok ? r.data : []);
    });
    return () => {
      live = false;
    };
  }, [briefId, token]);

  useEffect(() => {
    let live = true;
    if (!chosen) return;
    // Claims of the current version: the API checks claim ids against it.
    apiGet<Brief>(`/api/v1/briefs/${encodeURIComponent(chosen)}`, undefined, token).then((r) => {
      if (live) setClaims(r.ok ? r.data.claims : []);
    });
    return () => {
      live = false;
    };
  }, [chosen, token]);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setOutcome(null);
    const res = await apiRequest<VerificationRequest>("/api/v1/verification-requests", {
      method: "POST",
      token,
      body: {
        brief_id: chosen || null,
        claim_ids: claimIds,
        addressed_to: addressedTo.trim(),
        contact: contact.trim() || null,
        question: question.trim(),
        blocking,
        due_date: due || null,
      },
    });
    setBusy(false);
    if (!res.ok) return setOutcome({ ok: false, status: res.status, message: res.message });
    setOutcome({ ok: true, message: `${t("vr.createdOk")} ${res.data.id}` });
    setClaimIds([]);
    setQuestion("");
    onCreated();
  }

  return (
    <details className="disclosure">
      <summary>{t("vr.new")}</summary>
      <form onSubmit={create} className="stack-form">
        {!briefId ? (
          <div className="field">
            <label htmlFor={`${formId}-brief`}>{t("vr.brief")}</label>
            <select
              id={`${formId}-brief`}
              required
              value={chosen}
              onChange={(e) => {
                setChosen(e.target.value);
                setClaims(null);
                setClaimIds([]);
              }}
            >
              <option value="">{briefs === null ? t("state.loading") : t("common.none")}</option>
              {(briefs ?? []).map((b) => (
                <option key={b.id} value={b.id}>
                  {b.title} · {b.state} · {b.id.slice(0, 8)}
                </option>
              ))}
            </select>
          </div>
        ) : null}
        {chosen ? (
          <fieldset className="claim-picker">
            <legend>{t("vr.pickClaims")}</legend>
            {claims === null ? (
              <LoadingState label={t("state.loading")} />
            ) : claims.length === 0 ? (
              <p className="small muted">{t("vr.noClaims")}</p>
            ) : (
              <div className="claim-picker__grid">
                {claims.map((c) => (
                  <label key={c.id} className="inline-check small">
                    <input
                      type="checkbox"
                      checked={claimIds.includes(c.id)}
                      onChange={(e) => setClaimIds((cur) => (e.target.checked ? [...cur, c.id] : cur.filter((x) => x !== c.id)))}
                    />
                    {claimShort(c, locale)}
                  </label>
                ))}
              </div>
            )}
          </fieldset>
        ) : null}
        <div className="grid-2 grid-2--tight">
          <div className="field">
            <label htmlFor={`${formId}-to`}>
              {t("vr.addressedTo")}
              <span aria-hidden="true"> *</span>
            </label>
            <input id={`${formId}-to`} type="text" required minLength={2} maxLength={200} value={addressedTo} onChange={(e) => setAddressedTo(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor={`${formId}-contact`}>{t("vr.contact")}</label>
            <input id={`${formId}-contact`} type="text" maxLength={200} value={contact} onChange={(e) => setContact(e.target.value)} />
          </div>
        </div>
        <div className="field">
          <label htmlFor={`${formId}-q`}>
            {t("vr.question")}
            <span aria-hidden="true"> *</span>
          </label>
          <textarea id={`${formId}-q`} rows={3} required minLength={5} maxLength={4000} value={question} onChange={(e) => setQuestion(e.target.value)} />
        </div>
        <div className="filters filters--plain">
          <div className="field">
            <label htmlFor={`${formId}-due`}>{t("vr.due")}</label>
            <input id={`${formId}-due`} type="date" value={due} onChange={(e) => setDue(e.target.value)} />
          </div>
          <div className="field field--check">
            <input id={`${formId}-blocking`} type="checkbox" checked={blocking} onChange={(e) => setBlocking(e.target.checked)} />
            <label htmlFor={`${formId}-blocking`}>
              {t("vr.blocking")}
              <span className="small muted" style={{ display: "block", fontWeight: 400 }}>
                {t("vr.blockingHint")}
              </span>
            </label>
          </div>
        </div>
        <button className="btn" type="submit" disabled={busy || !chosen}>
          {busy ? t("wb.running") : t("vr.create")}
        </button>
        <OutcomeBox outcome={outcome} />
      </form>
    </details>
  );
}

function RespondForm({ vr, token, onDone }: { vr: VerificationRequest; token: string; onDone: (message: string) => void }) {
  const { t } = useI18n();
  const [status, setStatus] = useState<"confirmed" | "disputed" | "withdrawn">("confirmed");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const id = `vrr-${vr.id.slice(0, 8)}`;

  async function send(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setOutcome(null);
    const res = await apiRequest<VerificationRequest>(`/api/v1/verification-requests/${encodeURIComponent(vr.id)}/response`, {
      method: "POST",
      token,
      body: { status, response: text.trim() },
    });
    setBusy(false);
    if (!res.ok) return setOutcome({ ok: false, status: res.status, message: res.message });
    setText("");
    onDone(`${t("vr.responded")} ${t(`vrs.${res.data.status}` as "vrs.open")} · ${vr.addressed_to}`);
  }

  return (
    <details className="disclosure">
      <summary className="small">{t("vr.record")}</summary>
      <form onSubmit={send} className="stack-form">
        <fieldset className="stage-fieldset">
          <legend>{t("vr.outcome")}</legend>
          {(["confirmed", "disputed", "withdrawn"] as const).map((s) => (
            <label key={s} className="inline-check">
              <input type="radio" name={`${id}-status`} value={s} checked={status === s} onChange={() => setStatus(s)} />
              {t(`vrs.${s}`)}
            </label>
          ))}
        </fieldset>
        <div className="field">
          <label htmlFor={`${id}-text`}>
            {t("vr.responseText")}
            <span aria-hidden="true"> *</span>
          </label>
          <textarea id={`${id}-text`} rows={2} required minLength={2} maxLength={8000} value={text} onChange={(e) => setText(e.target.value)} />
        </div>
        <button className="btn btn--secondary" type="submit" disabled={busy || text.trim().length < 2}>
          {busy ? t("wb.running") : t("vr.saveResponse")}
        </button>
        <OutcomeBox outcome={outcome} />
      </form>
    </details>
  );
}
