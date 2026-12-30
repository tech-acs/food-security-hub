"use client";

import { useId, useState } from "react";
import { useI18n } from "@/components/Providers";
import { fmtInt, fmtMonth, fmtNumber, fmtShare } from "@/lib/format";
import { type Locale, intlLocale, type MessageKey } from "@/lib/i18n";
import { fill } from "@/lib/m1";
import type { FsAnalysis } from "@/lib/types";
import { TableTwin, Tip, useWidth } from "./chartKit";

const H = 260;
const M = { top: 10, right: 12, bottom: 44, left: 44 };
const PHASES = ["1", "2", "3", "4", "5"] as const;
const GAP = 2;
/** At most this many periods are drawn; the table keeps every one. */
export const PHASE_HISTORY_MAX = 16;

const share = (a: FsAnalysis, p: (typeof PHASES)[number]): number | null => {
  const s = a.phase_share_pct?.[p];
  if (s !== undefined && s !== null) return s;
  const n = a.phases?.[p];
  return n !== undefined && a.population_analysed ? (100 * n) / a.population_analysed : null;
};
const hasPhases = (a: FsAnalysis) => PHASES.every((p) => share(a, p) !== null);
const span = (a: FsAnalysis, locale: Locale) => `${fmtMonth(a.period_start, locale)} – ${fmtMonth(a.period_end, locale)}`;
/** "Jun–Aug 2025" when the period stays in one year, else the full span: keeps table row headers on one line. */
const spanShort = (a: FsAnalysis, locale: Locale) => {
  const y0 = a.period_start?.slice(0, 4), y1 = a.period_end?.slice(0, 4);
  if (!a.period_start || !a.period_end || y0 !== y1) return span(a, locale);
  const m = new Intl.DateTimeFormat(intlLocale(locale), { month: "short", timeZone: "UTC" }).format(new Date(`${a.period_start.slice(0, 10)}T00:00:00Z`));
  return `${m}–${fmtMonth(a.period_end, locale)}`;
};

/** The distribution of the population analysed across the five household phases, one 100% column per analysis
 * period, for current analyses or projections. Segments keep the CH/IPC phase colours, with a 2px gap between
 * them; partial-coverage analyses are marked under their column. Tooltip per column (pointer and keyboard), and a
 * table of the same values. */
