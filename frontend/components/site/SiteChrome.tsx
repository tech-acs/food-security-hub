"use client";

import Link from "next/link";
import { Suspense } from "react";
import { useAuth, useI18n } from "../Providers";
import { LocaleToggle } from "../shell/HeaderTools";
import { Icon } from "../shell/Icon";

const ANCHORS = [
  { id: "features", key: "land.nav.features" },
  { id: "modules", key: "land.nav.modules" },
  { id: "how", key: "land.nav.how" },
  { id: "data", key: "land.nav.data" },
  { id: "faq", key: "land.nav.faq" },
] as const;

/** Top bar of the public site (landing page and sign-in). */
export function SiteTopBar() {
  const { t } = useI18n();
  const { auth } = useAuth();
  return (
    <header className="site-topbar">
      <div className="site-topbar__inner">
        <Link href="/" className="brand">
          <span className="brand__mark" aria-hidden="true">
            ECA
          </span>
          <span className="brand__text">
            <span className="brand__title">{t("app.title")}</span>
          </span>
        </Link>
        <nav className="site-topbar__nav" aria-label={t("land.nav.label")}>
          <ul>
            {ANCHORS.map((a) => (
              <li key={a.id}>
                <Link href={`/#${a.id}`}>{t(a.key)}</Link>
              </li>
            ))}
          </ul>
        </nav>
        <div className="site-topbar__tools">
          <Suspense fallback={null}>
            <LocaleToggle />
          </Suspense>
          {auth ? (
            <Link className="btn btn--on-dark" href="/overview">
              {t("land.workspace")} <Icon name="arrowRight" size={16} />
            </Link>
          ) : (
            <>
              <Link className="header-btn" href="/signin">
                {t("land.signin")}
              </Link>
              <Link className="btn btn--on-dark site-topbar__open" href="/overview">
                {t("land.open")} <Icon name="arrowRight" size={16} />
              </Link>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
