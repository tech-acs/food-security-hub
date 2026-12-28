"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useAuth, useI18n } from "../Providers";

/** EN/FR switch. A plain anchor: a full request lets proxy.ts persist the cookie and re-render server components. */
export function LocaleToggle() {
  const { locale, t } = useI18n();
  const pathname = usePathname();
  const search = useSearchParams();
  const params = new URLSearchParams(search?.toString() ?? "");
  const next = locale === "en" ? "fr" : "en";
  params.set("lang", next);
  return (
    <a className="header-btn" href={`${pathname}?${params.toString()}`} hrefLang={next} lang={next} aria-label={`${next.toUpperCase()} · ${t("lang.switch")}: ${t("lang.switchLabel")}`}>
      <span aria-hidden="true">{next.toUpperCase()}</span>
      <span className="header-btn__long" aria-hidden="true">
        {" "}
        · {t("lang.switch")}
      </span>
    </a>
  );
}

/** Role badge (links to the account page) and sign in / sign out. */
export function AuthStatus({ signInHref = "/signin" }: { signInHref?: string }) {
  const { t } = useI18n();
  const { auth, signOut } = useAuth();
  const router = useRouter();
  if (!auth) {
    return (
      <span className="auth-status">
        <span className="role-badge" title={t("auth.role")}>
          {t("auth.publicViewer")}
        </span>
        <Link className="header-btn" href={signInHref}>
          {t("auth.signIn")}
        </Link>
      </span>
    );
  }
  return (
    <span className="auth-status">
      <Link className="role-badge role-badge--signed" href="/account" title={`${t("auth.signedInAs")} ${auth.user.email} · ${t("account.title")}`}>
        <span className="visually-hidden">{t("auth.role")}: </span>
        {auth.user.role}
        <span className="role-badge__name"> · {auth.user.name}</span>
        {auth.user.must_change_password ? <span className="role-badge__flag"> !</span> : null}
      </Link>
      <button
        type="button"
        className="header-btn"
        onClick={() => {
          signOut();
          router.refresh(); // server-rendered, token-gated views (briefs, review) re-render signed out
        }}
      >
        {t("auth.signOut")}
      </button>
    </span>
  );
}
