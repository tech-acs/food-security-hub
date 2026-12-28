"use client";

import { useId, useState } from "react";
import { useI18n } from "@/components/Providers";
import { fmtInt, fmtMonth, na } from "@/lib/format";
import type { ConflictPoint } from "@/lib/types";
import { barPath, TableTwin, Tip, useWidth, zeroDomain } from "./chartKit";

const H = 200;
const M = { top: 12, right: 12, bottom: 28, left: 48 };

/**
 * Deaths in lethal organized violence per month (UCDP best estimate), last 36 months, as columns from zero. One
 * series, one axis. UCDP Candidate months (preliminary) are pale with a dashed outline and named in the legend,
 * the tooltip and the table, never by colour alone. A month that is not stored has no column and reads "n/a"; a
 * stored zero is a value. Tooltip on pointer and keyboard; a table twin underneath.
 */
export function ConflictChart({ points, title }: { points: ConflictPoint[]; title: string }) {
  const { t, locale } = useI18n();
  const uid = useId().replace(/:/g, "");
  const [wrap, W] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const vals = points.map((p) => p.deaths).filter((v): v is number => v !== null);
  const n = points.length;
  const dom = zeroDomain(Math.max(4, ...vals), 4); // counts: at least 0-4, so the ticks are whole numbers
  const iw = Math.max(160, W - M.left - M.right), ih = H - M.top - M.bottom;
  const band = iw / Math.max(1, n);
  const bw = Math.max(2, Math.min(16, band - 2));
  const cx = (i: number) => M.left + band * (i + 0.5);
  const yy = (v: number) => M.top + ih - (v / dom.hi) * ih;
  const every = Math.max(1, Math.ceil(70 / band));
  const hp = hover === null ? null : points[hover];
  const anyCandidate = points.some((p) => p.candidate);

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
    const r = e.currentTarget.getBoundingClientRect();
    setHover(Math.max(0, Math.min(n - 1, Math.floor((e.clientX - r.left) / band))));
  };
  const range = (p: ConflictPoint) =>
    p.deaths_low !== null && p.deaths_high !== null && (p.deaths_low !== p.deaths || p.deaths_high !== p.deaths)
      ? `${fmtInt(p.deaths_low, locale)}–${fmtInt(p.deaths_high, locale)}`
      : null;

  return (
    <figure className="chart m1-chart cf-chart" aria-labelledby={`${uid}-t`}>
      <figcaption id={`${uid}-t`} className="chart__title">
        {title}
      </figcaption>
      <ul className="m1-legend cf-legend" aria-label={title}>
        <li>
          <span className="cf-key" aria-hidden="true" />
          {t("m1.cf.deathsBest")}
        </li>
        {anyCandidate ? (
          <li>
            <span className="cf-key cf-key--candidate" aria-hidden="true" />
            {t("m1.cf.candidate")}
          </li>
        ) : null}
      </ul>
      {vals.length ? (
        <div className="chart__plot" ref={wrap} tabIndex={0} role="group" onKeyDown={onKey} onBlur={() => setHover(null)} aria-label={`${title}. ${t("era5.keys")}`}>
          <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} aria-hidden="true">
            {dom.ticks.map((v) => (
              <g key={v}>
                <line className={v === 0 ? "axisline" : "gridline"} x1={M.left} x2={M.left + iw} y1={yy(v)} y2={yy(v)} />
                <text className="axis-text" x={M.left - 6} y={yy(v) + 4} textAnchor="end">
                  {fmtInt(v, locale)}
                </text>
              </g>
            ))}
            {points.map((p, i) =>
              p.deaths ? (
                <path
                  key={p.month}
                  d={barPath(cx(i) - bw / 2, yy(p.deaths), bw, yy(0) - yy(p.deaths), "up")}
                  className={`cf-bar${p.candidate ? " cf-bar--candidate" : ""}${hover === i ? " cf-bar--active" : ""}`}
                />
              ) : null,
            )}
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
                <strong>{hp.deaths === null ? na(locale) : fmtInt(hp.deaths, locale)}</strong> {t("m1.cf.deathsUnit")}
                {range(hp) ? <span className="muted"> ({range(hp)})</span> : null}
              </div>
              <div className="muted">
                {hp.events === null ? na(locale) : fmtInt(hp.events, locale)} {t("m1.cf.eventsUnit")}
                {hp.candidate ? ` · ${t("m1.cf.candidateShort")}` : ""}
              </div>
            </Tip>
          ) : null}
        </div>
      ) : (
        <p className="small muted">{t("m1.cf.noSeries")}</p>
      )}
      <TableTwin summary={t("era5.table")}>
        <table className="data data--compact">
          <caption className="visually-hidden">{title}</caption>
          <thead>
            <tr>
              <th scope="col">{t("era5.month")}</th>
              <th scope="col" className="num">
                {t("m1.cf.deathsCol")}
              </th>
              <th scope="col" className="num">
                {t("m1.cf.rangeCol")}
              </th>
              <th scope="col" className="num">
                {t("m1.cf.eventsCol")}
              </th>
            </tr>
          </thead>
          <tbody>
            {[...points].reverse().map((p) => (
              <tr key={p.month}>
                <th scope="row">
                  {fmtMonth(p.month, locale)}
                  {p.candidate ? <span className="muted small"> ({t("m1.cf.candidateShort")})</span> : null}
                </th>
                <td className="num">{p.deaths === null ? na(locale) : fmtInt(p.deaths, locale)}</td>
                <td className="num">{range(p) ?? "–"}</td>
                <td className="num">{p.events === null ? na(locale) : fmtInt(p.events, locale)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableTwin>
    </figure>
  );
}
