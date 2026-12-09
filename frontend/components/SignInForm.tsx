"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { apiRequest } from "@/lib/api";
import type { AuthUser } from "@/lib/types";
import { useAuth, useI18n } from "./Providers";

function safeNext(v: string | null): string {
  return v && v.startsWith("/") && !v.startsWith("//") ? v : "/";
}

export function SignInForm() {
  const { t } = useI18n();
  const { auth, signIn, signOut } = useAuth();
  const router = useRouter();
  const search = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (auth) {
    return (
      <div>
        <p>
          {t("auth.signedInAs")} <strong>{auth.user.name}</strong> ({auth.user.email}) — {t("auth.role")}:{" "}
          <strong>{auth.user.role}</strong>
        </p>
        <button type="button" className="btn btn--secondary" onClick={signOut}>
          {t("auth.signOut")}
        </button>
      </div>
    );
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const res = await apiRequest<{ token: string; user: AuthUser }>("/api/v1/auth/login", {
      method: "POST",
      body: { email, password },
    });
    setBusy(false);
    if (!res.ok) {
      setError(res.status === null ? `${t("state.apiDown")} ${res.message}` : `${res.message} (HTTP ${res.status})`);
      return;
    }
    signIn({ token: res.data.token, user: res.data.user });
    setPassword("");
    router.push(safeNext(search.get("next")));
  }

  return (
    <form onSubmit={submit} noValidate={false}>
      <div className="field">
        <label htmlFor="si-email">{t("auth.email")}</label>
        <input id="si-email" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="si-pw">{t("auth.password")}</label>
        <input
          id="si-pw"
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
      </div>
      <div aria-live="assertive">
        {error ? (
          <div className="state state--error" role="alert">
            <span className="state__icon" aria-hidden="true">
              ✕
            </span>
            <div>
              <p className="state__title">{t("auth.invalid")}</p>
              <p className="state__detail">{error}</p>
            </div>
          </div>
        ) : null}
      </div>
      <button className="btn" type="submit" disabled={busy}>
        {busy ? t("auth.submitting") : t("auth.submit")}
      </button>
    </form>
  );
}
