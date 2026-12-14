"use client";

import Link from "next/link";
import { useId, useRef, useState } from "react";
import { PUBLIC_API_BASE } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import type { LandingBrief } from "@/lib/types";
import { useI18n } from "@/components/Providers";

/**
 * Latest published briefs as a horizontally scrolling row (scroll-snap). Previous/next buttons move by one card;
 * nothing moves on its own. With no publication yet the section says so plainly.
 */
export function BriefsCarousel({ briefs, countryNames }: { briefs: LandingBrief[]; countryNames: Record<string, string> }) {
  const { locale, t } = useI18n();
  const track = useRef<HTMLUListElement>(null);
  if (!briefs.length) {
    return (
      <div className="briefs briefs--empty">
        <p>{t("br.none")}</p>
        <Link className="link-arrow" href="/library">
          {t("br.all")}
        </Link>
      </div>
    );
  }
  const move = (dir: 1 | -1) => {
    const el = track.current;
    if (!el) return;
    const card = el.querySelector("li");
    const step = card ? card.getBoundingClientRect().width + 16 : el.clientWidth * 0.8;
    const smooth = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    el.scrollBy({ left: dir * step, behavior: smooth ? "smooth" : "auto" });
  };
  return (
    <div className="briefs">
      <div className="briefs__nav">
        <button type="button" className="btn btn--secondary" onClick={() => move(-1)} aria-label={t("br.prev")}>
          ←
        </button>
        <button type="button" className="btn btn--secondary" onClick={() => move(1)} aria-label={t("br.next")}>
          →
        </button>
      </div>
      <ul className="briefs__track" ref={track} tabIndex={0} aria-label={t("br.title")}>
        {briefs.map((b) => (
          <li key={b.publication_id} className="brief-card">
            <p className="brief-card__meta small">
              {fmtDate(b.published_at, locale)}
              {b.kind === "correction" ? ` · ${t("br.correction")}` : ""}
              {b.countries.length ? ` · ${b.countries.map((c) => countryNames[c] ?? c).join(", ")}` : ""}
            </p>
            <h3 className="brief-card__title">{b.title}</h3>
            {b.summary ? <p className="brief-card__summary">{b.summary}</p> : null}
            <Link className="link-arrow" href={`/briefs/${b.brief_id}?version=${b.version}`}>
              {t("br.read")}
            </Link>
          </li>
        ))}
      </ul>
      <Link className="link-arrow" href="/library">
        {t("br.all")}
      </Link>
    </div>
  );
}

/** Atom feed links for new briefs, for all countries or one; no personal data is collected. */
export function FeedPanel({ countries }: { countries: { iso3: string; name: string }[] }) {
  const { t } = useI18n();
  const uid = useId().replace(/:/g, "");
  const [iso3, setIso3] = useState("");
  const [copied, setCopied] = useState(false);
  const url = `${PUBLIC_API_BASE}/api/v1/feeds/briefs.xml${iso3 ? `?iso3=${iso3}` : ""}`;
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2500);
    } catch {
      setCopied(false);
    }
  };
  return (
    <div className="feed-panel">
      <h3 id={`${uid}-h`}>{t("fd.title")}</h3>
      <p className="small">{t("fd.intro")}</p>
      <div className="feed-panel__row">
        <div className="field">
          <label htmlFor={`${uid}-c`}>{t("fd.scope")}</label>
          <select id={`${uid}-c`} value={iso3} onChange={(e) => setIso3(e.target.value)}>
            <option value="">{t("fd.all")}</option>
            {countries.map((c) => (
              <option key={c.iso3} value={c.iso3}>
                {c.name}
              </option>
            ))}
          </select>
        </div>
        <button type="button" className="btn" onClick={copy}>
          {t("fd.copy")}
        </button>
        <a className="btn btn--secondary" href={url} type="application/atom+xml">
          {t("fd.open")}
        </a>
      </div>
      <p className="feed-panel__url small">
        <code>{url}</code>
      </p>
      <p className="small" role="status">
        {copied ? t("cx.copied") : ""}
      </p>
    </div>
  );
}
