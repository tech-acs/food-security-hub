"use client";

import Link from "next/link";
import { useState } from "react";
import { apiRequest } from "@/lib/api";
import { useI18n } from "../Providers";
import { FormStatus, useFailText } from "./FormStatus";
import { useUrlToken } from "./useUrlToken";
import "./account.css";
import { baseLocale } from "@/lib/i18n";

/**
 * Confirm an address from the emailed link. The person presses a button rather than the page confirming on load,
 * so a mail scanner that opens links cannot confirm an address on someone's behalf.
 */
export function VerifyEmail() {
  const { locale, t } = useI18n();
  const fail = useFailText();
  const token = useUrlToken();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [email, setEmail] = useState("");
  const [resent, setResent] = useState(false);

  async function confirm() {
    setBusy(true);
    setError(null);
    const r = await apiRequest<{ ok: boolean; status: string }>("/api/v1/auth/verify-email", {
      method: "POST",
      body: { token },
    });
    setBusy(false);
    if (!r.ok) return setError(fail(r));
    setStatus(r.data.status);
  }

  async function resend(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    const r = await apiRequest("/api/v1/auth/verify-email/resend", {
      method: "POST",
      body: { email: email.trim(), language: baseLocale(locale) },
    });
    setBusy(false);
    if (!r.ok) return setError(fail(r));
    setError(null);
    setResent(true);
  }

  if (status) {
    return (
      <div className="callout" role="status">
        <div>
          <p className="callout__title">{t("acct.confirmed")}</p>
          <p>{status === "active" ? t("acct.confirmedActive") : t("acct.confirmedPending")}</p>
          {status === "active" ? (
            <p>
              <Link className="btn" href="/signin">
                {t("auth.signIn")}
              </Link>
            </p>
          ) : null}
        </div>
      </div>
    );
  }

  return (
    <div className="acct-stack">
      {token ? (
        <div>
          <p>{t("acct.confirmIntro")}</p>
          <button type="button" className="btn" onClick={confirm} disabled={busy}>
            {busy ? t("acct.sending") : t("acct.confirmButton")}
          </button>
        </div>
      ) : (
        <p>{t("acct.noToken")}</p>
      )}
      <FormStatus error={error} />
      {error || !token ? (
        <form className="acct-form card" onSubmit={resend}>
          <h2>{t("acct.resendTitle")}</h2>
          <div className="field">
            <label htmlFor="ve-email">{t("auth.email")}</label>
            <input id="ve-email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </div>
          <FormStatus error={null} done={resent ? <p>{t("acct.neutralSent")}</p> : null} />
          <button type="submit" className="btn btn--secondary" disabled={busy}>
            {t("acct.resendButton")}
          </button>
        </form>
      ) : null}
    </div>
  );
}
