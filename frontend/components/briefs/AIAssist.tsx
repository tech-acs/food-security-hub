"use client";

import { useEffect, useState } from "react";
import { apiGet, apiRequest } from "@/lib/api";
import { fmtInt, fmtNumber } from "@/lib/format";
import type { AIRequestRow, AIStatus, ClaimCheck } from "@/lib/types";
import { useI18n } from "../Providers";
import { OutcomeBox, type Outcome } from "../m5common";
import { ClaimCheckBox } from "./ClaimCheckBox";

type Task = "draft" | "explain" | "translate" | "questions";
const TASKS: Task[] = ["draft", "explain", "translate", "questions"];

function List({ title, items }: { title: string; items?: string[] }) {
  if (!items?.length) return null;
  return (
    <>
      <h4>{title}</h4>
      <ul className="small">
        {items.map((x, i) => (
          <li key={i}>{x}</li>
        ))}
      </ul>
    </>
  );
}

/**
 * Optional AI assistance for the current brief version. The model only sees the frozen evidence pack's claims;
 * every output is a proposal with an automated claim check. A person applies a passing findings draft (a normal
 * new version that still needs human review) or ignores it. With AI not configured, this explains that the
 * manual workflow is unaffected.
 */
export function AIAssist({ briefId, token, onApplied }: { briefId: string; token: string; onApplied: (m: string, c?: ClaimCheck) => void }) {
  const { locale, t } = useI18n();
  const [status, setStatus] = useState<AIStatus | null>(null);
  const [task, setTask] = useState<Task>("draft");
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const [result, setResult] = useState<AIRequestRow | null>(null);

  useEffect(() => {
    let live = true;
    apiGet<AIStatus>("/api/v1/ai/status", undefined, token)
      .then((r) => {
        if (live && r.ok) setStatus(r.data);
      })
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [token]);

  if (!status) return null;
  if (!status.enabled) {
    return (
      <div className="action-block">
        <h3>{t("ai.title")}</h3>
        <p className="small muted">{t("ai.off")}</p>
      </div>
    );
  }

  async function run(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setOutcome(null);
    setResult(null);
    const res = await apiRequest<AIRequestRow>(`/api/v1/briefs/${encodeURIComponent(briefId)}/ai`, {
      method: "POST",
      token,
      body: { task, locale: task === "translate" ? (locale === "fr" ? "en" : "fr") : null },
      timeoutMs: 180000,
    });
    setBusy(false);
    if (!res.ok) return setOutcome({ ok: false, status: res.status, message: res.message });
    setResult(res.data);
    if (res.data.status !== "succeeded") setOutcome({ ok: false, status: null, message: res.data.error ?? res.data.status });
  }

  async function apply() {
    if (!result) return;
    setBusy(true);
    const res = await apiRequest<{ version: number; claim_check: ClaimCheck }>(`/api/v1/ai-requests/${encodeURIComponent(result.id)}/apply`, {
      method: "POST",
      token,
      body: {},
    });
    setBusy(false);
    if (!res.ok) return setOutcome({ ok: false, status: res.status, message: res.message });
    setResult(null);
    onApplied(`${t("ai.applied")} v${res.data.version}`, res.data.claim_check);
  }

  const p = result?.proposal;
  const passed = !!result?.claim_check?.passed;
  return (
    <form className="action-block ai-assist" onSubmit={run}>
      <h3>{t("ai.title")}</h3>
      <p className="small muted">{t("ai.intro")}</p>
      <label className="field">
        <span>{t("ai.task")}</span>
        <select value={task} onChange={(e) => setTask(e.target.value as Task)}>
          {TASKS.map((x) => (
            <option key={x} value={x}>
              {t(`ai.task.${x}`)}
            </option>
          ))}
        </select>
      </label>
      <button className="btn btn--secondary" type="submit" disabled={busy}>
        {busy ? t("ai.running") : t("ai.run")}
      </button>
      <p className="small muted">
        {status.model} · {t("ai.usage")}: {fmtInt(status.usage?.tokens ?? 0, locale)} / {fmtInt(status.limits.monthly_tokens, locale)}{" "}
        {t("ai.tokens")}
      </p>
      <OutcomeBox outcome={outcome} />
      {result && result.status === "succeeded" && p ? (
        <div className="ai-proposal" aria-live="polite">
          <p className="tag tag--experimental">{t("ai.proposal")}</p>
          <p className="small muted">
            {result.served_model ?? result.model} · {result.prompt_version} · {fmtInt(result.usage.input_tokens + result.usage.output_tokens, locale)}{" "}
            {t("ai.tokens")} · ≈ ${fmtNumber(result.usage.cost_usd, locale, 4)}
          </p>
          <ClaimCheckBox check={result.claim_check} t={t} locale={locale} headingLevel={4} explain />
          {p.sections && result.task === "draft" ? (
            <>
              <h4>{t("ai.newFindings")}</h4>
              <div className="ai-text">{p.sections.find((s) => s.key === "findings")?.body}</div>
            </>
          ) : null}
          {p.sections && result.task === "translate"
            ? p.sections.map((s) => (
                <div key={s.key}>
                  <h4>{s.heading}</h4>
                  <div className="ai-text">{s.body}</div>
                </div>
              ))
            : null}
          {p.explanation ? <div className="ai-text">{p.explanation}</div> : null}
          {p.questions?.length ? (
            <ol className="small">
              {p.questions.map((q, i) => (
                <li key={i}>
                  <strong>{q.question}</strong> {q.why} {q.claim_ids.length ? <code>{q.claim_ids.join(", ")}</code> : null}
                </li>
              ))}
            </ol>
          ) : null}
          <List title={t("ai.missing")} items={p.missing_evidence} />
          <List title={t("ai.conflicts")} items={p.conflicts} />
          <List title={t("ai.reviewerNotes")} items={p.reviewer_notes} />
          <List title={t("ai.dropped")} items={p.claims_no_longer_cited} />
          {result.task === "draft" ? (
            <>
              <button className="btn" type="button" onClick={apply} disabled={busy || !passed}>
                {t("ai.apply")}
              </button>
              <p className="small muted">{passed ? t("ai.applyHint") : t("ai.cannotApply")}</p>
            </>
          ) : (
            <p className="small muted">{t("ai.copyHint")}</p>
          )}
        </div>
      ) : null}
    </form>
  );
}
