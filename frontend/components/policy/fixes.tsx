"use client";

import { createContext, useContext, useState } from "react";
import { apiRequest } from "@/lib/api";
import type { MessageKey } from "@/lib/i18n";
import { fill } from "@/lib/m1";
import type { FixProposal } from "@/lib/policy-brief";
import { useI18n } from "../Providers";
import { OutcomeBox, type Outcome } from "../m5common";

/** What the "fix" buttons of the check lines do. Absent where the brief cannot be edited. */
export type Fixing = {
  ai: boolean;
  /** The checks being corrected now, or `rebuild`. */
  busy: string | null;
  run: (checks: string[]) => void;
  rebuild: () => void;
  /** Why the evidence cannot be rebuilt now. */
  blocked: string | null;
};
export const FixContext = createContext<Fixing | null>(null);
export const useFixing = () => useContext(FixContext);

/** True from a save until the page shows what was saved. */
export const SettlingContext = createContext(false);
export const useSettling = () => useContext(SettlingContext);

export type FixRun = { request: string; proposal: FixProposal };

/** The proposed corrections: each beside the present text, editable, and saved only when a person accepts. */
export function FixReview({ run, version, base, token, name, onClose, onSaved }: { run: FixRun; version: number; base: string; token: string; name: (target: string) => string; onClose: () => void; onSaved: (r: { version: number; claim_check: { passed: boolean } }) => void }) {
  const { t } = useI18n();
  const { changes, explanation, open, dropped } = run.proposal;
  const settling = useSettling();
  const [texts, setTexts] = useState(() => changes.map((c) => c.text));
  const [use, setUse] = useState(() => changes.map(() => true));
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const title = (id: string) => t(`pb.k.${id}` as MessageKey);
  const chosen = changes.map((c, i) => ({ target: c.target, text: texts[i] })).filter((_, i) => use[i]);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setOutcome(null);
    const r = await apiRequest<{ version: number; claim_check: { passed: boolean } }>(`${base}/fix`, { method: "PUT", token, body: { base_version: version, request_id: run.request, changes: chosen }, timeoutMs: 60000 });
    setBusy(false);
    if (r.ok) onSaved(r.data);
    else setOutcome({ ok: false, status: r.status, message: r.message });
  }

  return (
    <form className="pb-fix" id="pb-fix" tabIndex={-1} aria-labelledby="pb-fix-h" onSubmit={save}>
      <h4 id="pb-fix-h">{t("pb.fix.title")}</h4>
      {changes.length ? (
        <>
          <p className="small">{explanation}</p>
          <p className="small muted">{t("pb.fix.intro")}</p>
        </>
      ) : (
        <p>{t("pb.fix.nothing")}</p>
      )}
      {changes.map((c, i) => (
        <fieldset key={c.target} className="pb-rec">
          <legend>{name(c.target)}</legend>
          <div className="pb-pair">
            <div>
              <p className="small muted">{t("pb.fix.before")}</p>
              <div className="pb-fix__before">{c.before || "—"}</div>
            </div>
            <div className="field">
              <label htmlFor={`pbx-${i}`}>{t("pb.fix.after")}</label>
              <textarea
                id={`pbx-${i}`}
                rows={Math.min(14, Math.max(3, Math.ceil(c.text.length / 60) + c.text.split("\n").length - 1))}
                value={texts[i]}
                disabled={!use[i]}
                onChange={(e) => setTexts(texts.map((x, j) => (j === i ? e.target.value : x)))}
              />
            </div>
          </div>
          <label className="inline-check">
            <input type="checkbox" checked={use[i]} onChange={(e) => setUse(use.map((x, j) => (j === i ? e.target.checked : x)))} />
            {t("pb.fix.use")}
          </label>
        </fieldset>
      ))}
      {open.length ? (
        <p className="small">
          {t("pb.fix.open")} {open.map(title).join("; ")}
        </p>
      ) : null}
      {dropped.length ? (
        <>
          <p className="small">{t("pb.ai.dropped")}</p>
          <ul className="small">
            {dropped.map((d, i) => (
              <li key={i}>
                <strong>{name(d.item)}</strong>: {d.reasons.join("; ")}
              </li>
            ))}
          </ul>
        </>
      ) : null}
      <div className="btn-row">
        {changes.length ? (
          <button type="submit" className="btn" disabled={busy || settling || !chosen.length}>
            {busy ? t("pb.saving") : fill(t("pb.fix.accept"), { n: chosen.length })}
          </button>
        ) : null}
        <button type="button" className="btn btn--secondary" disabled={busy} onClick={onClose}>
          {t(changes.length ? "pb.fix.discard" : "pb.fix.close")}
        </button>
      </div>
      <OutcomeBox outcome={outcome} />
    </form>
  );
}
