"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { apiGet, apiRequest, type ApiResult } from "@/lib/api";
import type { AuthUser } from "@/lib/types";
import { useAuth, useI18n } from "../Providers";

const MIN_PASSWORD = 10;

type Me = {
  id: string | null;
  name: string;
  email: string | null;
  role: string;
  authenticated: boolean;
  country_scope: string[] | null;
  can_access_restricted: boolean;
  must_change_password: boolean;
};

function safeNext(v: string | null): string | null {
  return v && v.startsWith("/") && !v.startsWith("//") ? v : null;
}

/** The signed-in user's own account: identity, permissions and password change. */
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
    apiGet<Me>("/api/v1/auth/me", {}, token).then((r) => {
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
  const info = me && me.token === token && me.r.ok ? me.r.data : null;
  if (me && me.token === token && !me.r.ok && me.r.status === 401) {
    return (
      <div className="callout callout--warning" role="status">
        <p className="callout__title">{t("account.sessionEnded")}</p>
        <p>
          <button
            type="button"
            className="btn"
            onClick={() => {
              signOut();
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
    setBusy(false);
    if (!r.ok) {
      setError(r.status === 403 ? t("account.wrongCurrent") : `${r.message}${r.status ? ` (HTTP ${r.status})` : ""}`);
      return;
    }
    signIn({ token: r.data.token, user: r.data.user });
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
    </>
  );
}
