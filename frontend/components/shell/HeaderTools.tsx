"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useRef } from "react";
import { LOCALES, LOCALE_NAMES, textDirection, type Locale } from "@/lib/i18n";
import { useAuth, useI18n } from "../Providers";

/** Language menu. Plain anchors: a full request lets proxy.ts persist the cookie and re-render server components. */
export function LocaleMenu() {
  const { locale, t } = useI18n();
  const pathname = usePathname();
  const search = useSearchParams();
  const box = useRef<HTMLDetailsElement>(null);
  const href = (l: Locale) => {
    const params = new URLSearchParams(search?.toString() ?? "");
    params.set("lang", l);
    return `${pathname}?${params.toString()}`;
  };
  return (
    <details
      ref={box}
      className="lang-menu"
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) e.currentTarget.open = false;
      }}
      onKeyDown={(e) => {
        if (e.key !== "Escape" || !box.current?.open) return;
        box.current.open = false;
        box.current.querySelector("summary")?.focus();
      }}
    >
      <summary className="header-btn" aria-label={`${locale.toUpperCase()} · ${LOCALE_NAMES[locale]} (${t("lang.menu")})`}>
        <span aria-hidden="true">{locale.toUpperCase()}</span>
        <span className="header-btn__long" aria-hidden="true">
          {" "}
          · {LOCALE_NAMES[locale]}
        </span>
      </summary>
      <ul className="lang-menu__list">
        {LOCALES.map((l) => (
          <li key={l}>
            <a href={href(l)} hrefLang={l} lang={l} dir={textDirection(l)} aria-current={l === locale ? "true" : undefined}>
              {LOCALE_NAMES[l]}
            </a>
          </li>
        ))}
      </ul>
    </details>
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
        onClick={async () => {
          await signOut();
          router.refresh(); // server-rendered, token-gated views (briefs, review) re-render signed out
        }}
      >
        {t("auth.signOut")}
      </button>
    </span>
  );
}
