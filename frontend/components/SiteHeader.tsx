"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { useAuth, useI18n } from "./Providers";
import type { MessageKey } from "@/lib/i18n";

const NAV: { href: string; key: MessageKey }[] = [
  { href: "/", key: "nav.overview" },
  { href: "/countries", key: "nav.countries" },
  { href: "/commodities", key: "nav.commodities" },
  { href: "/recs", key: "nav.recs" },
  { href: "/evidence", key: "nav.evidence" },
  { href: "/baseline", key: "nav.baseline" },
  { href: "/early-warning", key: "nav.earlyWarning" },
  { href: "/sources", key: "nav.sources" },
  { href: "/workbench", key: "nav.workbench" },
  { href: "/review", key: "nav.review" },
  { href: "/library", key: "nav.library" },
  { href: "/decisions", key: "nav.decisions" },
  { href: "/admin", key: "nav.admin" },
];

function isActive(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(`${href}/`);
}

function LocaleToggle() {
  const { locale, t } = useI18n();
  const pathname = usePathname();
  const search = useSearchParams();
  const params = new URLSearchParams(search?.toString() ?? "");
  const next = locale === "en" ? "fr" : "en";
  params.set("lang", next);
  // Plain anchor: a full request lets proxy.ts persist the cookie and re-render server components.
  return (
    <a className="header-btn" href={`${pathname}?${params.toString()}`} hrefLang={next} lang={next} aria-label={t("lang.switchLabel")}>
      <span aria-hidden="true">{next.toUpperCase()}</span>
      <span className="header-btn__long" aria-hidden="true">
        {" "}
        · {t("lang.switch")}
      </span>
    </a>
  );
}

function AuthStatus() {
  const { t } = useI18n();
  const { auth, signOut } = useAuth();
  const router = useRouter();
  if (!auth) {
    return (
      <span className="auth-status">
        <span className="role-badge" title={t("auth.role")}>
          {t("auth.publicViewer")}
        </span>
        <Link className="header-btn" href="/signin">
          {t("auth.signIn")}
        </Link>
      </span>
    );
  }
  return (
    <span className="auth-status">
      <Link className="role-badge role-badge--signed" href="/account" title={`${t("auth.signedInAs")} ${auth.user.email} — ${t("account.title")}`}>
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

export function SiteHeader({ modules }: { modules: { id: string; name: string }[] }) {
  const { t } = useI18n();
  const pathname = usePathname() ?? "/";
  const [open, setOpen] = useState(false);

  return (
    <header className="site-header">
      <div className="site-header__bar">
        <Link href="/" className="brand">
          <span className="brand__mark" aria-hidden="true">
            ECA
          </span>
          <span className="brand__text">
            <span className="brand__title">{t("app.title")}</span>
            <span className="brand__tagline">{t("app.tagline")}</span>
          </span>
        </Link>
        <div className="site-header__tools">
          <Suspense fallback={null}>
            <LocaleToggle />
          </Suspense>
          <AuthStatus />
          <button
            type="button"
            className="header-btn nav-toggle"
            aria-expanded={open}
            aria-controls="site-nav"
            onClick={() => setOpen((o) => !o)}
          >
            <span aria-hidden="true">☰ </span>
            {t("nav.menu")}
          </button>
        </div>
      </div>
      <nav id="site-nav" className={open ? "site-nav site-nav--open" : "site-nav"} aria-label={t("nav.primary")}>
        <ul className="site-nav__list">
          {NAV.map((n) => (
            <li key={n.href}>
              <Link
                href={n.href}
                className="site-nav__link"
                aria-current={isActive(pathname, n.href) ? "page" : undefined}
                onClick={() => setOpen(false)}
              >
                {t(n.key)}
              </Link>
            </li>
          ))}
        </ul>
        <p className="site-nav__heading" id="module-nav-heading">
          {t("nav.moduleNav")}
        </p>
        <ul className="module-nav__list" aria-labelledby="module-nav-heading">
          {modules.map((m) => (
            <li key={m.id}>
              <Link
                href={`/modules/${m.id}`}
                className="module-nav__link"
                aria-current={pathname === `/modules/${m.id}` ? "page" : undefined}
                onClick={() => setOpen(false)}
              >
                <span className="module-nav__id">{m.id}</span> <span className="module-nav__name">{m.name}</span>
              </Link>
            </li>
          ))}
        </ul>
      </nav>
    </header>
  );
}
