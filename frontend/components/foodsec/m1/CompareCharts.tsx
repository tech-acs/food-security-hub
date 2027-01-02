"use client";

import Link from "next/link";
import { useId, useState } from "react";
import type { FsAnalysis } from "@/lib/types";
import type { M1Pt } from "@/lib/m1";
import { fmtInt, fmtMonth, fmtNumber, fmtShare } from "@/lib/format";
import { useI18n } from "@/components/Providers";
import { barPath, TableTwin, Tip, useWidth, zeroDomain } from "./chartKit";

// ------------------------------------------------------------------ acute: Phase 3+ by analysis period
const AH = 240;
const AM = { top: 12, right: 12, bottom: 44, left: 56 };

/** Columns of people in Phase 3+, one per analysis period: current and projected as two series, partial-area
 * analyses hatched. Per-column tooltip (pointer and keyboard). */
export function AcuteColumns({ periods, title }: { periods: FsAnalysis[]; title: string }) {
  const { locale, t } = useI18n();
  const uid = useId().replace(/:/g, "");
  const [wrap, W] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const rows = periods.filter((p) => p.phase3plus !== null);
  if (!rows.length) return null;
  const dom = zeroDomain(Math.max(...rows.map((r) => r.phase3plus ?? 0)));
  const iw = Math.max(120, W - AM.left - AM.right), ih = AH - AM.top - AM.bottom;
  const band = iw / rows.length;
  const bw = Math.max(4, Math.min(34, band - 2));
  const yy = (v: number) => AM.top + ih - (v / dom.hi) * ih;
  const short = (v: number) => (v >= 1e6 ? `${fmtNumber(v / 1e6, locale, 1)} M` : v >= 1e3 ? `${fmtNumber(v / 1e3, locale, 0)} k` : fmtInt(v, locale));
  const every = Math.max(1, Math.ceil(rows.length / Math.max(2, Math.floor(iw / 70))));
  const partial = (r: FsAnalysis) => r.flags.includes("partial_area_coverage");
  const onKey = (e: React.KeyboardEvent) => {
    const n = rows.length;
    if (e.key === "ArrowRight") setHover((h) => (h === null ? 0 : Math.min(n - 1, h + 1)));
    else if (e.key === "ArrowLeft") setHover((h) => (h === null ? n - 1 : Math.max(0, h - 1)));
    else if (e.key === "Escape") setHover(null);
    else return;
    e.preventDefault();
  };
  const h = hover === null ? null : rows[hover];
  return (
    <figure className="chart m1-chart" aria-labelledby={`${uid}-t`}>
      <figcaption id={`${uid}-t`} className="chart__title">
        {title}
      </figcaption>
      <ul className="chart__legend m1-legend">
        <li>
          <span className="m1-swatch m1-k2" aria-hidden="true" />
          {t("fs.current")}
        </li>
        <li>
          <span className="m1-swatch m1-k3" aria-hidden="true" />
          {t("fs.projected")}
        </li>
        {rows.some(partial) ? (
          <li>
            <svg width="14" height="12" aria-hidden="true">
              <rect width="14" height="12" rx="2" className="m1-hatch-base" />
              <rect width="14" height="12" rx="2" fill={`url(#${uid}-hatch)`} />
            </svg>
            {t("m1.a.partial")}
          </li>
        ) : null}
      </ul>
      <div className="chart__plot" ref={wrap} tabIndex={0} role="group" onKeyDown={onKey} onBlur={() => setHover(null)} onPointerLeave={() => setHover(null)} aria-label={`${title}. ${t("m1.ch.keys")}`}>
        <svg width={W} height={AH} viewBox={`0 0 ${W} ${AH}`} aria-hidden="true">
          <defs>
            <pattern id={`${uid}-hatch`} width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
              <line x1="0" y1="0" x2="0" y2="5" className="m1-hatch" />
            </pattern>
          </defs>
          {dom.ticks.map((v) => (
            <g key={v}>
              <line className="gridline" x1={AM.left} x2={AM.left + iw} y1={yy(v)} y2={yy(v)} />
              <text className="axis-text" x={AM.left - 6} y={yy(v) + 4} textAnchor="end">
                {short(v)}
              </text>
            </g>
          ))}
          {rows.map((r, i) => {
            const cx = AM.left + band * i + band / 2;
            const v = r.phase3plus ?? 0;
            const d = barPath(cx - bw / 2, yy(v), bw, AM.top + ih - yy(v), "up");
            return (
              <g key={`${r.period_start}${r.situation}${i}`} onPointerEnter={() => setHover(i)} onPointerDown={() => setHover(i)}>
                <rect x={AM.left + band * i} y={AM.top} width={band} height={ih} fill="transparent" />
                <path d={d} className={`m1-col m1-f${r.situation === "current" ? 2 : 3}${hover === i ? " is-active" : ""}`} />
                {partial(r) ? <path d={d} fill={`url(#${uid}-hatch)`} /> : null}
                {i % every === 0 ? (
                  <text className="axis-text" x={cx} y={AH - 26} textAnchor="middle">
                    {fmtMonth(r.period_start, locale)}
                  </text>
                ) : null}
              </g>
            );
          })}
        </svg>
        {h ? (
          <Tip x={AM.left + band * (hover ?? 0) + band / 2} y={AM.top} width={W}>
            <div className="chart__tooltip-value">{fmtInt(h.phase3plus, locale)}</div>
            <div>{t("fs.phase3")}</div>
            <div className="muted">
              {h.situation === "current" ? t("fs.current") : t("fs.projected")} · {fmtMonth(h.period_start, locale)} – {fmtMonth(h.period_end, locale)}
            </div>
            <div className="muted">
              {h.share_phase3plus_pct !== null ? `${fmtShare(h.share_phase3plus_pct, locale)} ${t("fs.shareAnalysed")}` : null}
            </div>
            <div className="muted">{h.classification_system}</div>
            {partial(h) ? <div className="m1-warn">{t("m1.a.partial")}</div> : null}
          </Tip>
        ) : null}
      </div>
    </figure>
  );
}

