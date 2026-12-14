"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { apiGet } from "@/lib/api";
import type { MessageKey } from "@/lib/i18n";
import type { CountrySummary, LandingBrief } from "@/lib/types";
import { useI18n } from "@/components/Providers";

interface Item {
  group: "sections" | "countries" | "briefs" | "pages";
  label: string;
  hint?: string;
  href: string;
  keywords: string;
}

const PAGES: { key: MessageKey; href: string }[] = [
  { key: "nav.overview", href: "/overview" },
  { key: "nav.countries", href: "/countries" },
  { key: "nav.commodities", href: "/commodities" },
  { key: "nav.evidence", href: "/evidence" },
  { key: "nav.library", href: "/library" },
  { key: "nav.sources", href: "/sources" },
  { key: "land.signin", href: "/signin" },
];
const SECTIONS: { key: MessageKey; id: string }[] = [
  { key: "land.nav.compare", id: "compare" },
  { key: "land.nav.briefs", id: "briefs" },
  { key: "land.nav.features", id: "features" },
  { key: "land.nav.modules", id: "modules" },
  { key: "land.nav.how", id: "how" },
  { key: "land.nav.data", id: "data" },
  { key: "land.nav.faq", id: "faq" },
];

const fold = (s: string) => s.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLocaleLowerCase();

/**
 * Quick search (Ctrl+K / ⌘K, or the Search button): countries, published briefs, pages and landing sections.
 * A modal dialog with the combobox pattern: focus stays in the input, arrows move the active option, Enter opens,
 * Escape closes and focus returns to the button that opened it. Countries and briefs load on first open.
 */
// Display order of the groups; results are sorted the same way so arrow keys follow what is on screen.
const GROUP_ORDER = ["sections", "countries", "briefs", "pages"] as const;

