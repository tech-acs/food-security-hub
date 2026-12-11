"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { apiGet, PUBLIC_API_BASE } from "@/lib/api";
import type { MessageKey } from "@/lib/i18n";
import { roleAtLeast, type Role } from "@/lib/roles";
import type { ReviewQueueEntry } from "@/lib/types";
import { useAuth, useI18n } from "../Providers";
import { AuthStatus, LocaleToggle } from "./HeaderTools";
import { Icon, type IconName } from "./Icon";

type NavItem = { href: string; key: MessageKey; icon?: IconName; code?: string; min?: Role; badge?: "review" };
type NavGroup = { id: string; key: MessageKey; items: NavItem[] };

const MODULE_IDS = ["M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8", "M9"] as const;

const GROUPS: NavGroup[] = [
  {
    id: "explore",
    key: "nav.group.explore",
    items: [
      { href: "/overview", key: "nav.overview", icon: "home" },
      { href: "/countries", key: "nav.countries", icon: "globe" },
      { href: "/commodities", key: "nav.commodities", icon: "grain" },
      { href: "/recs", key: "nav.recs", icon: "network" },
      { href: "/evidence", key: "nav.evidence", icon: "search" },
      { href: "/baseline", key: "nav.baseline", icon: "layers" },
      { href: "/early-warning", key: "nav.earlyWarning", icon: "alert" },
      { href: "/sources", key: "nav.sources", icon: "database" },
    ],
  },
  {
    id: "modules",
    key: "nav.modules",
    items: MODULE_IDS.map((id) => ({ href: `/modules/${id}`, key: `modname.${id}` as MessageKey, code: id })),
  },
  {
    id: "work",
    key: "nav.group.work",
    items: [
      { href: "/workbench", key: "nav.workbench", icon: "flask", min: "analyst" },
      { href: "/review", key: "nav.review", icon: "check", min: "analyst", badge: "review" },
      { href: "/library", key: "nav.library", icon: "book" },
      { href: "/decisions", key: "nav.decisions", icon: "register", min: "analyst" },
      { href: "/admin", key: "nav.admin", icon: "gear", min: "analyst" },
    ],
  },
];

const COLLAPSE_COOKIE = "fsh_sidebar";
const GROUPS_COOKIE = "fsh_nav_closed";

function setCookie(name: string, value: string) {
  document.cookie = `${name}=${encodeURIComponent(value)}; path=/; max-age=${60 * 60 * 24 * 365}; samesite=lax`;
}

