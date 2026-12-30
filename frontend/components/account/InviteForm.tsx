"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { apiRequest, type ApiResult } from "@/lib/api";
import type { AuthUser } from "@/lib/types";
import { useAuth, useI18n } from "../Providers";
import { FormStatus, useFailText } from "./FormStatus";
import { EMPTY_PROFILE, ProfileFields, profileBody, type ProfileValues } from "./ProfileFields";
import { useUrlToken } from "./useUrlToken";
import "./account.css";
import { baseLocale } from "@/lib/i18n";

const MIN_PASSWORD = 10;
type Invitation = { email: string; role: string; expires_at: string };

/** Accept an invitation: the secret link and the invited address together create an active account. */
export function InviteForm() {
  const { t } = useI18n();
  const token = useUrlToken();
  const [check, setCheck] = useState<{ token: string; r: ApiResult<Invitation> } | null>(null);

  useEffect(() => {
    if (!token) return;
    let live = true;
    apiRequest<Invitation>("/api/v1/auth/invitation", { method: "POST", body: { token } }).then((r) => {
      if (live) setCheck({ token, r });
    });
    return () => {
      live = false;
    };
  }, [token]);

  if (!token) return <p>{t("acct.inviteNoToken")}</p>;
  if (!check) {
    return (
      <div className="state state--loading" role="status">
        <span className="spinner" aria-hidden="true" />
        {t("state.loading")}
      </div>
    );
  }
  if (!check.r.ok) {
    return (
      <div className="callout callout--warning" role="alert">
        <div>
          <p className="callout__title">{t("acct.inviteInvalid")}</p>
          <p>{check.r.status === null ? t("state.apiDown") : check.r.message}</p>
          <p className="small">
            <Link href="/signin">{t("auth.signIn")}</Link> · <Link href="/register">{t("acct.requestAccess")}</Link>
          </p>
        </div>
      </div>
    );
  }
  return <AcceptForm token={token} invitation={check.r.data} />;
}

function AcceptForm({ token, invitation }: { token: string; invitation: Invitation }) {
  const { locale, t } = useI18n();
  const { signIn } = useAuth();
  const router = useRouter();
  const fail = useFailText();
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [profile, setProfile] = useState<ProfileValues>(EMPTY_PROFILE);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (email.trim().toLowerCase() !== invitation.email) return setError(t("acct.inviteEmailMismatch"));
    if (password.length < MIN_PASSWORD) return setError(t("account.tooShort"));
    if (password !== confirm) return setError(t("account.mismatch"));
    setBusy(true);
    const r = await apiRequest<{ token: string; user: AuthUser }>("/api/v1/auth/register-invited", {
      method: "POST",
      body: { token, email: email.trim(), name: name.trim(), password, language: baseLocale(locale), ...profileBody(profile) },
    });
    const kept = r.ok && (await signIn(r.data.token, r.data.user));
    setBusy(false);
    if (!r.ok) return setError(fail(r));
    if (!kept) return setError(t("auth.sessionFailed"));
    router.push("/account");
  }

  return (
    <form className="acct-form" onSubmit={submit}>
      <div className="callout callout--info">
        <div>
          <p>
            {t("acct.inviteFor")} <strong>{invitation.email}</strong> · {t("auth.role")}: <strong>{invitation.role}</strong>
          </p>
          <p className="small">{t("acct.inviteEmailNote")}</p>
        </div>
      </div>
      <div className="field">
        <label htmlFor="iv-email">{t("auth.email")}</label>
        <input id="iv-email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="iv-name">{t("users.name")}</label>
        <input id="iv-name" type="text" autoComplete="name" required maxLength={200} value={name} onChange={(e) => setName(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="iv-pw">{t("auth.password")}</label>
        <input
          id="iv-pw"
          type="password"
          autoComplete="new-password"
          required
          minLength={MIN_PASSWORD}
          aria-describedby="iv-pw-hint"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <p id="iv-pw-hint" className="acct-hint">
          {t("account.minLength")}
        </p>
      </div>
      <div className="field">
        <label htmlFor="iv-pw2">{t("acct.passwordAgain")}</label>
        <input id="iv-pw2" type="password" autoComplete="new-password" required value={confirm} onChange={(e) => setConfirm(e.target.value)} />
      </div>
      <ProfileFields idPrefix="iv" value={profile} onChange={setProfile} />
      <FormStatus error={error} />
      <button className="btn" type="submit" disabled={busy}>
        {busy ? t("acct.sending") : t("acct.inviteCreate")}
      </button>
    </form>
  );
}
