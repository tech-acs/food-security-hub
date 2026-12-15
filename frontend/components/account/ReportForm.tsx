"use client";

import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { apiRequest } from "@/lib/api";
import { useI18n } from "../Providers";
import { FormStatus, useFailText } from "./FormStatus";
import { Honeypot } from "./Honeypot";
import "./account.css";

const CATEGORIES = [
  ["data", "acct.report.cat.data"],
  ["map", "acct.report.cat.map"],
  ["page", "acct.report.cat.page"],
  ["account", "acct.report.cat.account"],
  ["other", "acct.report.cat.other"],
] as const;

/** Report a problem (a defect) or give feedback. Feedback is not counted as an open problem. */
export function ReportForm() {
  const { t } = useI18n();
  const fail = useFailText();
  const search = useSearchParams();
  const [kind, setKind] = useState<"defect" | "feedback">(() => (search.get("kind") === "feedback" ? "feedback" : "defect"));
  const [category, setCategory] = useState("");
  const [message, setMessage] = useState("");
  const [page, setPage] = useState(() => (search.get("page") ?? "").slice(0, 500));
  const [email, setEmail] = useState("");
  const [website, setWebsite] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (message.trim().length < 5) return setError(t("acct.report.tooShort"));
    setBusy(true);
    const r = await apiRequest("/api/v1/issues/report", {
      method: "POST",
      body: { kind, category: category || null, message: message.trim(), page: page.trim() || null, email: email.trim() || null, website },
    });
    setBusy(false);
    if (!r.ok) return setError(fail(r));
    setMessage("");
    setSent(true);
  }

  if (sent) {
    return (
      <div className="callout" role="status">
        <div>
          <p className="callout__title">{t("acct.report.thanks")}</p>
          <p>{kind === "defect" ? t("acct.report.thanksDefect") : t("acct.report.thanksFeedback")}</p>
          <p>
            <button type="button" className="btn btn--secondary" onClick={() => setSent(false)}>
              {t("acct.report.another")}
            </button>
          </p>
        </div>
      </div>
    );
  }

  return (
    <form className="acct-form" onSubmit={submit}>
      <Honeypot value={website} onChange={setWebsite} />
      <fieldset>
        <legend>{t("acct.report.kind")}</legend>
        <div className="acct-radio">
          <label>
            <input type="radio" name="kind" value="defect" checked={kind === "defect"} onChange={() => setKind("defect")} />
            {t("acct.report.defect")}
          </label>
          <label>
            <input type="radio" name="kind" value="feedback" checked={kind === "feedback"} onChange={() => setKind("feedback")} />
            {t("acct.report.feedback")}
          </label>
        </div>
      </fieldset>
      <div className="field">
        <label htmlFor="rep-cat">{t("acct.report.category")}</label>
        <select id="rep-cat" value={category} onChange={(e) => setCategory(e.target.value)}>
          <option value="">{t("acct.notStated")}</option>
          {CATEGORIES.map(([v, key]) => (
            <option key={v} value={v}>
              {t(key)}
            </option>
          ))}
        </select>
      </div>
      <div className="field">
        <label htmlFor="rep-msg">{kind === "defect" ? t("acct.report.whatHappened") : t("acct.report.yourFeedback")}</label>
        <textarea id="rep-msg" required minLength={5} maxLength={4000} aria-describedby="rep-msg-hint" value={message} onChange={(e) => setMessage(e.target.value)} />
        <p id="rep-msg-hint" className="acct-hint">
          {kind === "defect" ? t("acct.report.defectHint") : t("acct.report.noPersonal")}
        </p>
      </div>
      <div className="field">
        <label htmlFor="rep-page">{t("acct.report.page")}</label>
        <input id="rep-page" type="text" maxLength={500} value={page} onChange={(e) => setPage(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="rep-email">{t("acct.report.email")}</label>
        <input id="rep-email" type="email" autoComplete="email" maxLength={200} aria-describedby="rep-email-hint" value={email} onChange={(e) => setEmail(e.target.value)} />
        <p id="rep-email-hint" className="acct-hint">
          {t("acct.report.emailHint")}
        </p>
      </div>
      <FormStatus error={error} />
      <button className="btn" type="submit" disabled={busy}>
        {busy ? t("acct.sending") : t("acct.report.send")}
      </button>
    </form>
  );
}