export function CommandPalette() {
  const { locale, t } = useI18n();
  const router = useRouter();
  const uid = useId().replace(/:/g, "");
  const dialog = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const opener = useRef<HTMLElement | null>(null);
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [active, setActive] = useState(0);
  const [data, setData] = useState<{ countries: CountrySummary[]; briefs: LandingBrief[] } | null>(null);
  const [loading, setLoading] = useState(false);

  const loadStarted = useRef(false);
  const show = useCallback(() => {
    opener.current = document.activeElement as HTMLElement | null;
    setQ("");
    setActive(0);
    setOpen(true);
    if (!loadStarted.current) {
      loadStarted.current = true;
      setLoading(true);
      Promise.all([apiGet<CountrySummary[]>("/api/v1/countries"), apiGet<LandingBrief[]>("/api/v1/landing/briefs", { limit: 20 })]).then(([c, b]) => {
        setData({ countries: c.ok ? c.data : [], briefs: b.ok ? b.data : [] });
        setLoading(false);
      });
    }
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        show();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [show]);

  useEffect(() => {
    const d = dialog.current;
    if (!d) return;
    if (open && !d.open) {
      d.showModal();
      window.setTimeout(() => input.current?.focus(), 0);
    } else if (!open && d.open) {
      d.close();
    }
  }, [open]);

  const all: Item[] = useMemo(() => {
    const out: Item[] = [];
    const onLanding = typeof window !== "undefined" && window.location.pathname === "/";
    for (const s of SECTIONS) out.push({ group: "sections", label: t(s.key), href: onLanding ? `#${s.id}` : `/#${s.id}`, keywords: t(s.key) });
    for (const c of data?.countries ?? []) {
      const name = locale === "fr" ? c.name_fr : c.name_en;
      out.push({ group: "countries", label: name, hint: c.iso3, href: `/countries/${c.iso3}`, keywords: `${name} ${c.name_en} ${c.name_fr} ${c.iso3}` });
    }
    for (const b of data?.briefs ?? []) out.push({ group: "briefs", label: b.title, hint: b.countries.join(", "), href: `/briefs/${b.brief_id}?version=${b.version}`, keywords: `${b.title} ${b.countries.join(" ")}` });
    for (const p of PAGES) out.push({ group: "pages", label: t(p.key), href: p.href, keywords: t(p.key) });
    return out;
  }, [data, locale, t]);

  const results = useMemo(() => {
    const qq = fold(q.trim());
    if (!qq) return all.filter((i) => i.group !== "countries").slice(0, 14);
    const scored = all
      .map((i) => {
        const k = fold(i.keywords);
        const idx = k.indexOf(qq);
        // Lower is better: an exact code match (ETH) first, then names starting with the query, then other matches.
        return { i, hit: idx >= 0, score: i.hint && fold(i.hint) === qq ? 0 : fold(i.label).startsWith(qq) ? 1 : 2 };
      })
      .filter((x) => x.hit)
      .sort((a, b) => GROUP_ORDER.indexOf(a.i.group) - GROUP_ORDER.indexOf(b.i.group) || a.score - b.score);
    return scored.slice(0, 20).map((x) => x.i);
  }, [all, q]);

  const close = () => {
    setOpen(false);
    window.setTimeout(() => opener.current?.focus(), 0);
  };
  const go = (item: Item | undefined) => {
    if (!item) return;
    setOpen(false);
    if (item.href.startsWith("#")) {
      const el = document.getElementById(item.href.slice(1));
      el?.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
      el?.focus({ preventScroll: true });
      history.replaceState(null, "", item.href);
    } else {
      router.push(item.href);
    }
  };

  const groups = GROUP_ORDER;
  const label: Record<Item["group"], MessageKey> = { sections: "cmdk.sections", countries: "cmdk.countries", briefs: "cmdk.briefs", pages: "cmdk.pages" };

  return (
    <>
      <button type="button" className="header-btn cmdk__btn" onClick={show} aria-keyshortcuts="Control+K Meta+K" aria-haspopup="dialog">
        <span aria-hidden="true">⌕</span> {t("cmdk.open")}
        <kbd className="cmdk__kbd" aria-hidden="true">Ctrl K</kbd>
      </button>
      <dialog
        ref={dialog}
        className="cmdk"
        aria-labelledby={`${uid}-l`}
        onClose={() => open && close()}
        onClick={(e) => {
          if (e.target === dialog.current) close();
        }}
      >
        <div className="cmdk__box">
          <label id={`${uid}-l`} htmlFor={`${uid}-i`} className="visually-hidden">
            {t("cmdk.label")}
          </label>
          <input
            ref={input}
            id={`${uid}-i`}
            className="cmdk__input"
            type="text"
            role="combobox"
            aria-expanded="true"
            aria-controls={`${uid}-list`}
            aria-activedescendant={results[active] ? `${uid}-o${active}` : undefined}
            aria-autocomplete="list"
            autoComplete="off"
            placeholder={t("cmdk.placeholder")}
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setActive(0);
            }}
            onKeyDown={(e) => {
              if (e.key === "ArrowDown") {
                e.preventDefault();
                setActive((a) => Math.min(a + 1, results.length - 1));
              } else if (e.key === "ArrowUp") {
                e.preventDefault();
                setActive((a) => Math.max(a - 1, 0));
              } else if (e.key === "Enter") {
                e.preventDefault();
                go(results[active]);
              } else if (e.key === "Escape") {
                e.preventDefault();
                close();
              }
            }}
          />
          <ul id={`${uid}-list`} role="listbox" aria-label={t("cmdk.label")} className="cmdk__list">
            {groups.map((g) => {
              const items = results.filter((r) => r.group === g);
              if (!items.length) return null;
              return (
                <li key={g} role="presentation">
                  <p className="cmdk__group" aria-hidden="true">
                    {t(label[g])}
                  </p>
                  <ul role="group" aria-label={t(label[g])}>
                    {items.map((item) => {
                      const k = results.indexOf(item);
                      return (
                        <li
                          key={`${item.group}-${item.href}`}
                          id={`${uid}-o${k}`}
                          role="option"
                          aria-selected={k === active}
                          className="cmdk__opt"
                          onMouseMove={() => setActive(k)}
                          onClick={() => go(item)}
                        >
                          <span>{item.label}</span>
                          {item.hint ? <span className="cmdk__hint">{item.hint}</span> : null}
                        </li>
                      );
                    })}
                  </ul>
                </li>
              );
            })}
          </ul>
          <p className="cmdk__foot small" role="status">
            {loading ? t("cmdk.loading") : results.length ? `${results.length} ${t("cmdk.results")}` : t("cmdk.none")} · {t("cmdk.hint")}
          </p>
        </div>
      </dialog>
    </>
  );
}