export function PhaseHistory({ periods, name }: { periods: FsAnalysis[]; name: string }) {
  const { locale, t } = useI18n();
  const uid = useId().replace(/:/g, "");
  const [wrap, W] = useWidth<HTMLDivElement>();
  const [sit, setSit] = useState<"current" | "projected">("current");
  const [hover, setHover] = useState<number | null>(null);
  const all = periods.filter((a) => a.situation === sit && hasPhases(a));
  const rows = all.slice(-PHASE_HISTORY_MAX);
  const phName = (p: string) => t(`m1.ph.${p}` as MessageKey);
  const iw = Math.max(120, W - M.left - M.right), ih = H - M.top - M.bottom;
  const band = rows.length ? iw / rows.length : iw;
  const bw = Math.max(6, Math.min(40, band - 4));
  const every = Math.max(1, Math.ceil(rows.length / Math.max(2, Math.floor(iw / 72))));
  const partial = (a: FsAnalysis) => a.coverage === "partial" || a.flags.includes("partial_area_coverage");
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
        {t("m1.ph.historyTitle")} · {name}
      </figcaption>
      <div className="m1-chart__bar">
        <div className="seg" role="group" aria-label={t("m1.f.type")}>
          {(["current", "projected"] as const).map((s) => (
            <button key={s} type="button" className="seg__btn" aria-pressed={sit === s} onClick={() => (setSit(s), setHover(null))}>
              {t(s === "current" ? "m1.f.current" : "m1.f.projected")}
            </button>
          ))}
        </div>
        <ul className="chart__legend m1-legend">
          {PHASES.map((p) => (
            <li key={p}>
              <span className={`m1-swatch m1-ipc${p}`} aria-hidden="true" />
              {phName(p)}
            </li>
          ))}
        </ul>
      </div>
      {!rows.length ? (
        <p className="small muted">{t("m1.ph.historyNone")}</p>
      ) : (
        <div className="chart__wrap" ref={wrap} onMouseLeave={() => setHover(null)}>
          <svg width={W} height={H} role="img" aria-label={`${t("m1.ph.historyTitle")} · ${name}`} tabIndex={0} onKeyDown={onKey} onBlur={() => setHover(null)}>
            {[0, 25, 50, 75, 100].map((v) => {
              const y = M.top + ih - (v / 100) * ih;
              return (
                <g key={v}>
                  <line x1={M.left} x2={M.left + iw} y1={y} y2={y} className="chart__grid" />
                  <text x={M.left - 6} y={y + 4} textAnchor="end" className="chart__tick">
                    {v}%
                  </text>
                </g>
              );
            })}
            {rows.map((a, i) => {
              const cx = M.left + band * i + band / 2;
              let acc = 0;
              return (
                <g key={`${a.period_start}-${i}`} opacity={hover === null || hover === i ? 1 : 0.45}>
                  {PHASES.map((p) => {
                    const s = Math.max(0, share(a, p) ?? 0);
                    const y1 = M.top + ih - ((acc + s) / 100) * ih;
                    const hh = (s / 100) * ih;
                    acc += s;
                    return hh > 0 ? <rect key={p} x={cx - bw / 2} y={y1 + GAP / 2} width={bw} height={Math.max(0, hh - GAP)} className={`m1-ipc${p}`} /> : null;
                  })}
                  {partial(a) ? (
                    <text x={cx} y={M.top + ih + 30} textAnchor="middle" className="chart__tick m1-warn-text">
                      {t("m1.ph.partialMark")}
                    </text>
                  ) : null}
                  {i === rows.length - 1 || (i % every === 0 && rows.length - 1 - i >= every) ? (
                    <text x={cx} y={M.top + ih + 16} textAnchor="middle" className="chart__tick">
                      {fmtMonth(a.period_start, locale)}
                    </text>
                  ) : null}
                  <rect x={M.left + band * i} y={M.top} width={band} height={ih} fill="transparent" onMouseEnter={() => setHover(i)} onMouseMove={() => setHover(i)} />
                </g>
              );
            })}
          </svg>
          {h ? (
            <Tip x={M.left + band * (hover! + 1)} y={M.top} width={W}>
              <div className="chart__tooltip-value">{span(h, locale)}</div>
              {[...PHASES].reverse().map((p) => (
                <div key={p}>
                  <span className={`chart__tooltip-key m1-key m1-ipc${p}`} /> {phName(p)}: <strong>{fmtShare(share(h, p), locale)}</strong>
                  {h.phases?.[p] !== undefined ? <span className="muted"> · {fmtInt(h.phases[p], locale)}</span> : null}
                </div>
              ))}
              <div className="muted">
                {t("fs.analysed")} {fmtInt(h.population_analysed, locale)} · {h.analysis_cycle}
              </div>
              {partial(h) ? <div className="m1-warn">{t("m1.co.partial")}</div> : null}
            </Tip>
          ) : null}
        </div>
      )}
      <p className="small muted">
        {all.length > PHASE_HISTORY_MAX ? `${t("m1.ph.historyLastN").replace("{n}", String(PHASE_HISTORY_MAX))} ` : null}
        {t("m1.ph.historyNote")}
      </p>
      <TableTwin summary={t("m1.ph.historyTable")}>
        <table className="data data--compact">
          <caption className="visually-hidden">{t("m1.ph.historyTitle")}</caption>
          <thead>
            <tr>
              <th scope="col">{t("fs.period")}</th>
              {PHASES.map((p) => (
                <th key={p} scope="col" className="num">
                  {phName(p)}
                </th>
              ))}
              <th scope="col" className="num">
                {t("fs.analysed")}
              </th>
            </tr>
          </thead>
          <tbody>
            {[...all].reverse().map((a, i) => (
              <tr key={i}>
                <th scope="row">
                  {span(a, locale)}
                  {partial(a) ? <span className="small m1-warn"> · {t("m1.co.partial")}</span> : null}
                </th>
                {PHASES.map((p) => (
                  <td key={p} className="num">
                    {fmtShare(share(a, p), locale)}
                  </td>
                ))}
                <td className="num">{fmtInt(a.population_analysed, locale)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableTwin>
    </figure>
  );
}

/** Change in each phase's share between consecutive assessments of the same type, in percentage points, with the
 * comparability check the API makes (same areas, population analysed within its tolerance, same coverage). A change
 * between assessments that are not comparable is shown, flagged, never read as a trend. */
export function PhaseChanges({ periods }: { periods: FsAnalysis[] }) {
  const { locale, t } = useI18n();
  const phName = (p: string) => t(`m1.ph.${p}` as MessageKey);
  const pairs = (["current", "projected"] as const).flatMap((sit) => {
    const of = periods.filter((a) => a.situation === sit && hasPhases(a));
    return of.slice(1).map((b, i) => ({ sit, a: of[i], b }));
  });
  const shown = pairs.slice(-12).reverse();
  if (!shown.length) return null;
  // rounded first, so -0.04 reads "0" and not "-0" or "+0"
  const pp = (v: number) => {
    const r = Math.round(v * 10) / 10;
    return r === 0 ? fmtNumber(0, locale, 1) : `${r > 0 ? "+" : ""}${fmtNumber(r, locale, 1)}`;
  };
  const comp = (b: FsAnalysis) => {
    const c = b.comparability;
    if (!c) return <span className="muted">{t("m1.pc.notChecked")}</span>;
    if (c.comparable) return <span>{t("m1.pc.comparable")}</span>;
    const ov = c.areas_overlap_pct;
    return <span className="m1-warn">{t("m1.pc.notComparable")}{ov !== null && ov !== undefined ? ` (${fill(t("m1.pc.overlap"), { p: fmtShare(ov, locale) })})` : ""}: {c.reasons.filter((r) => r !== "first_period").map((r) => t(`m1.pc.r.${r}` as MessageKey)).join(", ")}</span>;
  };
  return (
    <div className="m1-phase-changes">
      <h3 className="chart__title">{t("m1.pc.title")}</h3>
      <div className="table-wrap" tabIndex={0} role="region" aria-label={t("m1.pc.title")}>
        <table className="data data--compact" aria-label={t("m1.pc.title")}>
          <thead>
            <tr>
              <th scope="col">{t("m1.pc.from")}</th>
              {[...PHASES, "3+"].map((p) => (
                <th key={p} scope="col" className="num" title={phName(p)}>
                  <span aria-hidden="true">
                    {p !== "3+" ? <span className={`m1-swatch m1-ipc${p}`} /> : null}
                    {phName(p).split(/ – | \(/)[0]}
                  </span>
                  <span className="visually-hidden">{phName(p)}</span>
                </th>
              ))}
              <th scope="col">{t("m1.pc.check")}</th>
            </tr>
          </thead>
          <tbody>
            {shown.map(({ sit, a, b }, i) => (
              <tr key={i}>
                <th scope="row" className="m1-pc__when">
                  {spanShort(a, locale)} → {spanShort(b, locale)}
                  <div className="small muted">{t(sit === "current" ? "m1.f.current" : "m1.f.projected")}</div>
                </th>
                {PHASES.map((p) => (
                  <td key={p} className="num">
                    {pp((share(b, p) ?? 0) - (share(a, p) ?? 0))}
                  </td>
                ))}
                <td className="num">
                  <strong>{pp((b.share_phase3plus_pct ?? 0) - (a.share_phase3plus_pct ?? 0))}</strong>
                </td>
                <td className="small">{comp(b)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">{t("m1.pc.note")}</p>
    </div>
  );
}
