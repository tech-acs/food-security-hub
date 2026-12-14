"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { useAuth, useI18n } from "../Providers";
import { Brand } from "../shell/Brand";
import { LocaleToggle } from "../shell/HeaderTools";
import { Icon } from "../shell/Icon";
import { CommandPalette } from "./CommandPalette";
import { ThemeToggle } from "./ThemeToggle";

const ANCHORS = [
  { id: "compare", key: "land.nav.compare" },
  { id: "briefs", key: "land.nav.briefs" },
  { id: "features", key: "land.nav.features" },
  { id: "modules", key: "land.nav.modules" },
  { id: "data", key: "land.nav.data" },
  { id: "faq", key: "land.nav.faq" },
] as const;

/** Marks the landing section currently in view (aria-current="location"); nothing on other pages. */
function useActiveSection(enabled: boolean): string | null {
  const [active, setActive] = useState<string | null>(null);
  useEffect(() => {
    if (!enabled || !("IntersectionObserver" in window)) return;
    const els = ANCHORS.map((a) => document.getElementById(a.id)).filter((x): x is HTMLElement => !!x);
    const seen = new Map<string, boolean>();
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) seen.set(e.target.id, e.isIntersecting);
        const first = ANCHORS.find((a) => seen.get(a.id));
        setActive(first ? first.id : null);
      },
      { rootMargin: "-30% 0px -60% 0px" },
    );
    for (const el of els) io.observe(el);
    return () => io.disconnect();
  }, [enabled]);
  return enabled ? active : null;
}

/** Top bar of the public site: sticky, with section links (a menu on small screens), quick search and theme. */
export function SiteTopBar() {
  const { t } = useI18n();
  const { auth } = useAuth();
  const pathname = usePathname();
  const onLanding = pathname === "/";
  const active = useActiveSection(onLanding);
  const [menu, setMenu] = useState(false);

  useEffect(() => {
    if (!menu) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMenu(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [menu]);

  return (
    <header className="site-topbar">
      <div className="site-topbar__inner">
        <Brand title={t("app.title")} />
        <button
          type="button"
          className="header-btn site-topbar__menu-btn"
          aria-expanded={menu}
          aria-controls="site-nav"
          onClick={() => setMenu(!menu)}
        >
          <span aria-hidden="true">{menu ? "✕" : "☰"}</span> {menu ? t("menu.close") : t("menu.open")}
        </button>
        <nav id="site-nav" className={`site-topbar__nav${menu ? " is-open" : ""}`} aria-label={t("land.nav.label")}>
          <ul>
            {ANCHORS.map((a) => (
              <li key={a.id}>
                <Link
                  href={`/#${a.id}`}
                  aria-current={active === a.id ? "location" : undefined}
                  onClick={() => setMenu(false)}
                >
                  {t(a.key)}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
        <div className="site-topbar__tools">
          <CommandPalette />
          <ThemeToggle />
          <Suspense fallback={null}>
            <LocaleToggle />
          </Suspense>
          {auth ? (
            <Link className="btn btn--on-dark" href="/overview">
              {t("land.workspace")} <Icon name="arrowRight" size={16} />
            </Link>
          ) : (
            <>
              <Link className="header-btn site-topbar__signin" href="/signin">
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
