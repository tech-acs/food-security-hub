"use client";

import Link from "next/link";
import { useCallback, useEffect, useId, useRef, useState, type ReactNode } from "react";
import { AFRICA as G, UnBoundaryLines } from "@/components/map/UnBoundaries";
import { useI18n } from "@/components/Providers";
import { exportMap, type ExportLegendItem } from "./mapExport";

const VB = G.viewBox.split(/\s+/).map(Number);
/** Largest graduated symbol, in map units (the country with the most people in the phase). */
export const SYMBOL_MAX_R = Math.round(VB[2] * 0.045);
/** Most a reader can zoom in: an eighth of the frame's width. */
const MAX_ZOOM = 8;
const RELIEF = "/relief/africa-relief.webp";
type View = { x: number; y: number; w: number; h: number };
const FULL: View = { x: VB[0], y: VB[1], w: VB[2], h: VB[3] };
/** A view kept inside the frame, at the frame's aspect ratio, between full size and MAX_ZOOM. */
function clampView(v: View): View {
  const w = Math.min(FULL.w, Math.max(FULL.w / MAX_ZOOM, v.w));
  const h = (w * FULL.h) / FULL.w;
  return { w, h, x: Math.min(FULL.x + FULL.w - w, Math.max(FULL.x, v.x)), y: Math.min(FULL.y + FULL.h - h, Math.max(FULL.y, v.y)) };
}
// the relief image, read once as a data URL so exported maps carry it
let reliefData: Promise<string> | null = null;
const loadRelief = () =>
  (reliefData ??= fetch(RELIEF)
    .then((r) => (r.ok ? r.blob() : Promise.reject(new Error(String(r.status)))))
    .then((b) => new Promise<string>((ok, no) => { const fr = new FileReader(); fr.onload = () => ok(String(fr.result)); fr.onerror = () => no(fr.error); fr.readAsDataURL(b); }))
    .catch((e) => { reliefData = null; throw e; }));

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
  heading,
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
  /** A title above the map (the year or indicator of each map in a comparison). */
  heading?: string;
}) {
  const { t } = useI18n();
  const uid = useId().replace(/:/g, "");
  const wrap = useRef<HTMLDivElement>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const [tip, setTip] = useState<{ iso: string; x: number; y: number } | null>(null);
  const [busy, setBusy] = useState<"png" | "pdf" | null>(null);
  const [failed, setFailed] = useState(false);
  const hatch = `${uid}-hatch`;
  // zoom and pan: the SVG's view box; a drag that moved suppresses the click that ends it
  const [view, setView] = useState<View>(FULL);
  const k = FULL.w / view.w;
  const drag = useRef<{ px: number; py: number; v: View; moved: boolean } | null>(null);
  const suppress = useRef(false);
  const [relief, setRelief] = useState<string | null>(null);
  const [reliefOn, setReliefOn] = useState(false);
  const [reliefFailed, setReliefFailed] = useState(false);
  const zoomAt = useCallback((factor: number, fx = 0.5, fy = 0.5) => {
    setView((v) => {
      const w = v.w / factor;
      const h = (w * FULL.h) / FULL.w;
      return clampView({ w, h, x: v.x + (v.w - w) * fx, y: v.y + (v.h - h) * fy });
    });
  }, []);
  // Ctrl (or Cmd) + wheel zooms at the pointer; a plain wheel scrolls the page as usual
  useEffect(() => {
    const el = svgRef.current;
    if (!el) return;
    const on = (e: WheelEvent) => {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      const b = el.getBoundingClientRect();
      zoomAt(e.deltaY < 0 ? 1.25 : 0.8, (e.clientX - b.left) / b.width, (e.clientY - b.top) / b.height);
    };
    el.addEventListener("wheel", on, { passive: false });
    return () => el.removeEventListener("wheel", on);
  }, [zoomAt]);
  const toCountry = () => {
    const sel = svgRef.current?.querySelector<SVGPathElement>(".m1-map__sel");
    if (!sel) return;
    const b = sel.getBBox();
    const pad = 0.25;
    const w = Math.max(b.width * (1 + 2 * pad), ((b.height * (1 + 2 * pad)) * FULL.w) / FULL.h);
    const h = (w * FULL.h) / FULL.w;
    setView(clampView({ w, h, x: b.x + b.width / 2 - w / 2, y: b.y + b.height / 2 - h / 2 }));
  };
  const toggleRelief = async (on: boolean) => {
    setReliefOn(on);
    setReliefFailed(false);
    if (on && !relief) {
      try {
        setRelief(await loadRelief());
      } catch {
        setReliefFailed(true);
        setReliefOn(false);
      }
    }
  };

  const place = (iso: string, cx?: number, cy?: number) => {
    const box = wrap.current?.getBoundingClientRect();
    if (!box) return;
    let x: number, y: number;
    if (cx !== undefined && cy !== undefined) {
      x = cx - box.left;
      y = cy - box.top;
    } else {
      const s = G.countries[iso];
      const sc = Math.min(box.width / view.w, box.height / view.h);
      x = (box.width - view.w * sc) / 2 + (s.cx - view.x) * sc;
      y = (box.height - view.h * sc) / 2 + (s.cy - view.y) * sc;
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
        { title, subtitle, legendTitle, legend: [...legend, { cls: "map-other", label: t("map.other") }], notes: [...exportNotes, ...(reliefOn && relief ? [t("m1.zm.reliefCredit")] : [])], disclaimer, filename: exportName },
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
      {heading ? <h3 className="m1-map__heading">{heading}</h3> : null}
      <div className="m1-map__wrap" ref={wrap} onMouseLeave={() => setTip(null)}>
        <div className="m1-map__tools" role="group" aria-label={t("m1.zm.label")}>
          <button type="button" className="m1-map__tool" onClick={() => zoomAt(1.5)} disabled={k >= MAX_ZOOM - 0.01} aria-label={t("m1.zm.in")} title={t("m1.zm.in")}>
            +
          </button>
          <button type="button" className="m1-map__tool" onClick={() => zoomAt(1 / 1.5)} disabled={k <= 1.001} aria-label={t("m1.zm.out")} title={t("m1.zm.out")}>
            −
          </button>
          <button type="button" className="m1-map__tool m1-map__tool--text" onClick={toCountry} disabled={!G.countries[selected]}>
            {t("m1.zm.country")}
          </button>
          <button type="button" className="m1-map__tool m1-map__tool--text" onClick={() => setView(FULL)} disabled={k <= 1.001}>
            {t("m1.zm.reset")}
          </button>
          <label className="m1-map__tool m1-map__tool--text m1-map__relief">
            <input type="checkbox" checked={reliefOn} onChange={(e) => toggleRelief(e.target.checked)} /> {t("m1.zm.relief")}
          </label>
        </div>
        {reliefFailed ? (
          <p role="alert" className="small m1-warn m1-map__tool-msg">
            {t("m1.zm.reliefFailed")}
          </p>
        ) : null}
        <svg
          ref={svgRef}
          viewBox={`${view.x} ${view.y} ${view.w} ${view.h}`}
          role="group"
          aria-labelledby={`${uid}-t ${uid}-d`}
          preserveAspectRatio="xMidYMid meet"
          className={k > 1.001 ? "m1-map__svg--zoomed" : undefined}
          onPointerDown={(e) => {
            if (e.button !== 0 || k <= 1.001) return;
            drag.current = { px: e.clientX, py: e.clientY, v: view, moved: false };
          }}
          onPointerMove={(e) => {
            const d = drag.current;
            if (!d) return;
            const dx = e.clientX - d.px, dy = e.clientY - d.py;
            if (!d.moved && Math.hypot(dx, dy) < 5) return;
            if (!d.moved) e.currentTarget.setPointerCapture(e.pointerId);
            d.moved = true;
            const b = e.currentTarget.getBoundingClientRect();
            const sc = Math.min(b.width / d.v.w, b.height / d.v.h);
            setTip(null);
            setView(clampView({ ...d.v, x: d.v.x - dx / sc, y: d.v.y - dy / sc }));
          }}
          onPointerUp={() => {
            suppress.current = !!drag.current?.moved;
            drag.current = null;
          }}
          onPointerCancel={() => (drag.current = null)}
          onClickCapture={(e) => {
            if (suppress.current) {
              e.preventDefault();
              e.stopPropagation();
              suppress.current = false;
            }
          }}
        >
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
          {reliefOn && relief ? <image href={relief} x={FULL.x} y={FULL.y} width={FULL.w} height={FULL.h} preserveAspectRatio="none" className="m1-relief" aria-hidden="true" /> : null}
          <UnBoundaryLines />
          {G.countries[selected] ? <path d={G.countries[selected].d} className="m1-map__sel" aria-hidden="true" /> : null}
          {symOrder.map(([iso, r]) =>
            G.countries[iso] ? (
              <circle
                key={`s-${iso}`}
                cx={G.countries[iso].cx}
                cy={G.countries[iso].cy}
                r={r / k}
                className={`m1-sym${members && !members.has(iso) ? " m1-map__dim" : ""}${iso === selected ? " m1-sym--sel" : ""}`}
                aria-hidden="true"
                onMouseEnter={(e) => place(iso, e.clientX, e.clientY)}
                onMouseMove={(e) => place(iso, e.clientX, e.clientY)}
              />
            ) : null,
          )}
        </svg>
        {tip ? tooltip(tip) : null}
        <p className="small muted m1-map__attrib">
          {disclaimer}
          {reliefOn && relief ? ` ${t("m1.zm.reliefCredit")}` : ""}
        </p>
      </div>
      <p className="small muted m1-map__zoom-hint">{t("m1.zm.hint")}</p>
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
