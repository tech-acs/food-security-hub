"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { apiGet, apiRequest, type ApiResult } from "@/lib/api";
import type { AuthUser } from "@/lib/types";
import { fmtDateTime, na } from "@/lib/format";
import { useAuth, useI18n } from "../Providers";
import { FormStatus, useFailText } from "./FormStatus";
import { ProfileFields, type ProfileValues } from "./ProfileFields";
import "./account.css";

const MIN_PASSWORD = 10;

type Me = {
  id: string;
  name: string;
  email: string;
  role: string;
  is_admin: boolean;
  status: string;
  organization: string | null;
  country: string | null;
  gender: string | null;
  country_scope: string[] | null;
  can_access_restricted: boolean;
  must_change_password: boolean;
  created_at: string | null;
  last_login_at: string | null;
  password_changed_at: string | null;
  email_verified_at: string | null;
};

function safeNext(v: string | null): string | null {
  return v && v.startsWith("/") && !v.startsWith("//") ? v : null;
}

/** The signed-in user's own account: identity, permissions, profile, password and sessions. */
export function AccountPanel() {
  const { t } = useI18n();
  const { auth, signIn, signOut } = useAuth();
  const router = useRouter();
  const search = useSearchParams();
  const token = auth?.token ?? null;
  const [me, setMe] = useState<{ token: string; r: ApiResult<Me> } | null>(null);
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  useEffect(() => {
    if (!token) return;
    let live = true;
    apiGet<Me>("/api/v1/auth/profile", {}, token).then((r) => {
      if (live) setMe({ token, r });
    });
    return () => {
      live = false;
    };
  }, [token]);

  if (!auth || !token) {
    return (
      <p>
        <Link className="btn" href="/signin?next=/account">
          {t("auth.signIn")}
        </Link>
      </p>
    );
  }
  // Keep showing the same person's data while a fresh token (after "sign out everywhere else") reloads it.
  const info = me && me.r.ok && me.r.data.id === auth.user.id ? me.r.data : null;
  if (me && me.token === token && !me.r.ok && me.r.status === 401) {
    return (
      <div className="callout callout--warning" role="status">
        <p className="callout__title">{t("account.sessionEnded")}</p>
        <p>
          <button
            type="button"
            className="btn"
            onClick={async () => {
              await signOut();
              router.push("/signin?next=/account");
            }}
          >
            {t("auth.signIn")}
          </button>
        </p>
      </div>
    );
  }
  const forced = Boolean(auth.user.must_change_password || info?.must_change_password);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (next.length < MIN_PASSWORD) return setError(t("account.tooShort"));
    if (next !== confirm) return setError(t("account.mismatch"));
    setBusy(true);
    const r = await apiRequest<{ token: string; user: AuthUser }>("/api/v1/auth/password", {
      method: "POST",
      token,
      body: { current_password: current, new_password: next },
    });
    if (!r.ok) {
      setBusy(false);
      setError(r.status === 403 ? t("account.wrongCurrent") : `${r.message}${r.status ? ` (HTTP ${r.status})` : ""}`);
      return;
    }
    const kept = await signIn(r.data.token, r.data.user);
    setBusy(false);
    if (!kept) return setError(t("auth.sessionFailed"));
    setCurrent("");
    setNext("");
    setConfirm("");
    setDone(true);
    const to = safeNext(search.get("next"));
    if (forced && to) router.push(to);
  }

  return (
    <>
      {forced && !done ? (
        <div className="callout callout--warning" role="status">
          <span className="callout__icon" aria-hidden="true">
            !
          </span>
          <div>
            <p className="callout__title">{t("account.mustChange")}</p>
            <p>{t("account.mustChangeBody")}</p>
          </div>
        </div>
      ) : null}

      <section aria-labelledby="acct-who" className="card">
        <h2 id="acct-who">{t("account.you")}</h2>
        <dl className="kv">
          <dt>{t("users.name")}</dt>
          <dd>{auth.user.name}</dd>
          <dt>{t("auth.email")}</dt>
          <dd>{auth.user.email}</dd>
          <dt>{t("auth.role")}</dt>
          <dd>{info?.role ?? auth.user.role}</dd>
          <dt>{t("users.countries")}</dt>
          <dd>{info ? (info.country_scope ? info.country_scope.join(", ") : t("users.allCountries")) : "…"}</dd>
          <dt>{t("users.restricted")}</dt>
          <dd>{info ? (info.can_access_restricted ? t("common.yes") : t("common.no")) : "…"}</dd>
        </dl>
      </section>

      {info ? <ProfileSection key={info.id} info={info} token={token} /> : null}

      <section aria-labelledby="acct-pw" className="card">
        <h2 id="acct-pw">{t("account.changePassword")}</h2>
        <p className="small muted">{t("account.changeNote")}</p>
        <form onSubmit={submit}>
          <input type="text" autoComplete="username" value={auth.user.email} readOnly hidden />
          <div className="field">
            <label htmlFor="pw-current">{t("account.current")}</label>
            <input id="pw-current" type="password" autoComplete="current-password" required value={current} onChange={(e) => setCurrent(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="pw-new">{t("account.new")}</label>
            <input
              id="pw-new"
              type="password"
              autoComplete="new-password"
              required
              minLength={MIN_PASSWORD}
              aria-describedby="pw-new-hint"
              value={next}
              onChange={(e) => setNext(e.target.value)}
            />
            <p id="pw-new-hint" className="small muted">
              {t("account.minLength")}
            </p>
          </div>
          <div className="field">
            <label htmlFor="pw-confirm">{t("account.confirm")}</label>
            <input id="pw-confirm" type="password" autoComplete="new-password" required value={confirm} onChange={(e) => setConfirm(e.target.value)} />
          </div>
          <div aria-live="polite">
            {error ? (
              <p className="state state--error" role="alert">
                {error}
              </p>
            ) : done ? (
              <p className="callout" role="status">
                {t("account.changed")}
              </p>
            ) : null}
          </div>
          <button className="btn" type="submit" disabled={busy}>
            {busy ? t("auth.submitting") : t("account.changePassword")}
          </button>
        </form>
      </section>

      {info ? <SecuritySection info={info} token={token} /> : null}
    </>
  );
}

/** Name, organisation, country and gender. Email, role and permissions are changed only by an administrator. */
function ProfileSection({ info, token }: { info: Me; token: string }) {
  const { t } = useI18n();
  const { auth, updateUser } = useAuth();
  const fail = useFailText();
  const [name, setName] = useState(info.name);
  const [profile, setProfile] = useState<ProfileValues>({
    organization: info.organization ?? "",
    country: info.country ?? "",
    gender: info.gender ?? "",
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSaved(false);
    if (!name.trim()) return setError(t("acct.nameRequired"));
    setBusy(true);
    const r = await apiRequest<Me>("/api/v1/auth/profile", {
      method: "PATCH",
      token,
      body: { name: name.trim(), organization: profile.organization.trim(), country: profile.country, gender: profile.gender },
    });
    setBusy(false);
    if (!r.ok) return setError(fail(r));
    if (auth && auth.user.name !== r.data.name) updateUser({ ...auth.user, name: r.data.name });
    setSaved(true);
  }

  return (
    <section aria-labelledby="acct-profile" className="card">
      <h2 id="acct-profile">{t("acct.profile")}</h2>
      <p className="small muted">{t("acct.profileNote")}</p>
      <form className="acct-form" onSubmit={save}>
        <div className="field">
          <label htmlFor="pf-name">{t("users.name")}</label>
          <input id="pf-name" type="text" autoComplete="name" required maxLength={200} value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <ProfileFields idPrefix="pf" value={profile} onChange={setProfile} />
        <FormStatus error={error} done={saved ? <p>{t("acct.profileSaved")}</p> : null} />
        <button className="btn" type="submit" disabled={busy}>
          {busy ? t("acct.sending") : t("acct.profileSave")}
        </button>
      </form>
    </section>
  );
}

/** When the account was last used and secured, and "sign out everywhere else". */
function SecuritySection({ info, token }: { info: Me; token: string }) {
  const { locale, t } = useI18n();
  const { signIn } = useAuth();
  const fail = useFailText();
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const when = (v: string | null) => (v ? fmtDateTime(v, locale) : na(locale));

  async function signOutOthers() {
    setBusy(true);
    setError(null);
    const r = await apiRequest<{ token: string; user: AuthUser }>("/api/v1/auth/logout-all", { method: "POST", token });
    const kept = r.ok && (await signIn(r.data.token, r.data.user));
    setBusy(false);
    setAsking(false);
    if (!r.ok) return setError(fail(r));
    if (!kept) return setError(t("auth.sessionFailed")); // otherwise this browser stays signed in with a fresh session
    setDone(true);
  }

  return (
    <section aria-labelledby="acct-sec" className="card">
      <h2 id="acct-sec">{t("acct.security")}</h2>
      <dl className="kv">
        <dt>{t("acct.lastSignIn")}</dt>
        <dd>{when(info.last_login_at)}</dd>
        <dt>{t("acct.passwordChanged")}</dt>
        <dd>{info.password_changed_at ? when(info.password_changed_at) : t("acct.never")}</dd>
        <dt>{t("acct.emailConfirmed")}</dt>
        <dd>{info.email_verified_at ? when(info.email_verified_at) : t("acct.notConfirmed")}</dd>
        <dt>{t("acct.created")}</dt>
        <dd>{when(info.created_at)}</dd>
      </dl>
      <h3>{t("acct.otherSessions")}</h3>
      <p className="small muted">{t("acct.otherSessionsNote")}</p>
      {asking ? (
        <div className="acct-confirm" role="group" aria-label={t("acct.otherSessions")}>
          <span>{t("acct.otherSessionsConfirm")}</span>
          <button type="button" className="btn" onClick={signOutOthers} disabled={busy}>
            {busy ? t("acct.sending") : t("acct.otherSessionsYes")}
          </button>
          <button type="button" className="btn btn--secondary" onClick={() => setAsking(false)} disabled={busy}>
            {t("acct.cancel")}
          </button>
        </div>
      ) : (
        <button type="button" className="btn btn--secondary" onClick={() => { setDone(false); setAsking(true); }}>
          {t("acct.otherSessionsButton")}
        </button>
      )}
      <FormStatus error={error} done={done ? <p>{t("acct.otherSessionsDone")}</p> : null} />
    </section>
  );
}
