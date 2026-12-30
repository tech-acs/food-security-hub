"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { apiRequest } from "@/lib/api";
import type { AuthUser } from "@/lib/types";
import { useAuth, useI18n } from "./Providers";

function safeNext(v: string | null): string {
  // Same-site paths only: "//host" and "/\\host" are both read by browsers as another site.
  return v && v.startsWith("/") && !v.startsWith("//") && !v.startsWith("/\\") && v !== "/" ? v : "/overview";
}

export function SignInForm() {
  const { t } = useI18n();
  const { auth, signIn, signOut } = useAuth();
  const router = useRouter();
  const search = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ title: string; detail: string } | null>(null);

  if (auth) {
    return (
      <div>
        <p>
          {t("auth.signedInAs")} <strong>{auth.user.name}</strong> ({auth.user.email}) · {t("auth.role")}:{" "}
          <strong>{auth.user.role}</strong>
        </p>
        <p className="actions">
          <Link className="btn" href="/account">
            {t("account.title")}
          </Link>{" "}
          <button type="button" className="btn btn--secondary" onClick={() => void signOut()}>
            {t("auth.signOut")}
          </button>
        </p>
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
    const kept = res.ok && (await signIn(res.data.token, res.data.user));
    setBusy(false);
    if (!res.ok) {
      // 403 = the right password on an account that cannot sign in yet (address unconfirmed, awaiting approval)
      // or any more (disabled): the API's own sentence says which, so it is shown as is.
      setError(
        res.status === 403
          ? { title: t("acct.signinBlocked"), detail: res.message }
          : { title: t("auth.invalid"), detail: res.status === null ? `${t("state.apiDown")} ${res.message}` : `${res.message} (HTTP ${res.status})` },
      );
      return;
    }
    if (!kept) return setError({ title: t("auth.sessionFailed"), detail: "" });
    setPassword("");
    const to = safeNext(search.get("next"));
    // A temporary password (new account or reset) must be replaced before anything else.
    router.push(res.data.user.must_change_password ? `/account?next=${encodeURIComponent(to)}` : to);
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
              <p className="state__title">{error.title}</p>
              <p className="state__detail">{error.detail}</p>
            </div>
          </div>
        ) : null}
      </div>
      <button className="btn" type="submit" disabled={busy}>
        {busy ? t("auth.submitting") : t("auth.submit")}
      </button>
      <p className="small">
        <Link href="/reset-password">{t("acct.forgot")}</Link>
        {" · "}
        <Link href="/register">{t("acct.requestAccess")}</Link>
      </p>
    </form>
  );
}