// ------------------------------------------------------------------ ranked bars across a group
export interface RankRow {
  iso3: string;
  name: string;
  v: number;
  period: string;
  flags: string[];
  href: string;
  /** Acute values: coverage in words with the share of the national population, shown beside every value. */
  coverage?: string;
  /** Not comparable (partial or unknown coverage): drawn hatched, never in the median. */
  partial?: boolean;
  validity?: string;
}

const RH = 20;
const RM = { top: 22, right: 64, bottom: 8, left: 132 };
const RM_COV = 150; // room for the coverage beside each value

/** One bar per country, longest first, the selected country in the series colour and the others neutral, with
 * the group median as a reference line. Every row links to the country. */
export function RankedBars({ rows, selected, median, fmt, title }: { rows: RankRow[]; selected: string; median: number | null; fmt: (v: number, flags?: string[]) => string; title: string }) {
  const { t } = useI18n();
  const uid = useId().replace(/:/g, "");
  const [wrap, W] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<string | null>(null);
  if (!rows.length) return <p className="small muted">{t("m1.c.none")}</p>;
  const sorted = [...rows].sort((a, b) => b.v - a.v);
  const dom = zeroDomain(Math.max(...sorted.map((r) => r.v), median ?? 0));
  const right = rows.some((r) => r.coverage) ? RM_COV : RM.right;
  const iw = Math.max(80, W - RM.left - right);
  const H = RM.top + RM.bottom + sorted.length * RH;
  const x = (v: number) => RM.left + (v / dom.hi) * iw;
  const hr = sorted.find((r) => r.iso3 === hover);
  const hi = hr ? sorted.indexOf(hr) : -1;
  return (
    <figure className="chart m1-chart" aria-labelledby={`${uid}-t`}>
      <figcaption id={`${uid}-t`} className="chart__title">
        {title}
      </figcaption>
      <div className="chart__plot m1-scroll" ref={wrap} onPointerLeave={() => setHover(null)}>
        <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="group" aria-label={title}>
          {median !== null ? (
            <g aria-hidden="true">
              <line className="m1-median" x1={x(median)} x2={x(median)} y1={RM.top - 6} y2={H - RM.bottom} />
              <text className="axis-text" x={x(median)} y={RM.top - 9} textAnchor="middle">
                {t("m1.c.median")} {fmt(median)}
              </text>
            </g>
          ) : null}
          {sorted.map((r, i) => {
            const y = RM.top + i * RH;
            const sel = r.iso3 === selected;
            return (
              <Link
                key={r.iso3}
                href={r.href}
                scroll={false}
                aria-label={`${r.name} ${fmt(r.v, r.flags)}${r.coverage ? ` · ${r.coverage}` : ""} (${r.period}${r.validity ? `; ${r.validity}` : ""})`}
                className="m1-rowlink"
                onPointerEnter={() => setHover(r.iso3)}
                onFocus={() => setHover(r.iso3)}
                onBlur={() => setHover(null)}
              >
                <rect x={0} y={y} width={W} height={RH} fill="transparent" />
                <text className={`axis-text${sel ? " m1-strong" : ""}`} x={RM.left - 8} y={y + 14} textAnchor="end">
                  {r.name.length > 18 ? `${r.name.slice(0, 17)}…` : r.name}
                </text>
                {" "}
                <path d={barPath(RM.left, y + 3, x(r.v) - RM.left, RH - 6, "right")} className={`m1-bar${sel ? " m1-bar--sel" : ""}${hover === r.iso3 ? " is-active" : ""}${r.partial ? " m1-bar--partial" : ""}`} />
                <text className={`axis-text${sel ? " m1-strong" : ""}`} x={x(r.v) + 5} y={y + 14}>
                  {fmt(r.v, r.flags)}
                  {r.coverage ? <tspan className={r.partial ? "m1-warn-text" : "m1-muted-text"}> · {r.coverage}</tspan> : null}
                </text>
              </Link>
            );
          })}
        </svg>
        {hr ? (
          <Tip x={x(hr.v)} y={RM.top + hi * RH + RH} width={W}>
            <div className="chart__tooltip-value">{hr.name}</div>
            <div>
              <strong>{fmt(hr.v, hr.flags)}</strong> <span className="muted">({hr.period})</span>
            </div>
            {hr.coverage ? <div className={hr.partial ? "m1-warn" : "muted"}>{hr.coverage}</div> : null}
            {hr.validity ? <div className="muted">{hr.validity}</div> : null}
            {hr.partial ? <div className="m1-warn">{t("m1.c.notInMedian")}</div> : null}
          </Tip>
        ) : null}
      </div>
    </figure>
  );
}

