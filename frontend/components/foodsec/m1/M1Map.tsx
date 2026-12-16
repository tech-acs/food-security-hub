"use client";

import Link from "next/link";
import { useId, useRef, useState, type ReactNode } from "react";
import { AFRICA as G, UnBoundaryLines } from "@/components/map/UnBoundaries";
import { useI18n } from "@/components/Providers";
import { exportMap, type ExportLegendItem } from "./mapExport";

const VB = G.viewBox.split(/\s+/).map(Number);
/** Largest graduated symbol, in map units (the country with the most people in the phase). */
export const SYMBOL_MAX_R = Math.round(VB[2] * 0.045);

export interface MapLegendItem extends ExportLegendItem {
  /** Graduated symbols: the radius drawn in the legend. */
  r?: number;
}

/**
 * One map layer for every member State: fills by class (`fillClass`; null = no accepted value, hatched), optional
 * graduated symbols, countries outside the comparison group dimmed and the selected one outlined. Hover and
 * keyboard focus show a tooltip; every country is a link that loads its analysis. The UN disclaimer sits on the
 * map, and the PNG / PDF export carries it with the legend, source and validity notes. The page keeps a table of
 * the same values.
 */
export function M1Map({
  title,
  subtitle,
  fillClass,
  symbols,
  names,
  selected,
  members,
  hrefFor,
  label,
  tipBody,
  legendTitle,
  legend,
  legendNotes,
  exportNotes,
  exportName,
  disclaimer,
  aside,
  compact = false,
}: {
  title: string;
  subtitle?: string;
  fillClass: (iso3: string) => string | null;
  /** Graduated symbols: radius per country in map units (none: no symbol). */
  symbols?: Record<string, number>;
  names: Record<string, string>;
  selected: string;
  members: Set<string> | null;
  hrefFor: (iso3: string) => string;
  /** Accessible name of a country's link: its value and period in words. */
  label: (iso3: string) => string;
  /** Tooltip content under the country name. */
  tipBody: (iso3: string) => ReactNode;
  legendTitle: string;
  legend: MapLegendItem[];
  legendNotes?: ReactNode;
  /** Source, validity and method lines for the exported image. */
  exportNotes: string[];
  exportName: string;
  disclaimer: string;
  aside?: ReactNode;
  /** Side-by-side comparison: a narrower figure, legend under the map. */
  compact?: boolean;
}) {
  const { t } = useI18n();
  const uid = useId().replace(/:/g, "");
  const wrap = useRef<HTMLDivElement>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const [tip, setTip] = useState<{ iso: string; x: number; y: number } | null>(null);
  const [busy, setBusy] = useState<"png" | "pdf" | null>(null);
  const [failed, setFailed] = useState(false);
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

  const doExport = async (format: "png" | "pdf") => {
    if (!svgRef.current) return;
    setBusy(format);
    setFailed(false);
    try {
      await exportMap(
        svgRef.current,
        { title, subtitle, legendTitle, legend: [...legend, { cls: "map-other", label: t("map.other") }], notes: exportNotes, disclaimer, filename: exportName },
        format,
      );
    } catch {
      setFailed(true);
    } finally {
      setBusy(null);
    }
  };

  const sym = symbols ?? {};
  // larger symbols first, so small ones stay visible and clickable on top
  const symOrder = Object.entries(sym).sort((a, b) => b[1] - a[1]);

  return (
    <figure className={`africa-map m1-map${compact ? " m1-map--compact" : ""}`} aria-labelledby={`${uid}-cap`}>
      <div className="m1-map__wrap" ref={wrap} onMouseLeave={() => setTip(null)}>
        <svg ref={svgRef} viewBox={G.viewBox} role="img" aria-labelledby={`${uid}-t ${uid}-d`} preserveAspectRatio="xMidYMid meet">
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
            const fc = fillClass(iso);
            const cls = fc ?? "map-missing";
            const fill = fc ? undefined : `url(#${hatch})`;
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
                {s.small && !sym[iso] ? <circle cx={s.cx} cy={s.cy} r={7} className={`map-shape ${cls}`} fill={fill} /> : null}
              </Link>
            );
          })}
          <UnBoundaryLines />
          {G.countries[selected] ? <path d={G.countries[selected].d} className="m1-map__sel" aria-hidden="true" /> : null}
          {symOrder.map(([iso, r]) =>
            G.countries[iso] ? (
              <circle
                key={`s-${iso}`}
                cx={G.countries[iso].cx}
                cy={G.countries[iso].cy}
                r={r}
                className={`m1-sym${members && !members.has(iso) ? " m1-map__dim" : ""}${iso === selected ? " m1-sym--sel" : ""}`}
                aria-hidden="true"
                onMouseEnter={(e) => place(iso, e.clientX, e.clientY)}
                onMouseMove={(e) => place(iso, e.clientX, e.clientY)}
              />
            ) : null,
          )}
        </svg>
        {tip ? tooltip(tip) : null}
        <p className="small muted m1-map__attrib">{disclaimer}</p>
      </div>
      <figcaption id={`${uid}-cap`} className="m1-map__side">
        {aside}
        <p className="small m1-legend-title">
          <strong>{legendTitle}</strong>
        </p>
        <ul className="map-legend">
          {legend.map((b) => (
            <li key={`${b.cls}-${b.label}`}>
              {b.cls === "circle" ? (
                <svg width={2 * (b.r ?? 8) + 2} height={2 * (b.r ?? 8) + 2} aria-hidden="true">
                  <circle cx={(b.r ?? 8) + 1} cy={(b.r ?? 8) + 1} r={b.r ?? 8} className="m1-sym" />
                </svg>
              ) : (
                <svg width="18" height="12" aria-hidden="true">
                  <rect width="18" height="12" rx="2" className={`map-shape ${b.cls === "hatch" ? "" : b.cls}`} fill={b.cls === "hatch" ? `url(#${hatch})` : undefined} />
                </svg>
              )}
              {b.label}
            </li>
          ))}
          <li>
            <svg width="18" height="12" aria-hidden="true">
              <rect width="18" height="12" rx="2" className="map-shape map-other" />
            </svg>
            {t("map.other")}
          </li>
        </ul>
        {legendNotes}
        <p className="m1-map__export">
          <button type="button" className="btn btn--secondary btn--small" onClick={() => doExport("png")} disabled={busy !== null}>
            {busy === "png" ? t("m1.map.exporting") : t("m1.map.png")}
          </button>{" "}
          <button type="button" className="btn btn--secondary btn--small" onClick={() => doExport("pdf")} disabled={busy !== null}>
            {busy === "pdf" ? t("m1.map.exporting") : t("m1.map.pdf")}
          </button>
          {failed ? (
            <span role="alert" className="small m1-warn">
              {" "}
              {t("m1.map.exportFailed")}
            </span>
          ) : null}
        </p>
      </figcaption>
    </figure>
  );

  function tooltip(p: { iso: string; x: number; y: number }) {
    const w = wrap.current?.clientWidth ?? 600;
    const above = wrap.current && p.y > wrap.current.clientHeight * 0.6;
    return (
      <div className="chart__tooltip m1-map__tip" style={{ left: Math.max(4, Math.min(p.x + 12, w - 260)), top: above ? undefined : p.y + 14, bottom: above ? (wrap.current?.clientHeight ?? 0) - p.y + 14 : undefined }} aria-hidden="true">
        <div className="chart__tooltip-value">{names[p.iso] ?? p.iso}</div>
        {tipBody(p.iso)}
        <div className="small muted">{t("m1.map.select")}</div>
      </div>
    );
  }
}
