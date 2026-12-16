"use client";

import Link from "next/link";
import { useId, useRef, useState, type ReactNode } from "react";
import { AFRICA as G, UnBoundaryLines } from "@/components/map/UnBoundaries";
import { useI18n } from "@/components/Providers";
import { fmtInt } from "@/lib/format";
import { bandLabels } from "@/lib/map-layers";
import { classIndex, type Cell, type M1Measure } from "@/lib/m1";

const VB = G.viewBox.split(/\s+/).map(Number);

/**
 * The selected measure for every member State on its published classes (or the Hub's fixed bands, said so in the
 * legend). Hatched: no accepted value. Countries outside the comparison group are dimmed, the selected country is
 * outlined. Hover and keyboard focus show a tooltip; every country is a link that loads its analysis. The UN
 * disclaimer sits on the map. The page keeps a table of the same values.
 */
export function M1Map({
  measure,
  title,
  cells,
  names,
  selected,
  members,
  hrefFor,
  fmt,
  periodText,
  disclaimer,
  aside,
}: {
  measure: M1Measure;
  title: string;
  cells: Record<string, Cell | null>;
  names: Record<string, string>;
  selected: string;
  members: Set<string> | null;
  hrefFor: (iso3: string) => string;
  fmt: (v: number, flags?: string[]) => string;
  periodText: (c: Cell) => string;
  disclaimer: string;
  /** Shown beside the map, above the legend (the selected country's value and rank). */
  aside?: ReactNode;
}) {
  const { locale, t } = useI18n();
  const uid = useId().replace(/:/g, "");
  const wrap = useRef<HTMLDivElement>(null);
  const [tip, setTip] = useState<{ iso: string; x: number; y: number } | null>(null);
  const hatch = `${uid}-hatch`;

  const place = (iso: string, cx?: number, cy?: number) => {
    const box = wrap.current?.getBoundingClientRect();
    if (!box) return;
    let x: number, y: number;
    if (cx !== undefined && cy !== undefined) {
      x = cx - box.left;
      y = cy - box.top;
    } else {
      const s = G.countries[iso];
      const k = Math.min(box.width / VB[2], box.height / VB[3]);
      x = (box.width - VB[2] * k) / 2 + (s.cx - VB[0]) * k;
      y = (box.height - VB[3] * k) / 2 + (s.cy - VB[1]) * k;
    }
    setTip({ iso, x, y });
  };
  const label = (iso: string) => {
    const c = cells[iso];
    return `${names[iso] ?? iso}: ${c ? `${fmt(c.v, c.flags)} (${periodText(c)})` : t("m1.k.noValue")}`;
  };

  return (
    <figure className="africa-map m1-map" aria-labelledby={`${uid}-cap`}>
      <div className="m1-map__wrap" ref={wrap} onMouseLeave={() => setTip(null)}>
        <svg viewBox={G.viewBox} role="img" aria-labelledby={`${uid}-t ${uid}-d`} preserveAspectRatio="xMidYMid meet">
          <title id={`${uid}-t`}>{title}</title>
          <desc id={`${uid}-d`}>{t("m1.map.desc")}</desc>
          <defs>
            <pattern id={hatch} width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
              <rect width="6" height="6" className="map-hatch-bg" />
              <line x1="0" y1="0" x2="0" y2="6" className="map-hatch-line" />
            </pattern>
          </defs>
          {[...G.others, ...G.undetermined].map((o) => (
            <path key={o.id} d={o.d} className="map-other-fill">
              <title>{`${o.name}: ${t("map.other")}`}</title>
            </path>
          ))}
          {Object.entries(G.countries).map(([iso, s]) => {
            const c = cells[iso];
            const cls = c ? `map-s${classIndex(c.v, measure.breaks) + 1}` : "map-missing";
            const fill = c ? undefined : `url(#${hatch})`;
            const dim = members && !members.has(iso) ? " m1-map__dim" : "";
            return (
              <Link
                key={iso}
                href={hrefFor(iso)}
                scroll={false}
                className={`map-link${dim}`}
                aria-label={`${label(iso)}. ${t("m1.map.select")}`}
                onMouseEnter={(e) => place(iso, e.clientX, e.clientY)}
                onMouseMove={(e) => place(iso, e.clientX, e.clientY)}
                onFocus={() => place(iso)}
                onBlur={() => setTip(null)}
              >
                <path d={s.d} className={`map-shape ${cls}`} fill={fill} />
                {s.small ? <circle cx={s.cx} cy={s.cy} r={7} className={`map-shape ${cls}`} fill={fill} /> : null}
              </Link>
            );
          })}
          <UnBoundaryLines />
          {G.countries[selected] ? (
            <path d={G.countries[selected].d} className="m1-map__sel" aria-hidden="true" />
          ) : null}
        </svg>
        {tip ? tooltip(tip) : null}
        <p className="small muted m1-map__attrib">{disclaimer}</p>
      </div>
      <figcaption id={`${uid}-cap`} className="m1-map__side">
        {aside}
        <p className="small m1-legend-title">
          <strong>{title}</strong> · {measure.unit}
        </p>
        <ul className="map-legend">
          {bandLabels(measure.breaks, locale).map((b, k) => (
            <li key={b}>
              <svg width="18" height="12" aria-hidden="true">
                <rect width="18" height="12" rx="2" className={`map-shape map-s${k + 1}`} />
              </svg>
              {b}
            </li>
          ))}
          <li>
            <svg width="18" height="12" aria-hidden="true">
              <rect width="18" height="12" rx="2" className="map-shape" fill={`url(#${hatch})`} />
            </svg>
            {t("m1.k.noValue")}
          </li>
          <li>
            <svg width="18" height="12" aria-hidden="true">
              <rect width="18" height="12" rx="2" className="map-shape map-other" />
            </svg>
            {t("map.other")}
          </li>
        </ul>
        <p className="small muted">{t(`m1.basis.${measure.basis}` as "m1.basis.hub")}</p>
      </figcaption>
    </figure>
  );

  function tooltip(p: { iso: string; x: number; y: number }) {
    const c = cells[p.iso];
    const w = wrap.current?.clientWidth ?? 600;
    const above = wrap.current && p.y > wrap.current.clientHeight * 0.6;
    return (
      <div className="chart__tooltip m1-map__tip" style={{ left: Math.max(4, Math.min(p.x + 12, w - 250)), top: above ? undefined : p.y + 14, bottom: above ? (wrap.current?.clientHeight ?? 0) - p.y + 14 : undefined }} aria-hidden="true">
        <div className="chart__tooltip-value">{names[p.iso] ?? p.iso}</div>
        {c ? (
          <>
            <div>
              <strong>{fmt(c.v, c.flags)}</strong> <span className="muted">· {periodText(c)}</span>
            </div>
            {c.persons !== undefined && measure.id !== "acute_fi_phase3plus" ? (
              <div className="muted">
                {fmtInt(c.persons, locale)} {t("m1.map.persons")}
              </div>
            ) : null}
            {c.analysed !== undefined ? (
              <div className="muted">
                {fmtInt(c.analysed, locale)} {t("m1.map.analysed")}
              </div>
            ) : null}
            {c.system ? <div className="muted">{c.system}</div> : null}
            {c.stale ? <div className="m1-warn">{t("m1.k.stale")}</div> : null}
            {c.partial ? <div className="m1-warn">{t("m1.k.partial")}</div> : null}
          </>
        ) : (
          <div className="muted">{t("m1.k.noValue")}</div>
        )}
        <div className="small muted">{t("m1.map.select")}</div>
      </div>
    );
  }
}
