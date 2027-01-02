"use client";

import Link from "next/link";
import { useId, useMemo, useState } from "react";
import { AFRICA as G, UnBoundaryLines } from "@/components/map/UnBoundaries";
import { useI18n } from "@/components/Providers";
import { fmtInt, fmtNumber } from "@/lib/format";
import type { MessageKey } from "@/lib/i18n";
import { bandLabels } from "@/lib/map-layers";
import {
  cellFor,
  shade,
  classIndex,
  comparable,
  fill,
  GROUP_COVERAGE_MIN_PCT,
  groupEstimates,
  UNDER5_WEIGHT_MAX_LAG,
  WEIGHT_BASE,
  median,
  monthsBefore,
  WEIGHTABLE,
  yearsOf,
  type Cell,
  type CompareWindow,
  type M1Measure,
  type M1Overview,
  type Situation,
} from "@/lib/m1";
import { TableTwin, Tip, useWidth, zeroDomain } from "./chartKit";

/** What every chart of the regional patterns section reads. */
export interface PatternProps {
  ov: M1Overview;
  measure: M1Measure;
  measures: M1Measure[];
  members: string[];
  names: Record<string, string>;
  selected: string;
  groupName: string;
  hrefFor: (iso3: string) => string;
  situation: Situation;
  withPartial: boolean;
  /** CH/IPC comparison window in months. */
  months: CompareWindow;
  fmtFor: (id: string) => (v: number, flags?: string[]) => string;
}

const HEAT_YEARS = 15;

/** Every regional pattern of the chosen measure, then the four small maps. */
export function RegionalPatterns(p: PatternProps) {
  const { t } = useI18n();
  return (
    <>
      <p className="small muted">{fill(t("m1.pt.intro"), { measure: t(`m1.m.${p.measure.id}` as MessageKey), group: p.groupName })}</p>
      <GroupEstimateNote {...p} />
      <RegionalTrends {...p} />
      <Heatmap {...p} />
      <Scatter {...p} />
      <h3>{t("m1.pt.miniTitle")}</h3>
      <SmallMaps {...p} />
    </>
  );
}

// ------------------------------------------------------------------ country x year heatmap
/** Countries of the group by year, each cell coloured by the measure's map classes: persistent and emerging
 * hotspots read as rows that stay dark or turn dark. It is a table: each cell carries its value as text for
 * assistive technology, and hovering a cell shows it in the readout above. */
