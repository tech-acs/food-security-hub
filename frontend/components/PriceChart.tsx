"use client";

import { useEffect, useId, useMemo, useRef, useState } from "react";
import type { EvidenceType, SeriesPoint } from "@/lib/types";
import type { CompactSeries } from "@/lib/compactSeries";
import { fmtMonth, fmtNumber, na } from "@/lib/format";
import { useI18n } from "./Providers";

/**
 * Accessible single-axis SVG line chart for one price series (one unit, one currency, one price type).
 * - months without an observation break the line (no interpolation)
 * - flagged points get a hollow marker; markers otherwise appear only on hover/focus
 * - crosshair + tooltip on pointer and keyboard (←/→, Home/End, Esc)
 */

const HEIGHT = 300;
const M = { top: 14, right: 18, bottom: 46, left: 66 };

function monthIndex(iso: string): number {
  const y = Number(iso.slice(0, 4));
  const m = Number(iso.slice(5, 7));
  return y * 12 + (m - 1);
}

function niceStep(range: number, count: number): number {
  const raw = range / Math.max(1, count);
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const norm = raw / mag;
  const nice = norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 5 ? 5 : 10;
  return nice * mag;
}

function niceDomain(min: number, max: number, count = 5): { lo: number; hi: number; ticks: number[] } {
  if (min === max) {
    const pad = Math.abs(min) * 0.1 || 1;
    min -= pad;
    max += pad;
  }
  const step = niceStep(max - min, count);
  const lo = Math.floor(min / step) * step;
  const hi = Math.ceil(max / step) * step;
  const ticks: number[] = [];
  for (let v = lo; v <= hi + step / 2; v += step) ticks.push(Number(v.toPrecision(12)));
  return { lo, hi, ticks };
}

function expand(c: CompactSeries): SeriesPoint[] {
  return c.p.map(([period, value, orig, flags, ou, ev], i) => ({
    observation_id: `${period}#${i}`,
    period_start: period,
    value,
    original_value: orig === "=" ? value : orig,
    original_unit: ou === undefined ? c.original_unit : ou,
    flags,
    evidence_type: (ev ?? c.evidence_type) as EvidenceType,
  }));
}