function isActive(pathname: string, href: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`);
}

/** Review items assigned to the signed-in reviewer that are still pending (sidebar badge). */
function useMyPendingReviews(token: string | undefined, enabled: boolean, pathname: string): number {
  const [count, setCount] = useState<{ key: string; n: number } | null>(null);
  const key = `${token}|${pathname}`;
  useEffect(() => {
    if (!token || !enabled) return;
    let cancelled = false;
    apiGet<ReviewQueueEntry[]>("/api/v1/review/queue", { assigned: "me" }, token).then((res) => {
      if (!cancelled && res.ok) setCount({ key, n: res.data.reduce((s, q) => s + q.my_pending, 0) });
    });
    return () => {
      cancelled = true;
    };
  }, [token, enabled, key]);
  return enabled && count ? count.n : 0;
}

/**
 * Application frame for every page after the landing page: a top bar and a left sidebar with collapsible groups
 * (explore, the nine modules, analysis and publishing). On wide screens the sidebar collapses to an icon rail;
 * on narrow screens it is a drawer opened from the top bar. Both states are kept in cookies, so the server
 * renders the same layout the user left.
 */
export function AppShell({
  initialCollapsed,
  initialClosedGroups,
  footer,
  children,
}: {
  initialCollapsed: boolean;
  initialClosedGroups: string[];
  footer: React.ReactNode;
  children: React.ReactNode;
}) {
  const { t } = useI18n();
  const { auth } = useAuth();
  const pathname = usePathname() ?? "/overview";
  const [collapsed, setCollapsed] = useState(initialCollapsed);
  const [closed, setClosed] = useState<string[]>(initialClosedGroups);
  const [drawer, setDrawer] = useState(false);
  const [drawerPath, setDrawerPath] = useState(pathname);
  const sidebarRef = useRef<HTMLElement>(null);
  const menuBtnRef = useRef<HTMLButtonElement>(null);
  const role = auth?.user.role;
  const pending = useMyPendingReviews(auth?.token, roleAtLeast(role, "reviewer"), pathname);

  // Navigating closes the drawer (state adjusted during render, not in an effect).
  if (drawerPath !== pathname) {
    setDrawerPath(pathname);
    if (drawer) setDrawer(false);
  }

  useEffect(() => {
    if (!drawer) return;
    sidebarRef.current?.querySelector<HTMLElement>("a, button")?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setDrawer(false);
        menuBtnRef.current?.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [drawer]);

  const toggleCollapsed = () => {
    const next = !collapsed;
    setCollapsed(next);
    setCookie(COLLAPSE_COOKIE, next ? "1" : "0");
  };
  const toggleGroup = (id: string) => {
    const next = closed.includes(id) ? closed.filter((g) => g !== id) : [...closed, id];
    setClosed(next);
    setCookie(GROUPS_COOKIE, next.join(","));
  };

  const shellClass = ["app-shell", collapsed ? "app-shell--collapsed" : "", drawer ? "app-shell--drawer" : ""].filter(Boolean).join(" ");

  return (
    <div className={shellClass}>
      <header className="app-topbar">
        <button
          ref={menuBtnRef}
          type="button"
          className="header-btn app-topbar__menu"
          aria-expanded={drawer}
          aria-controls="app-sidebar"
          onClick={() => setDrawer((d) => !d)}
        >
          <Icon name={drawer ? "close" : "menu"} />
          <span className="visually-hidden">{drawer ? t("nav.closeMenu") : t("nav.menu")}</span>
        </button>
        <Link href="/overview" className="brand">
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
          <AuthStatus signInHref={`/signin?next=${encodeURIComponent(pathname)}`} />
        </div>
      </header>

      <div className="app-shell__body">
        {drawer ? <div className="app-shell__scrim" aria-hidden="true" onClick={() => setDrawer(false)} /> : null}
        <aside id="app-sidebar" ref={sidebarRef} className="sidebar">
          <nav className="sidebar__nav" aria-label={t("nav.primary")}>
            {GROUPS.map((g) => {
              const items = g.items.filter((i) => !i.min || roleAtLeast(role, i.min));
              const hiddenForRole = items.length < g.items.length;
              const open = !closed.includes(g.id);
              const listId = `nav-grp-${g.id}`;
              return (
                <div key={g.id} className="sidebar__group">
                  <button
                    type="button"
                    className="sidebar__group-btn"
                    aria-expanded={open}
                    aria-controls={listId}
                    onClick={() => toggleGroup(g.id)}
                  >
                    <span className="sidebar__group-label">{t(g.key)}</span>
                    <Icon name="chevronDown" size={16} className="sidebar__chev" />
                  </button>
                  <ul id={listId} className="sidebar__list" data-closed={open ? undefined : "true"}>
                    {items.map((i) => {
                      const label = t(i.key);
                      const active = isActive(pathname, i.href);
                      const badge = i.badge === "review" && pending > 0 ? pending : 0;
                      return (
                        <li key={i.href}>
                          <Link
                            href={i.href}
                            className="sidebar__link"
                            aria-current={active ? "page" : undefined}
                            title={collapsed ? (i.code ? `${i.code} · ${label}` : label) : undefined}
                          >
                            {i.icon ? <Icon name={i.icon} /> : <span className="sidebar__code">{i.code}</span>}
                            <span className="sidebar__label">{label}</span>
                            {badge ? (
                              <span className="sidebar__badge">
                                {badge}
                                <span className="visually-hidden"> {t("nav.assignedBadge")}</span>
                              </span>
                            ) : null}
                          </Link>
                        </li>
                      );
                    })}
                    {hiddenForRole && !auth ? (
                      <li className="sidebar__note">
                        <Link href={`/signin?next=${encodeURIComponent(pathname)}`}>{t("nav.signinForTools")}</Link>
                      </li>
                    ) : null}
                  </ul>
                </div>
              );
            })}
          </nav>
          <div className="sidebar__foot">
            <Link href="/" className="sidebar__link" title={collapsed ? t("nav.about") : undefined}>
              <Icon name="info" />
              <span className="sidebar__label">{t("nav.about")}</span>
            </Link>
            <a href={`${PUBLIC_API_BASE}/docs`} className="sidebar__link" title={collapsed ? t("nav.apiDocs") : undefined}>
              <Icon name="code" />
              <span className="sidebar__label">{t("nav.apiDocs")}</span>
            </a>
            <button type="button" className="sidebar__link sidebar__collapse" aria-expanded={!collapsed} aria-controls="app-sidebar" onClick={toggleCollapsed}>
              <Icon name={collapsed ? "chevronRight" : "chevronLeft"} />
              <span className="sidebar__label">{collapsed ? t("nav.expand") : t("nav.collapse")}</span>
            </button>
          </div>
        </aside>
        <div className="app-shell__main">
          <main id="main" tabIndex={-1}>
            {children}
          </main>
          {footer}
        </div>
      </div>
    </div>
  );
}