export function Heatmap({ ov, measure: m, members, names, selected, hrefFor, situation, withPartial, fmtFor }: PatternProps) {
  const { locale, t } = useI18n();
  const [at, setAt] = useState<{ c: string; y: number } | null>(null);
  const years = useMemo(() => [...yearsOf(ov, m.id, situation)].sort((a, b) => a - b).slice(-HEAT_YEARS), [ov, m.id, situation]);
  const grid = useMemo(() => {
    const out: Record<string, Record<number, Cell | null>> = {};
    for (const c of members) {
      out[c] = {};
      for (const y of years) out[c][y] = cellFor(ov, m.id, c, y, situation, withPartial);
    }
    return out;
  }, [ov, m.id, members, years, situation, withPartial]);
  const rows = members.filter((c) => years.some((y) => grid[c][y])).sort((a, b) => (names[a] ?? a).localeCompare(names[b] ?? b));
  const f = fmtFor(m.id);
  const mName = t(`m1.m.${m.id}` as MessageKey);
  if (!rows.length || !years.length) return <p className="small muted">{t("m1.k.noValue")}</p>;
  const cur = at ? grid[at.c]?.[at.y] : null;
  return (
    <figure className="chart m1-chart m1-heat">
      <figcaption className="chart__title">{fill(t("m1.pt.heatTitle"), { measure: mName })}</figcaption>
      <ul className="chart__legend m1-legend" aria-label={t("m1.pt.classes")}>
        {bandLabels(m.breaks, locale).map((b, k) => (
          <li key={k}>
            <span className={`m1-swatch m1-bg-s${shade(k, m.worse)}`} aria-hidden="true" />
            {b}
          </li>
        ))}
        <li>
          <span className="m1-swatch m1-heat__none" aria-hidden="true" />
          {t("m1.k.noValue")}
        </li>
      </ul>
      <p className="small m1-heat__readout" aria-live="polite">
        {at ? `${names[at.c] ?? at.c}, ${at.y}: ${cur ? `${f(cur.v, cur.flags)}${cur.partial ? ` (${t("m1.co.partial")})` : ""}` : t("m1.k.noValue")}` : t("m1.pt.heatHint")}
      </p>
      <div className="table-wrap" tabIndex={0} role="region" aria-label={fill(t("m1.pt.heatTitle"), { measure: mName })} onMouseLeave={() => setAt(null)}>
        <table className="m1-heat__table">
          <thead>
            <tr>
              <th scope="col">{t("m1.f.country")}</th>
              {years.map((y) => (
                <th key={y} scope="col" className="m1-heat__y">
                  {String(y).slice(2)}
                  <span className="visually-hidden"> ({y})</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((c) => (
              <tr key={c} className={c === selected ? "m1-heat__sel" : undefined}>
                <th scope="row">
                  <Link href={hrefFor(c)} scroll={false}>
                    {names[c] ?? c}
                  </Link>
                </th>
                {years.map((y) => {
                  const v = grid[c][y];
                  return (
                    <td key={y} className={`m1-heat__c ${v ? `m1-bg-s${shade(classIndex(v.v, m.breaks), m.worse)}` : "m1-heat__none"}${v?.partial ? " m1-heat__c--partial" : ""}`} onMouseEnter={() => setAt({ c, y })}>
                      <span className="visually-hidden">{v ? f(v.v, v.flags) : t("m1.k.noValue")}</span>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">{t("m1.pt.heatNote")}</p>
    </figure>
  );
}

// ------------------------------------------------------------------ regional trends
const TH = 280;
const TM = { top: 12, right: 16, bottom: 30, left: 52 };

/** Every member's series as a thin context line, the selected country highlighted, and the group's
 * population-weighted estimate where it is valid (otherwise the median of comparable values, from three countries
 * up). Crosshair tooltip at the nearest year (pointer and arrow keys). */
export function RegionalTrends({ ov, measure: m, members, names, selected, groupName, situation, withPartial, fmtFor }: PatternProps) {
  const { locale, t } = useI18n();
  const uid = useId().replace(/:/g, "");
  const [wrap, W] = useWidth<HTMLDivElement>();
  const [hy, setHy] = useState<number | null>(null);
  const years = useMemo(() => [...yearsOf(ov, m.id, situation)].sort((a, b) => a - b), [ov, m.id, situation]);
  const lines = useMemo(() => {
    const out: Record<string, { y: number; c: Cell }[]> = {};
    for (const c of members) {
      const pts = years.map((y) => ({ y, c: cellFor(ov, m.id, c, y, situation, withPartial) })).filter((p): p is { y: number; c: Cell } => !!p.c);
      if (pts.length) out[c] = pts;
    }
    return out;
  }, [ov, m.id, members, years, situation, withPartial]);
  const est = useMemo(() => groupEstimates(ov, m.id, members), [ov, m.id, members]);
  const weighted = WEIGHTABLE.includes(m.id) && est.points.length > 0;
  const ref = useMemo(() => {
    if (weighted) return est.points.map((p) => ({ y: p.y, v: p.v, wy: p.weightYear }));
    return years.flatMap((y) => {
      const vs = members.map((c) => lines[c]?.find((p) => p.y === y)?.c).filter((c): c is Cell => !!c && comparable(c)).map((c) => c.v);
      const md = vs.length >= 3 ? median(vs) : null;
      return md === null ? [] : [{ y, v: md, wy: undefined as number | undefined }];
    });
  }, [weighted, est, years, members, lines]);
  const f = fmtFor(m.id);
  const mName = t(`m1.m.${m.id}` as MessageKey);
  const keys = Object.keys(lines);
  if (!keys.length || years.length < 2) return null;
  const all = keys.flatMap((c) => lines[c].map((p) => p.c.v));
  const dom = zeroDomain(Math.max(...all, ...ref.map((r) => r.v)));
  const iw = Math.max(160, W - TM.left - TM.right), ih = TH - TM.top - TM.bottom;
  const x0 = years[0], x1 = years.at(-1)!;
  const x = (y: number) => TM.left + ((y - x0) / Math.max(1, x1 - x0)) * iw;
  const yy = (v: number) => TM.top + ih - (v / dom.hi) * ih;
  const path = (pts: { y: number; v: number }[]) => (pts.length ? `M${pts.map((p) => `${x(p.y)},${yy(p.v)}`).join("L")}` : "");
  const step = Math.max(1, Math.ceil(years.length / Math.max(2, Math.floor(iw / 60))));
  const pick = (clientX: number, box: DOMRect) => {
    const yr = x0 + ((clientX - box.left - TM.left) / iw) * (x1 - x0);
    setHy(years.reduce((a, b) => (Math.abs(b - yr) < Math.abs(a - yr) ? b : a)));
  };
  const onKey = (e: React.KeyboardEvent) => {
    const i = hy === null ? -1 : years.indexOf(hy);
    if (e.key === "ArrowRight") setHy(years[Math.min(years.length - 1, i + 1)]);
    else if (e.key === "ArrowLeft") setHy(years[i <= 0 ? years.length - 1 : i - 1]);
    else if (e.key === "Escape") setHy(null);
    else return;
    e.preventDefault();
  };
  const at = hy === null ? null : { sel: lines[selected]?.find((p) => p.y === hy)?.c ?? null, ref: ref.find((r) => r.y === hy) ?? null, n: keys.filter((c) => lines[c].some((p) => p.y === hy)).length };
  const refLabel = weighted ? t("m1.pt.estimate") : t("m1.pt.median");
  return (
    <figure className="chart m1-chart" aria-labelledby={`${uid}-t`}>
      <figcaption id={`${uid}-t`} className="chart__title">
        {fill(t("m1.pt.trendsTitle"), { measure: mName, group: groupName })}
      </figcaption>
      <ul className="chart__legend m1-legend">
        <li>
          <svg width="22" height="12" aria-hidden="true">
            <line x1="1" x2="21" y1="6" y2="6" className="m1-line m1-c1" />
          </svg>
          {names[selected] ?? selected}
        </li>
        {ref.length ? (
          <li>
            <svg width="22" height="12" aria-hidden="true">
              <line x1="1" x2="21" y1="6" y2="6" className="m1-line m1-c2 m1-line--dash" />
            </svg>
            {refLabel}
          </li>
        ) : null}
        <li>
          <svg width="22" height="12" aria-hidden="true">
            <line x1="1" x2="21" y1="6" y2="6" className="m1-ctx-line" />
          </svg>
          {t("m1.pt.others")}
        </li>
      </ul>
      <div className="chart__wrap" ref={wrap} onMouseLeave={() => setHy(null)}>
        <svg
          width={W}
          height={TH}
          role="img"
          aria-label={fill(t("m1.pt.trendsTitle"), { measure: mName, group: groupName })}
          tabIndex={0}
          onKeyDown={onKey}
          onBlur={() => setHy(null)}
          onMouseMove={(e) => pick(e.clientX, e.currentTarget.getBoundingClientRect())}
        >
          {dom.ticks.map((v) => (
            <g key={v}>
              <line x1={TM.left} x2={TM.left + iw} y1={yy(v)} y2={yy(v)} className="chart__grid" />
              <text x={TM.left - 6} y={yy(v) + 4} textAnchor="end" className="chart__tick">
                {fmtNumber(v, locale, v < 10 && dom.hi < 10 ? 1 : 0)}
              </text>
            </g>
          ))}
          {years.map((y, i) =>
            i % step === 0 || i === years.length - 1 ? (
              <text key={y} x={x(y)} y={TH - 8} textAnchor="middle" className="chart__tick">
                {y}
              </text>
            ) : null,
          )}
          {keys.filter((c) => c !== selected).map((c) => (
            <path key={c} d={path(lines[c].map((p) => ({ y: p.y, v: p.c.v })))} className="m1-ctx-line" />
          ))}
          {ref.length ? <path d={path(ref)} className="m1-line m1-c2 m1-line--dash" /> : null}
          {lines[selected] ? (
            <>
              <path d={path(lines[selected].map((p) => ({ y: p.y, v: p.c.v })))} className="m1-line m1-c1 m1-line--bold" />
              {lines[selected].length === 1 ? <circle cx={x(lines[selected][0].y)} cy={yy(lines[selected][0].c.v)} r={4.5} className="m1-dot m1-c1" /> : null}
            </>
          ) : null}
          {hy !== null ? <line x1={x(hy)} x2={x(hy)} y1={TM.top} y2={TM.top + ih} className="chart__crosshair" /> : null}
        </svg>
        {at && hy !== null ? (
          <Tip x={x(hy)} y={TM.top} width={W}>
            <div className="chart__tooltip-value">{hy}</div>
            <div>
              <span className="chart__tooltip-key m1-key m1-k1" /> {names[selected] ?? selected}: <strong>{at.sel ? f(at.sel.v, at.sel.flags) : t("m1.k.noValue")}</strong>
            </div>
            {at.ref ? (
              <div>
                <span className="chart__tooltip-key m1-key m1-k2" /> {refLabel}: <strong>{f(at.ref.v)}</strong>
                {at.ref.wy ? <div className="muted">{fill(t("m1.pt.weightYear"), { y: at.ref.wy })}</div> : null}
              </div>
            ) : null}
            <div className="muted">{fill(t("m1.pt.withValue"), { n: at.n, of: members.length })}</div>
          </Tip>
        ) : null}
      </div>
      <p className="small muted">
        {weighted
          ? fill(t(WEIGHT_BASE[m.id] === "under5" ? "m1.pt.estimateNoteU5" : "m1.pt.estimateNote"), { min: GROUP_COVERAGE_MIN_PCT, lag: UNDER5_WEIGHT_MAX_LAG })
          : t("m1.pt.medianNote")}
      </p>
    </figure>
  );
}

// ------------------------------------------------------------------ group estimate
/** The population-weighted estimate for the group, or why it is not computed. */
export function GroupEstimateNote({ ov, measure: m, members, groupName, fmtFor }: PatternProps) {
  const { locale, t } = useI18n();
  const mName = t(`m1.m.${m.id}` as MessageKey);
  if (!WEIGHTABLE.includes(m.id)) return <p className="small m1-estimate m1-estimate--none">{fill(t(`m1.pt.notWeightable.${m.id === "adult_obesity_prevalence" ? "adults" : m.id === "anaemia_women_prevalence" ? "women" : m.id === "low_birthweight_prevalence" ? "births" : m.domain}` as MessageKey), { measure: mName })}</p>;
  const u5 = WEIGHT_BASE[m.id] === "under5";
  if (u5 ? !ov.population_under5 : !ov.population)
    return <p className="small m1-estimate m1-estimate--none">{t(u5 ? "m1.pt.noPopulationU5" : "m1.pt.noPopulation")}</p>;
  const pop = t(u5 ? "m1.pt.pop.under5" : "m1.pt.pop.total");
  const { points, skipped } = groupEstimates(ov, m.id, members);
  const last = points.at(-1);
  const lastSkipped = skipped.at(-1);
  if (!last)
    return (
      <p className="small m1-estimate m1-estimate--none">
        {fill(t("m1.pt.estimateNone"), { measure: mName, group: groupName, pop, min: GROUP_COVERAGE_MIN_PCT, cov: lastSkipped ? fmtNumber(lastSkipped.coveragePct, locale, 0) : "0" })}
      </p>
    );
  return (
    <p className="small m1-estimate">
      <strong>{fill(t("m1.pt.estimateTitle"), { group: groupName })}:</strong> {fmtFor(m.id)(last.v)} ({last.y}) ·{" "}
      {fill(t("m1.pt.estimateCov"), { cov: fmtNumber(last.coveragePct, locale, 0), n: fmtInt(last.n, locale), of: fmtInt(last.of, locale), pop })}
      {last.weightYear ? ` · ${fill(t("m1.pt.weightYear"), { y: last.weightYear })}` : ""}
      {lastSkipped && lastSkipped.y > last.y ? ` ${fill(t("m1.pt.estimateLater"), { y: lastSkipped.y, cov: fmtNumber(lastSkipped.coveragePct, locale, 0), min: GROUP_COVERAGE_MIN_PCT, pop })}` : ""}
    </p>
  );
}

// ------------------------------------------------------------------ scatter
const SH = 320;
const SM = { top: 14, right: 18, bottom: 44, left: 52 };
export const SCATTER_X = ["undernourishment_prevalence", "fies_moderate_severe_prevalence", "healthy_diet_unaffordable_pct"];
export const SCATTER_Y = ["stunting_prevalence_modelled", "wasting_prevalence", "overweight_prevalence_modelled"];

/** Food access against nutrition, one dot per member State at its latest value of each (the two periods can
 * differ; both are in the tooltip). Shows association only. Nearest-dot tooltip; arrow keys step through the dots
 * by x. A table carries the same values. */
export function Scatter({ ov, measures, members, names, selected, hrefFor, fmtFor }: PatternProps) {
  const { locale, t } = useI18n();
  const uid = useId().replace(/:/g, "");
  const [wrap, W] = useWidth<HTMLDivElement>();
  const xs = SCATTER_X.filter((id) => measures.some((m) => m.id === id));
  const ys = SCATTER_Y.filter((id) => measures.some((m) => m.id === id) || Object.keys(ov.series[id] ?? {}).length);
  const [xm, setXm] = useState(xs[0]);
  const [ym, setYm] = useState(ys[0]);
  const [hi, setHi] = useState<number | null>(null);
  const pts = useMemo(
    () =>
      members
        .flatMap((c) => {
          const a = ov.series[xm]?.[c]?.at(-1);
          const b = ov.series[ym]?.[c]?.at(-1);
          return a && b ? [{ c, x: a, y: b }] : [];
        })
        .sort((p, q) => p.x.v - q.x.v),
    [ov, xm, ym, members],
  );
  const mName = (id: string) => t(`m1.m.${id}` as MessageKey);
  const fx = fmtFor(xm), fy = fmtFor(ym);
  const iw = Math.max(160, W - SM.left - SM.right), ih = SH - SM.top - SM.bottom;
  const dx = zeroDomain(Math.max(1, ...pts.map((p) => p.x.v))), dy = zeroDomain(Math.max(1, ...pts.map((p) => p.y.v)));
  const x = (v: number) => SM.left + (v / dx.hi) * iw;
  const y = (v: number) => SM.top + ih - (v / dy.hi) * ih;
  const near = (cx: number, cy: number) => {
    let best = -1, bd = Infinity;
    pts.forEach((p, i) => {
      const d = (x(p.x.v) - cx) ** 2 + (y(p.y.v) - cy) ** 2;
      if (d < bd) [best, bd] = [i, d];
    });
    setHi(bd < 40 ** 2 ? best : null);
  };
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowRight") setHi((h) => (h === null ? 0 : Math.min(pts.length - 1, h + 1)));
    else if (e.key === "ArrowLeft") setHi((h) => (h === null ? pts.length - 1 : Math.max(0, h - 1)));
    else if (e.key === "Escape") setHi(null);
    else return;
    e.preventDefault();
  };
  const sel = pts.find((p) => p.c === selected);
  const h = hi === null ? null : pts[hi];
  const title = fill(t("m1.pt.scatterTitle"), { x: mName(xm), y: mName(ym) });
  return (
    <figure className="chart m1-chart" aria-labelledby={`${uid}-t`}>
      <figcaption id={`${uid}-t`} className="chart__title">
        {title}
      </figcaption>
      <div className="m1-chart__bar">
        <div className="field">
          <label htmlFor={`${uid}-x`} className="small">
            {t("m1.pt.xAxis")}
          </label>
          <select id={`${uid}-x`} value={xm} onChange={(e) => setXm(e.target.value)}>
            {xs.map((id) => (
              <option key={id} value={id}>
                {mName(id)}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor={`${uid}-y`} className="small">
            {t("m1.pt.yAxis")}
          </label>
          <select id={`${uid}-y`} value={ym} onChange={(e) => setYm(e.target.value)}>
            {ys.map((id) => (
              <option key={id} value={id}>
                {mName(id)}
              </option>
            ))}
          </select>
        </div>
      </div>
      {pts.length < 3 ? (
        <p className="small muted">{t("m1.pt.scatterFew")}</p>
      ) : (
        <div className="chart__wrap" ref={wrap} onMouseLeave={() => setHi(null)}>
          <svg
            width={W}
            height={SH}
            role="img"
            aria-label={title}
            tabIndex={0}
            onKeyDown={onKey}
            onBlur={() => setHi(null)}
            onMouseMove={(e) => {
              const b = e.currentTarget.getBoundingClientRect();
              near(e.clientX - b.left, e.clientY - b.top);
            }}
          >
            {dy.ticks.map((v) => (
              <g key={`y${v}`}>
                <line x1={SM.left} x2={SM.left + iw} y1={y(v)} y2={y(v)} className="chart__grid" />
                <text x={SM.left - 6} y={y(v) + 4} textAnchor="end" className="chart__tick">
                  {fmtNumber(v, locale, 0)}
                </text>
              </g>
            ))}
            {dx.ticks.map((v) => (
              <text key={`x${v}`} x={x(v)} y={SM.top + ih + 16} textAnchor="middle" className="chart__tick">
                {fmtNumber(v, locale, 0)}
              </text>
            ))}
            <text x={SM.left + iw / 2} y={SH - 6} textAnchor="middle" className="chart__tick">
              {mName(xm)} (%)
            </text>
            <text x={12} y={SM.top + ih / 2} textAnchor="middle" className="chart__tick" transform={`rotate(-90 12 ${SM.top + ih / 2})`}>
              {mName(ym)} (%)
            </text>
            {pts.map((p, i) =>
              p.c === selected ? null : <circle key={p.c} cx={x(p.x.v)} cy={y(p.y.v)} r={hi === i ? 6 : 4.5} className="m1-scatter__dot" />,
            )}
            {sel ? (
              <>
                <circle cx={x(sel.x.v)} cy={y(sel.y.v)} r={6.5} className="m1-dot m1-c1 m1-scatter__sel" />
                <text x={x(sel.x.v) + 9} y={y(sel.y.v) - 8} className="chart__label">
                  {names[selected] ?? selected}
                </text>
              </>
            ) : null}
          </svg>
          {h ? (
            <Tip x={x(h.x.v)} y={y(h.y.v)} width={W}>
              <div className="chart__tooltip-value">{names[h.c] ?? h.c}</div>
              <div>
                {mName(xm)}: <strong>{fx(h.x.v, h.x.f)}</strong> <span className="muted">({h.x.p})</span>
              </div>
              <div>
                {mName(ym)}: <strong>{fy(h.y.v, h.y.f)}</strong> <span className="muted">({h.y.p})</span>
              </div>
            </Tip>
          ) : null}
        </div>
      )}
      <p className="small muted">{fill(t("m1.pt.scatterNote"), { n: pts.length })}</p>
      <TableTwin summary={t("m1.pt.scatterTable")}>
        <table className="data data--compact">
          <thead>
            <tr>
              <th scope="col">{t("m1.f.country")}</th>
              <th scope="col">{mName(xm)}</th>
              <th scope="col">{mName(ym)}</th>
            </tr>
          </thead>
          <tbody>
            {pts.map((p) => (
              <tr key={p.c} className={p.c === selected ? "m1-row--sel" : undefined}>
                <th scope="row">
                  <Link href={hrefFor(p.c)} scroll={false}>
                    {names[p.c] ?? p.c}
                  </Link>
                </th>
                <td>
                  {fx(p.x.v, p.x.f)} <span className="small muted">({p.x.p})</span>
                </td>
                <td>
                  {fy(p.y.v, p.y.f)} <span className="small muted">({p.y.p})</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableTwin>
    </figure>
  );
}

// ------------------------------------------------------------------ small multiple maps
export const MINI_MAPS = ["acute_fi_phase3plus_share", "undernourishment_prevalence", "stunting_prevalence_modelled", "healthy_diet_unaffordable_pct"];

/** Four indicators on four small maps at their latest values, the same UN geometry and the disclaimer on each.
 * Each country is a link to its analysis, with its value in a native tooltip; a table carries the same values. */
export function SmallMaps({ ov, measures, members, names, selected, hrefFor, situation, withPartial, months, fmtFor }: PatternProps) {
  const { locale, t } = useI18n();
  const uid = useId().replace(/:/g, "");
  const ids = MINI_MAPS.filter((id) => measures.some((m) => m.id === id));
  const memberSet = new Set(members);
  const cells = Object.fromEntries(ids.map((id) => [id, Object.fromEntries(Object.keys(names).map((c) => [c, cellFor(ov, id, c, null, situation, withPartial, monthsBefore(ov.as_of, months))]))])) as Record<string, Record<string, Cell | null>>;
  const mName = (id: string) => t(`m1.m.${id}` as MessageKey);
  const dim = members.length < Object.keys(names).length;
  return (
    <div>
      <div className="m1-minimaps">
        {ids.map((id) => {
          const m = measures.find((x) => x.id === id)!;
          const f = fmtFor(id);
          return (
            <figure key={id} className="m1-minimap" aria-labelledby={`${uid}-${id}`}>
              <figcaption id={`${uid}-${id}`} className="chart__title">
                {mName(id)}
              </figcaption>
              <svg viewBox={G.viewBox} role="group" aria-label={`${mName(id)}: ${t("m1.pt.miniDesc")}`} preserveAspectRatio="xMidYMid meet">
                <defs>
                  <pattern id={`${uid}-${id}-h`} width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
                    <rect width="6" height="6" className="map-hatch-bg" />
                    <line x1="0" y1="0" x2="0" y2="6" className="map-hatch-line" />
                  </pattern>
                </defs>
                {[...G.others, ...G.undetermined].map((o) => (
                  <path key={o.id} d={o.d} className="map-other-fill" />
                ))}
                {Object.entries(G.countries).map(([iso, s]) => {
                  const c = cells[id][iso];
                  const cls = c ? `map-s${shade(classIndex(c.v, m.breaks), m.worse)}` : "map-missing";
                  return (
                    <Link key={iso} href={hrefFor(iso)} scroll={false} className={`map-link${dim && !memberSet.has(iso) ? " m1-map__dim" : ""}`} aria-label={`${names[iso] ?? iso}: ${c ? f(c.v, c.flags) : t("m1.k.noValue")}`}>
                      <path d={s.d} className={`map-shape ${cls}`} fill={c ? undefined : `url(#${uid}-${id}-h)`}>
                        <title>{`${names[iso] ?? iso}: ${c ? `${f(c.v, c.flags)} (${c.p.includes("/") ? c.p.replace("/", " – ") : c.p})` : t("m1.k.noValue")}`}</title>
                      </path>
                    </Link>
                  );
                })}
                <UnBoundaryLines />
                {G.countries[selected] ? <path d={G.countries[selected].d} className="m1-map__sel" aria-hidden="true" /> : null}
              </svg>
              <ul className="map-legend m1-minimap__legend">
                {bandLabels(m.breaks, locale).map((b, k) => (
                  <li key={k}>
                    <span className={`m1-swatch m1-bg-s${shade(k, m.worse)}`} aria-hidden="true" />
                    {b}
                  </li>
                ))}
              </ul>
              <p className="small muted m1-map__attrib">{t("map.disclaimer")}</p>
            </figure>
          );
        })}
      </div>
      <p className="small muted">
        {t("m1.pt.miniNote")} {fill(t("m1.cw.maps"), { n: months })}
      </p>
      <TableTwin summary={t("m1.pt.miniTable")}>
        <table className="data data--compact">
          <thead>
            <tr>
              <th scope="col">{t("m1.f.country")}</th>
              {ids.map((id) => (
                <th key={id} scope="col">
                  {mName(id)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {members
              .filter((c) => ids.some((id) => cells[id][c]))
              .sort((a, b) => (names[a] ?? a).localeCompare(names[b] ?? b))
              .map((c) => (
                <tr key={c} className={c === selected ? "m1-row--sel" : undefined}>
                  <th scope="row">{names[c] ?? c}</th>
                  {ids.map((id) => {
                    const v = cells[id][c];
                    return <td key={id}>{v ? `${fmtFor(id)(v.v, v.flags)} (${v.p.includes("/") ? v.p.slice(0, 7) : v.p})` : "–"}</td>;
                  })}
                </tr>
              ))}
          </tbody>
        </table>
      </TableTwin>
    </div>
  );
}
