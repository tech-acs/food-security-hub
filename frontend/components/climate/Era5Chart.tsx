"use client";

import { useId, useState } from "react";
import { useI18n } from "@/components/Providers";
import { fmtMonth, fmtNumber, na } from "@/lib/format";
import type { Era5Point } from "@/lib/types";
import { barPath, TableTwin, Tip, useWidth, zeroDomain } from "../foodsec/m1/chartKit";

const H = 190;
const M = { top: 12, right: 12, bottom: 28, left: 44 };

/** Column with its data end rounded 4px and its baseline end square, growing up or down from the baseline. */
function columnPath(x: number, base: number, w: number, end: number, r = 4): string {
  if (end <= base) return barPath(x, end, w, base - end, "up", r);
  const h = end - base;
  if (w <= 0 || h <= 0) return "";
  const rr = Math.min(r, h, w / 2);
  return `M${x},${base}V${end - rr}Q${x},${end} ${x + rr},${end}H${x + w - rr}Q${x + w},${end} ${x + w},${end - rr}V${base}Z`;
}

/**
 * National ERA5-Land series of the last 24 months as columns that diverge from normal: the temperature anomaly from
 * 0 °C, soil moisture from 100 % of the 1991-2020 average. One axis per chart. Warm/dry columns take the warm pole
 * of the diverging pair, cool/wet the cool pole; preliminary months (ERA5-Land-T) are pale with a dashed outline. Tooltip on pointer
 * and keyboard; a table twin underneath.
 */