export function PriceChart({
  series,
  title,
  subtitle,
}: {
  series: CompactSeries;
  title: string;
  subtitle?: string;
}) {
  const { locale, t } = useI18n();
  const wrapRef = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(720);
  const [active, setActive] = useState<number | null>(null);
  const [kbd, setKbd] = useState(false);
  const descId = useId();

  useEffect(() => {
    const el = wrapRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver((entries) => {
      const w = Math.round(entries[0]?.contentRect.width ?? 720);
      if (w > 0) setWidth(Math.max(280, w));
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const points = useMemo(() => expand(series), [series]);
  const pts: (SeriesPoint & { mi: number })[] = useMemo(
    () =>
      points
        .filter((p) => p.value !== null && Number.isFinite(p.value))
        .map((p) => ({ ...p, mi: monthIndex(p.period_start) }))
        .sort((a, b) => a.mi - b.mi),
    [points],
  );

  const geo = useMemo(() => {
    if (pts.length === 0) return null;
    const innerW = width - M.left - M.right;
    const innerH = HEIGHT - M.top - M.bottom;
    let x0 = pts[0].mi;
    let x1 = pts[pts.length - 1].mi;
    if (x0 === x1) {
      x0 -= 1;
      x1 += 1;
    }
    const values = pts.map((p) => p.value);
    const yd = niceDomain(Math.min(...values), Math.max(...values), innerH < 220 ? 4 : 5);
    const sx = (mi: number) => M.left + ((mi - x0) / (x1 - x0)) * innerW;
    const sy = (v: number) => M.top + innerH - ((v - yd.lo) / (yd.hi - yd.lo)) * innerH;

    // Segments: break wherever consecutive observations are more than one month apart.
    const segments: (typeof pts)[] = [];
    let cur: typeof pts = [];
    pts.forEach((p, i) => {
      if (i > 0 && p.mi - pts[i - 1].mi > 1) {
        segments.push(cur);
        cur = [];
      }
      cur.push(p);
    });
    if (cur.length) segments.push(cur);

    // X ticks: January of selected years, or quarters for short series.
    const spanMonths = x1 - x0;
    const xticks: { mi: number; label: string }[] = [];
    if (spanMonths <= 30) {
      const stride = spanMonths <= 12 ? 2 : 3;
      for (let mi = Math.ceil(x0 / stride) * stride; mi <= x1; mi += stride) {
        const y = Math.floor(mi / 12);
        const m = (mi % 12) + 1;
        xticks.push({ mi, label: fmtMonth(`${y}-${String(m).padStart(2, "0")}-01`, locale) });
      }
    } else {
      const years = Math.ceil(spanMonths / 12);
      const maxTicks = Math.max(2, Math.floor(innerW / 70));
      const yStride = [1, 2, 5, 10].find((s) => years / s <= maxTicks) ?? 10;
      const firstYear = Math.ceil(x0 / 12);
      for (let y = Math.ceil(firstYear / yStride) * yStride; y * 12 <= x1; y += yStride) {
        xticks.push({ mi: y * 12, label: String(y) });
      }
    }
    return { innerW, innerH, sx, sy, yd, segments, xticks, x0, x1 };
  }, [pts, width, locale]);

  if (pts.length === 0 || !geo) {
    return <p className="muted">{t("chart.noSeries")}</p>;
  }

  const { sx, sy, yd, segments, xticks, innerH, innerW } = geo;
  const unit = series.unit;
  const flagged = pts.filter((p) => p.flags.length > 0);
  const gaps = segments.length - 1;
  const minP = pts.reduce((a, b) => (b.value < a.value ? b : a));
  const maxP = pts.reduce((a, b) => (b.value > a.value ? b : a));
  const last = pts[pts.length - 1];
  const fmtV = (v: number) => fmtNumber(v, locale, 2);

  const summary =
    locale === "fr"
      ? `${title}. Courbe de ${pts.length} points mensuels en ${unit}, de ${fmtMonth(pts[0].period_start, locale)} à ${fmtMonth(last.period_start, locale)}. Minimum ${fmtV(minP.value)} ${unit} (${fmtMonth(minP.period_start, locale)}), maximum ${fmtV(maxP.value)} ${unit} (${fmtMonth(maxP.period_start, locale)}), dernière valeur ${fmtV(last.value)} ${unit} (${fmtMonth(last.period_start, locale)}). ${gaps} interruption(s), ${flagged.length} point(s) signalé(s). Le tableau de données suit.`
      : `${title}. Line of ${pts.length} monthly points in ${unit}, from ${fmtMonth(pts[0].period_start, locale)} to ${fmtMonth(last.period_start, locale)}. Minimum ${fmtV(minP.value)} ${unit} (${fmtMonth(minP.period_start, locale)}), maximum ${fmtV(maxP.value)} ${unit} (${fmtMonth(maxP.period_start, locale)}), latest ${fmtV(last.value)} ${unit} (${fmtMonth(last.period_start, locale)}). ${gaps} gap(s) in time, ${flagged.length} flagged point(s). The data table follows.`;

  const a = active !== null ? pts[active] : null;

  function nearest(clientX: number) {
    const el = wrapRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const scale = width / rect.width;
    const x = (clientX - rect.left) * scale;
    const mi = geo!.x0 + ((x - M.left) / geo!.innerW) * (geo!.x1 - geo!.x0);
    let best = 0;
    let bestD = Infinity;
    for (let i = 0; i < pts.length; i++) {
      const d = Math.abs(pts[i].mi - mi);
      if (d < bestD) {
        bestD = d;
        best = i;
      }
    }
    setKbd(false);
    setActive(best);
  }

  function onKey(e: React.KeyboardEvent) {
    let next: number | null = active;
    if (e.key === "ArrowRight") next = active === null ? 0 : Math.min(pts.length - 1, active + 1);
    else if (e.key === "ArrowLeft") next = active === null ? pts.length - 1 : Math.max(0, active - 1);
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = pts.length - 1;
    else if (e.key === "Escape") next = null;
    else return;
    e.preventDefault();
    setKbd(true);
    setActive(next);
  }

  const tipLeft = a ? (sx(a.mi) / width) * 100 : 0;
  const tipOnLeft = a ? sx(a.mi) > width * 0.6 : false;
  const announce = a
    ? `${fmtMonth(a.period_start, locale)}: ${fmtV(a.value)} ${unit}. ${t("common.original")}: ${
        a.original_value !== null ? `${fmtV(a.original_value)} ${a.original_unit ?? ""}` : na(locale)
      }. ${t("common.flags")}: ${a.flags.length ? a.flags.join(", ") : t("common.none")}.`
    : "";

  return (
    <figure className="chart" style={{ margin: 0 }}>
      <figcaption>
        <p className="chart__title">{title}</p>
        {subtitle ? <p className="chart__sub">{subtitle}</p> : null}
      </figcaption>
      <div
        ref={wrapRef}
        className="chart__plot"
        tabIndex={0}
        role="group"
        aria-label={summary}
        aria-describedby={descId}
        onKeyDown={onKey}
        onFocus={() => {
          if (active === null) {
            setKbd(true);
            setActive(pts.length - 1);
          }
        }}
        onBlur={() => setActive(null)}
        onPointerMove={(e) => nearest(e.clientX)}
        onPointerLeave={() => {
          if (!kbd) setActive(null);
        }}
      >
        <svg viewBox={`0 0 ${width} ${HEIGHT}`} aria-hidden="true" focusable="false">
          {/* grid + y axis */}
          {yd.ticks.map((v) => (
            <g key={v}>
              <line className="gridline" x1={M.left} x2={M.left + innerW} y1={sy(v)} y2={sy(v)} />
              <text className="axis-text" x={M.left - 8} y={sy(v)} dy="0.32em" textAnchor="end">
                {fmtNumber(v, locale, 2)}
              </text>
            </g>
          ))}
          <text
            className="axis-title"
            transform={`translate(14 ${M.top + innerH / 2}) rotate(-90)`}
            textAnchor="middle"
          >
            {unit}
          </text>
          {/* x axis */}
          <line className="axisline" x1={M.left} x2={M.left + innerW} y1={M.top + innerH} y2={M.top + innerH} />
          {xticks.map((tk) => (
            <g key={tk.mi}>
              <line className="axisline" x1={sx(tk.mi)} x2={sx(tk.mi)} y1={M.top + innerH} y2={M.top + innerH + 5} />
              <text className="axis-text" x={sx(tk.mi)} y={M.top + innerH + 18} textAnchor="middle">
                {tk.label}
              </text>
            </g>
          ))}
          <text className="axis-title" x={M.left + innerW / 2} y={HEIGHT - 6} textAnchor="middle">
            {locale === "fr" ? "Mois (début de période)" : "Month (period start)"}
          </text>

          {/* series */}
          {segments.map((seg, i) =>
            seg.length > 1 ? (
              <path
                key={i}
                className="series-line"
                stroke="var(--series-1)"
                d={seg.map((p, j) => `${j === 0 ? "M" : "L"}${sx(p.mi).toFixed(1)},${sy(p.value).toFixed(1)}`).join("")}
              />
            ) : (
              <circle key={i} cx={sx(seg[0].mi)} cy={sy(seg[0].value)} r={2.5} fill="var(--series-1)" />
            ),
          )}
          {flagged.map((p) => (
            <circle
              key={p.observation_id}
              cx={sx(p.mi)}
              cy={sy(p.value)}
              r={4.5}
              fill="var(--chart-surface)"
              stroke="var(--series-1)"
              strokeWidth={2}
            />
          ))}

          {a ? (
            <g>
              <line className="crosshair" x1={sx(a.mi)} x2={sx(a.mi)} y1={M.top} y2={M.top + innerH} />
              <circle
                cx={sx(a.mi)}
                cy={sy(a.value)}
                r={5.5}
                fill={a.flags.length ? "var(--chart-surface)" : "var(--series-1)"}
                stroke={a.flags.length ? "var(--series-1)" : "var(--chart-surface)"}
                strokeWidth={2}
              />
            </g>
          ) : null}
        </svg>

        {a ? (
          <div
            className="chart__tooltip"
            style={
              tipOnLeft
                ? { right: `calc(${100 - tipLeft}% + 12px)`, top: 8 }
                : { left: `calc(${tipLeft}% + 12px)`, top: 8 }
            }
          >
            <div className="muted">{fmtMonth(a.period_start, locale)}</div>
            <div className="chart__tooltip-value">
              <span className="chart__tooltip-key" style={{ background: "var(--series-1)" }} aria-hidden="true" />
              {fmtV(a.value)} {unit}
            </div>
            <div>
              {t("common.original")}: {a.original_value !== null ? `${fmtV(a.original_value)} ${a.original_unit ?? ""}` : na(locale)}
            </div>
            <div>
              {t("common.flags")}: {a.flags.length ? a.flags.join(", ") : t("common.none")}
            </div>
            <div className="muted">{a.evidence_type}</div>
          </div>
        ) : null}
      </div>
      <p id={descId} className="visually-hidden">
        {t("chart.keyboard")}
      </p>
      <p className="visually-hidden" aria-live="polite">
        {kbd ? announce : ""}
      </p>
      <div className="chart__legend">
        <span>
          <svg width="22" height="10" aria-hidden="true">
            <line x1="1" x2="21" y1="5" y2="5" stroke="var(--series-1)" strokeWidth="2" />
          </svg>{" "}
          {series.price_type} · {series.currency} · {unit}
        </span>
        <span>
          <svg width="14" height="14" aria-hidden="true">
            <circle cx="7" cy="7" r="4.5" fill="var(--chart-surface)" stroke="var(--series-1)" strokeWidth="2" />
          </svg>{" "}
          {t("chart.hollow")} ({flagged.length})
        </span>
        <span>{t("chart.gaps")} ({gaps})</span>
      </div>
    </figure>
  );
}
