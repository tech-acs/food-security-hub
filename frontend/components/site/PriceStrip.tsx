"use client";

import Link from "next/link";
import { useState } from "react";
import { fmtMonth, fmtNumber } from "@/lib/format";
import type { PriceStrip as Strip } from "@/lib/types";
import { useI18n } from "@/components/Providers";
import { placeName } from "@/lib/i18n";

/**
 * A slowly moving strip of year-on-year food price changes. Motion pauses on hover and focus, has a pause button
 * (WCAG 2.2.2), and is off entirely under prefers-reduced-motion, where the strip scrolls by hand instead.
 * Changes are shown as signed numbers with an arrow, never by colour alone.
 */
export function PriceStrip({ data }: { data: Strip }) {
  const { locale, t } = useI18n();
  const [paused, setPaused] = useState(false);
  const items = data.items;
  if (!items.length) return <p className="px-strip__none small">{t("px.none")}</p>;
  const name = (i: (typeof items)[number]) => placeName(locale, i.name_en, i.name_fr);
  const sign = (v: number) => (v > 0 ? "+" : v < 0 ? "−" : "±");
  const arrow = (v: number) => (v > 0 ? "▲" : v < 0 ? "▼" : "■");
  const item = (i: (typeof items)[number], k: number, hidden = false) => (
    <li key={`${hidden ? "b" : "a"}-${k}`} aria-hidden={hidden || undefined}>
      <Link href={`/commodities/${encodeURIComponent(i.commodity_id)}`} tabIndex={hidden ? -1 : undefined} className="px-strip__item">
        <span className="px-strip__where">{name(i)}</span>
        <span className="px-strip__what">{i.commodity}</span>
        <span className={`px-strip__chg ${i.change_pct > 0 ? "is-up" : i.change_pct < 0 ? "is-down" : ""}`}>
          <span aria-hidden="true">{arrow(i.change_pct)} </span>
          {sign(i.change_pct)}
          {fmtNumber(Math.abs(i.change_pct), locale, 1)} %
        </span>
        <span className="px-strip__when">
          {fmtMonth(i.month, locale)} · {i.markets} {t("px.markets")}
        </span>
      </Link>
    </li>
  );
  return (
    <div className={`px-strip${paused ? " is-paused" : ""}`}>
      <div className="px-strip__head">
        <p className="px-strip__title">
          <strong>{t("px.title")}</strong>
          {data.summary.median_change_pct !== null ? (
            <span className="small">
              {" "}
              · {t("px.median")}: {sign(data.summary.median_change_pct)}
              {fmtNumber(Math.abs(data.summary.median_change_pct), locale, 1)} %
            </span>
          ) : null}
        </p>
        <button type="button" className="px-strip__toggle" aria-pressed={paused} onClick={() => setPaused(!paused)}>
          {paused ? `▶ ${t("px.play")}` : `❚❚ ${t("px.pause")}`}
        </button>
      </div>
      <div className="px-strip__viewport" role="region" aria-label={t("px.label")} tabIndex={0}>
        <ul className="px-strip__track">
          {items.map((i, k) => item(i, k))}
          {items.map((i, k) => item(i, k, true))}
        </ul>
      </div>
      <p className="px-strip__note small">{t("px.note")}</p>
    </div>
  );
}