export function Era5Chart({ kind, points }: { kind: "t" | "sm"; points: Era5Point[] }) {
  const { t, locale } = useI18n();
  const uid = useId().replace(/:/g, "");
  const [wrap, W] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const ref = kind === "t" ? 0 : 100;
  const title = t(kind === "t" ? "era5.chartT" : "era5.chartSm");
  const val = (p: Era5Point) => (kind === "t" ? p.t2m_anom_c : p.sm_pct);
  const fmt = (v: number | null) =>
    v === null ? na(locale) : kind === "t" ? `${v > 0 ? "+" : v < 0 ? "−" : ""}${fmtNumber(Math.abs(v), locale, 1)} °C` : `${fmtNumber(v, locale, 0)}%`;
  // warm = above normal for temperature, below normal (drier) for soil moisture
  const side = (v: number) => (v === ref ? "mid" : (v > ref) === (kind === "t") ? "warm" : "cool");
  const word = (v: number) =>
    v === ref ? "" : kind === "t" ? t(v > ref ? "era5.warm" : "era5.cool") : t(v > ref ? "era5.wet" : "era5.dry");

  const vals = points.map(val).filter((v): v is number => v !== null);
  if (!vals.length)
    return kind === "sm" ? (
      <figure className="chart era5-chart" aria-labelledby={`${uid}-t`}>
        <figcaption id={`${uid}-t`} className="chart__title">
          {title}
        </figcaption>
        <p className="small muted">{t("era5.chartSmNone")}</p>
      </figure>
    ) : null;
  const dom = zeroDomain(Math.max(...vals.map((v) => Math.abs(v - ref)), kind === "t" ? 1 : 20), 2);
  const ticks = [...dom.ticks.slice(1).map((d) => ref - d).reverse(), ref, ...dom.ticks.slice(1).map((d) => ref + d)];
  const iw = Math.max(160, W - M.left - M.right), ih = H - M.top - M.bottom;
  const n = points.length;
  const band = iw / n;
  const bw = Math.max(2, Math.min(18, band - 2));
  const cx = (i: number) => M.left + band * (i + 0.5);
  const yy = (v: number) => M.top + ih / 2 - ((v - ref) / dom.hi) * (ih / 2);
  const every = Math.max(1, Math.ceil(70 / band));
  const tickFmt = (v: number) => (kind === "t" ? `${v > 0 ? "+" : v < 0 ? "−" : ""}${fmtNumber(Math.abs(v), locale, 1)}` : `${fmtNumber(v, locale, 0)}`);

  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowRight") setHover((h) => (h === null ? 0 : Math.min(n - 1, h + 1)));
    else if (e.key === "ArrowLeft") setHover((h) => (h === null ? n - 1 : Math.max(0, h - 1)));
    else if (e.key === "Home") setHover(0);
    else if (e.key === "End") setHover(n - 1);
    else if (e.key === "Escape") setHover(null);
    else return;
    e.preventDefault();
  };
  const onMove = (e: React.PointerEvent<SVGRectElement>) => {
    const box = (e.currentTarget.ownerSVGElement as SVGSVGElement).getBoundingClientRect();
    const i = Math.floor((e.clientX - box.left - M.left) / band);
    setHover(Math.max(0, Math.min(n - 1, i)));
  };
  const hp = hover === null ? null : points[hover];
  const hv = hp ? val(hp) : null;

  return (
    <figure className="chart era5-chart" aria-labelledby={`${uid}-t`}>
      <figcaption id={`${uid}-t`} className="chart__title">
        {title}
      </figcaption>
      <ul className="chart__legend era5-legend" aria-label={title}>
        <li>
          <span className="era5-key era5-key--warm" aria-hidden="true" />
          {kind === "t" ? t("era5.warm") : t("era5.dry")}
        </li>
        <li>
          <span className="era5-key era5-key--cool" aria-hidden="true" />
          {kind === "t" ? t("era5.cool") : t("era5.wet")}
        </li>
        {points.some((p) => p.prelim) ? (
          <li>
            <span className="era5-key era5-key--prelim" aria-hidden="true" />
            {t("climate.prelimShort")}
          </li>
        ) : null}
      </ul>
      <div className="chart__plot" ref={wrap} tabIndex={0} role="group" onKeyDown={onKey} onBlur={() => setHover(null)} aria-label={`${title}. ${t("era5.keys")}`}>
        <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} aria-hidden="true">
          {ticks.map((v) => (
            <g key={v}>
              <line className={v === ref ? "axisline" : "gridline"} x1={M.left} x2={M.left + iw} y1={yy(v)} y2={yy(v)} />
              <text className="axis-text" x={M.left - 6} y={yy(v) + 4} textAnchor="end">
                {tickFmt(v)}
              </text>
            </g>
          ))}
          {points.map((p, i) => {
            const v = val(p);
            if (v === null) return null;
            const s = side(v);
            return (
              <path
                key={p.month}
                d={columnPath(cx(i) - bw / 2, yy(ref), bw, yy(v))}
                className={`era5-bar era5-bar--${s}${p.prelim ? " era5-bar--prelim" : ""}${hover === i ? " era5-bar--active" : ""}`}
              />
            );
          })}
          {points.map((p, i) =>
            i % every === 0 ? (
              <text key={p.month} className="axis-text" x={cx(i)} y={H - 8} textAnchor="middle">
                {fmtMonth(p.month, locale)}
              </text>
            ) : null,
          )}
          {hover !== null ? <line className="crosshair" x1={cx(hover)} x2={cx(hover)} y1={M.top} y2={M.top + ih} /> : null}
          <rect x={M.left} y={M.top} width={iw} height={ih} fill="transparent" onPointerMove={onMove} onPointerLeave={() => setHover(null)} onPointerDown={onMove} />
        </svg>
        {hp ? (
          <Tip x={cx(hover!)} y={M.top} width={W}>
            <div className="chart__tooltip-value">{fmtMonth(hp.month, locale)}</div>
            <div>
              <strong>{fmt(hv)}</strong>
              {hv !== null && word(hv) ? <span className="muted"> ({word(hv)})</span> : null}
              {hp.prelim ? <span className="muted"> · {t("climate.prelimShort")}</span> : null}
            </div>
          </Tip>
        ) : null}
      </div>
      <TableTwin summary={t("era5.table")}>
        <table className="data data--compact">
          <caption className="visually-hidden">{title}</caption>
          <thead>
            <tr>
              <th scope="col">{t("era5.month")}</th>
              <th scope="col" className="num">
                {kind === "t" ? t("era5.tAnomCol") : t("era5.smPctCol")}
              </th>
            </tr>
          </thead>
          <tbody>
            {points.map((p) => (
              <tr key={p.month}>
                <th scope="row">{fmtMonth(p.month, locale)}</th>
                <td className="num">
                  {fmt(val(p))}
                  {p.prelim ? <span className="muted small"> ({t("climate.prelimShort")})</span> : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableTwin>
    </figure>
  );
}