// ------------------------------------------------------------------ dumbbell: then and now
export interface PairRow {
  iso3: string;
  name: string;
  a: M1Pt;
  b: M1Pt;
  href: string;
}

/** Earlier and latest value per country on one axis, joined by a thin line; sorted by change, largest rise
 * first. Two series, so a legend; the change is written at the row's end. */
export function Dumbbell({ rows, selected, fmt, title, worse }: { rows: PairRow[]; selected: string; fmt: (v: number) => string; title: string; worse: "up" | "down" | null }) {
  const { t, locale } = useI18n();
  const uid = useId().replace(/:/g, "");
  const [wrap, W] = useWidth<HTMLDivElement>();
  if (!rows.length) return <p className="small muted">{t("m1.c.noPair")}</p>;
  const sorted = [...rows].sort((p, q) => q.b.v - q.a.v - (p.b.v - p.a.v));
  const dom = zeroDomain(Math.max(...sorted.flatMap((r) => [r.a.v, r.b.v])));
  const iw = Math.max(80, W - RM.left - RM.right);
  const H = RM.top + RM.bottom + sorted.length * RH;
  const x = (v: number) => RM.left + (v / dom.hi) * iw;
  return (
    <figure className="chart m1-chart" aria-labelledby={`${uid}-t`}>
      <figcaption id={`${uid}-t`} className="chart__title">
        {title}
      </figcaption>
      <ul className="chart__legend m1-legend">
        <li>
          <svg width="14" height="12" aria-hidden="true">
            <circle cx="7" cy="6" r="4.5" className="m1-dot m1-c3 m1-dot--hollow" />
          </svg>
          {t("m1.c.earlier")}
        </li>
        <li>
          <svg width="14" height="12" aria-hidden="true">
            <circle cx="7" cy="6" r="4.5" className="m1-dot m1-c2" />
          </svg>
          {t("m1.c.latest")}
        </li>
      </ul>
      <div className="chart__plot m1-scroll" ref={wrap}>
        <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="group" aria-label={title}>
          {dom.ticks.map((v) => (
            <g key={v} aria-hidden="true">
              <line className="gridline" x1={x(v)} x2={x(v)} y1={RM.top - 4} y2={H - RM.bottom} />
              <text className="axis-text" x={x(v)} y={RM.top - 9} textAnchor="middle">
                {fmt(v)}
              </text>
            </g>
          ))}
          {sorted.map((r, i) => {
            const y = RM.top + i * RH + RH / 2;
            const sel = r.iso3 === selected;
            const d = r.b.v - r.a.v;
            const sign = d > 0 ? "+" : "";
            const tone = worse === null || Math.abs(d) < 0.05 ? "" : d > 0 === (worse === "up") ? " m1-worse" : " m1-better";
            return (
              <Link
                key={r.iso3}
                href={r.href}
                scroll={false}
                className="m1-rowlink"
                aria-label={`${r.name} ${sign}${fmtNumber(d, locale, 1)}: ${fmt(r.a.v)} (${r.a.p}) → ${fmt(r.b.v)} (${r.b.p})`}
              >
                <title>{`${r.name}: ${fmt(r.a.v)} (${r.a.p}) → ${fmt(r.b.v)} (${r.b.p})`}</title>
                <rect x={0} y={y - RH / 2} width={W} height={RH} fill="transparent" />
                <text className={`axis-text${sel ? " m1-strong" : ""}`} x={RM.left - 8} y={y + 4} textAnchor="end">
                  {r.name.length > 18 ? `${r.name.slice(0, 17)}…` : r.name}
                </text>
                {" "}
                <line className={`m1-stem${sel ? " m1-stem--sel" : ""}`} x1={x(r.a.v)} x2={x(r.b.v)} y1={y} y2={y} />
                <circle className="m1-dot m1-c3 m1-dot--hollow" cx={x(r.a.v)} cy={y} r={4.5} />
                <circle className="m1-dot m1-c2" cx={x(r.b.v)} cy={y} r={4.5} />
                <text className={`axis-text${sel ? " m1-strong" : ""}${tone}`} x={RM.left + iw + 8} y={y + 4}>
                  {sign}
                  {fmtNumber(d, locale, 1)}
                </text>
              </Link>
            );
          })}
        </svg>
      </div>
      <TableTwin summary={t("m1.ch.table")}>
        <table className="data data--compact">
          <caption className="visually-hidden">{title}</caption>
          <thead>
            <tr>
              <th scope="col">{t("m1.f.country")}</th>
              <th scope="col">{t("m1.c.earlier")}</th>
              <th scope="col">{t("m1.c.latest")}</th>
              <th scope="col">{t("m1.c.change")}</th>
            </tr>
          </thead>
          <tbody>
            {sorted.map((r) => (
              <tr key={r.iso3}>
                <th scope="row">{r.name}</th>
                <td>
                  {fmt(r.a.v)} <span className="small muted">({r.a.p})</span>
                </td>
                <td>
                  {fmt(r.b.v)} <span className="small muted">({r.b.p})</span>
                </td>
                <td>{fmtNumber(r.b.v - r.a.v, locale, 1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableTwin>
    </figure>
  );
}
