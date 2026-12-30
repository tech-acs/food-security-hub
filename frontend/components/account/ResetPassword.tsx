"use client";

import Link from "next/link";
import { useState } from "react";
import { apiRequest } from "@/lib/api";
import { useAuth, useI18n } from "../Providers";
import { FormStatus, useFailText } from "./FormStatus";
import { useUrlToken } from "./useUrlToken";
import "./account.css";
import { baseLocale } from "@/lib/i18n";

const MIN_PASSWORD = 10;

/** Without a token: ask for a reset link (same answer for every address). With one: choose a new password. */
export function ResetPassword() {
  const token = useUrlToken();
  return token ? <ChooseNew token={token} /> : <AskForLink />;
}

function AskForLink() {
  const { locale, t } = useI18n();
  const fail = useFailText();
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const r = await apiRequest("/api/v1/auth/password-reset/request", {
      method: "POST",
      body: { email: email.trim(), language: baseLocale(locale) },
    });
    setBusy(false);
    if (!r.ok) return setError(fail(r));
    setSent(true);
  }

  return (
    <form className="acct-form" onSubmit={submit}>
      <p>{t("acct.resetIntro")}</p>
      <div className="field">
        <label htmlFor="rp-email">{t("auth.email")}</label>
        <input id="rp-email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
      </div>
      <FormStatus error={error} done={sent ? <p>{t("acct.resetSent")}</p> : null} />
      <button className="btn" type="submit" disabled={busy}>
        {busy ? t("acct.sending") : t("acct.resetSend")}
      </button>
    </form>
  );
}

function ChooseNew({ token }: { token: string }) {
  const { t } = useI18n();
  const { signOut, auth } = useAuth();
  const fail = useFailText();
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (password.length < MIN_PASSWORD) return setError(t("account.tooShort"));
    if (password !== confirm) return setError(t("account.mismatch"));
    setBusy(true);
    const r = await apiRequest("/api/v1/auth/password-reset/confirm", {
      method: "POST",
      body: { token, new_password: password },
    });
    setBusy(false);
    if (!r.ok) return setError(fail(r));
    setPassword("");
    setConfirm("");
    if (auth) await signOut(); // every session of the account has ended, this one included
    setDone(true);
  }

  if (done) {
    return (
      <div className="callout" role="status">
        <div>
          <p className="callout__title">{t("acct.resetDone")}</p>
          <p>{t("acct.resetDoneBody")}</p>
          <p>
            <Link className="btn" href="/signin">
              {t("auth.signIn")}
            </Link>
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="acct-stack">
    <form className="acct-form" onSubmit={submit}>
      <div className="field">
        <label htmlFor="rp-new">{t("account.new")}</label>
        <input
          id="rp-new"
          type="password"
          autoComplete="new-password"
          required
          minLength={MIN_PASSWORD}
          aria-describedby="rp-new-hint"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <p id="rp-new-hint" className="acct-hint">
          {t("account.minLength")}
        </p>
      </div>
      <div className="field">
        <label htmlFor="rp-new2">{t("account.confirm")}</label>
        <input id="rp-new2" type="password" autoComplete="new-password" required value={confirm} onChange={(e) => setConfirm(e.target.value)} />
      </div>
      <p className="acct-hint">{t("acct.resetSessionsNote")}</p>
      <FormStatus error={error} />
      <button className="btn" type="submit" disabled={busy}>
        {busy ? t("acct.sending") : t("acct.resetSave")}
      </button>
    </form>
    {error ? (
      <section className="card" aria-labelledby="rp-again">
        <h2 id="rp-again">{t("acct.resetAgain")}</h2>
        <AskForLink />
      </section>
    ) : null}
    </div>
  );
}
