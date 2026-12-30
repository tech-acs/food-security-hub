"use client";

import Link from "next/link";
import { useState } from "react";
import { apiRequest } from "@/lib/api";
import { useAuth, useI18n } from "../Providers";
import { FormStatus, useFailText } from "./FormStatus";
import { Honeypot } from "./Honeypot";
import { EMPTY_PROFILE, ProfileFields, profileBody, type ProfileValues } from "./ProfileFields";
import "./account.css";
import { baseLocale } from "@/lib/i18n";

const MIN_PASSWORD = 10;

/** Request access: the account starts pending; the owner confirms the address, then an administrator approves. */
export function RegisterForm() {
  const { locale, t } = useI18n();
  const { auth } = useAuth();
  const fail = useFailText();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [profile, setProfile] = useState<ProfileValues>(EMPTY_PROFILE);
  const [website, setWebsite] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);

  if (auth) {
    return (
      <p>
        {t("acct.alreadySignedIn")} <Link href="/account">{t("account.title")}</Link>
      </p>
    );
  }
  if (sent) {
    return (
      <div className="callout callout--info" role="status">
        <div>
          <p className="callout__title">{t("acct.checkEmail")}</p>
          <p>{t("acct.registerSent")}</p>
          <p className="small">{t("acct.registerSentHint")}</p>
        </div>
      </div>
    );
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (password.length < MIN_PASSWORD) return setError(t("account.tooShort"));
    if (password !== confirm) return setError(t("account.mismatch"));
    setBusy(true);
    const r = await apiRequest("/api/v1/auth/register", {
      method: "POST",
      body: { name: name.trim(), email: email.trim(), password, language: baseLocale(locale), website, ...profileBody(profile) },
    });
    setBusy(false);
    if (!r.ok) return setError(fail(r));
    setPassword("");
    setConfirm("");
    setSent(true);
  }

  return (
    <form className="acct-form" onSubmit={submit}>
      <Honeypot value={website} onChange={setWebsite} />
      <div className="field">
        <label htmlFor="rg-name">{t("users.name")}</label>
        <input id="rg-name" type="text" autoComplete="name" required maxLength={200} value={name} onChange={(e) => setName(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="rg-email">{t("auth.email")}</label>
        <input id="rg-email" type="email" autoComplete="email" required maxLength={200} value={email} onChange={(e) => setEmail(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="rg-pw">{t("auth.password")}</label>
        <input
          id="rg-pw"
          type="password"
          autoComplete="new-password"
          required
          minLength={MIN_PASSWORD}
          aria-describedby="rg-pw-hint"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <p id="rg-pw-hint" className="acct-hint">
          {t("account.minLength")}
        </p>
      </div>
      <div className="field">
        <label htmlFor="rg-pw2">{t("acct.passwordAgain")}</label>
        <input id="rg-pw2" type="password" autoComplete="new-password" required value={confirm} onChange={(e) => setConfirm(e.target.value)} />
      </div>
      <ProfileFields idPrefix="rg" value={profile} onChange={setProfile} />
      <FormStatus error={error} />
      <button className="btn" type="submit" disabled={busy}>
        {busy ? t("acct.sending") : t("acct.requestAccess")}
      </button>
    </form>
  );
}
