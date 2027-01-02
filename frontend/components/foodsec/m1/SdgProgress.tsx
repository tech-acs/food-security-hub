"use client";

import Link from "next/link";
import { useId, useState } from "react";
import { useI18n } from "@/components/Providers";
import { fmtNumber } from "@/lib/format";
import type { Locale, MessageKey } from "@/lib/i18n";
import { activeSdgTargets, fill, SDG_YEAR, sdgReading, sdgSeries, type M1Overview, type M1Pt, type SdgReading, type SdgStatus, type SdgTarget } from "@/lib/m1";
import { Tip, useWidth, zeroDomain } from "./chartKit";

const H = 220;
const M = { top: 12, right: 18, bottom: 30, left: 44 };
const ICON: Record<SdgStatus, string> = { achieved: "✓", met_worsening: "✓!", on_track: "↗", off_track: "!", too_early: "…", insufficient: "?" };
const STATUSES = ["achieved", "met_worsening", "on_track", "off_track", "insufficient"] as const;
const K_STATUSES = ["achieved", "met_worsening", "on_track", "off_track", "too_early", "insufficient"] as const;
const noCounts = (): Record<SdgStatus, number> => ({ achieved: 0, met_worsening: 0, on_track: 0, off_track: 0, too_early: 0, insufficient: 0 });

/** A count of children, short: 11.44 M, 512 k. `axis` keeps fewer digits for tick labels. */
function children(v: number, locale: Locale, axis = false): string {
  if (Math.abs(v) >= 1e6) return `${fmtNumber(v / 1e6, locale, axis ? 1 : 2)} M`;
  if (Math.abs(v) >= 1e3) return `${fmtNumber(v / 1e3, locale, 0)} k`;
  return fmtNumber(v, locale, 0);
}
/** How a target's values read: a prevalence in % or a number of children. */
function formatter(tg: SdgTarget, locale: Locale, axis = false): (v: number) => string {
  return tg.unit === "number" ? (v) => children(v, locale, axis) : axis ? (v) => fmtNumber(v, locale, 0) : (v) => `${fmtNumber(v, locale, 1)}%`;
}

/** The status of a series against its 2030 target, as an icon and words (never colour alone), with the year of the
 * observation it rests on when given. */
export function SdgBadge({ status, year }: { status: SdgStatus; year?: number }) {
  const { t } = useI18n();
  return (
    <span className={`m1-sdg-badge m1-sdg-badge--${status}`}>
      <span aria-hidden="true">{ICON[status]}</span> {t(`m1.sdg.st.${status}` as MessageKey)}
      {year !== undefined && status !== "insufficient" ? <> · {year}</> : null}
    </span>
  );
}

/** One country's series against a 2030 target: the observed values, the straight-line path from the baseline to
 * the target (dashed) and the target itself. Crosshair tooltip at the nearest year. */
function SdgChart({ pts, tg, r, title }: { pts: M1Pt[]; tg: SdgTarget; r: SdgReading; title: string }) {
  const { locale, t } = useI18n();
  const uid = useId().replace(/:/g, "");
  const [wrap, W] = useWidth<HTMLDivElement>();
  const [hy, setHy] = useState<number | null>(null);
  const x0 = Math.min(pts[0]?.y ?? 2000, tg.baselineYear - 3), x1 = SDG_YEAR;
  const dom = zeroDomain(Math.max(1, ...pts.map((p) => p.hi ?? p.v), r.target ?? 0));
  const iw = Math.max(140, W - M.left - M.right), ih = H - M.top - M.bottom;
  const x = (y: number) => M.left + ((y - x0) / (x1 - x0)) * iw;
  const yy = (v: number) => M.top + ih - (v / dom.hi) * ih;
  const pct = formatter(tg, locale), tick = formatter(tg, locale, true);
  const years = pts.map((p) => p.y);
  const at = hy === null ? null : pts.find((p) => p.y === hy);
  const pathAt = (y: number) => (r.baseline && r.target !== null ? r.baseline.v + ((r.target - r.baseline.v) * (y - r.baseline.y)) / (SDG_YEAR - r.baseline.y) : null);
  return (
    <figure className="chart m1-chart" aria-labelledby={`${uid}-t`}>
      <figcaption id={`${uid}-t`} className="chart__title">
        {title} <SdgBadge status={r.status} year={r.latest?.y} />
      </figcaption>
      <div className="chart__wrap" ref={wrap} onMouseLeave={() => setHy(null)}>
        <svg
          width={W}
          height={H}
          role="img"
          aria-label={`${title}: ${t(`m1.sdg.st.${r.status}` as MessageKey)}`}
          tabIndex={0}
          onBlur={() => setHy(null)}
          onKeyDown={(e) => {
            const i = hy === null ? -1 : years.indexOf(hy);
            if (e.key === "ArrowRight") setHy(years[Math.min(years.length - 1, i + 1)]);
            else if (e.key === "ArrowLeft") setHy(years[i <= 0 ? years.length - 1 : i - 1]);
            else if (e.key === "Escape") setHy(null);
            else return;
            e.preventDefault();
          }}
          onMouseMove={(e) => {
            const b = e.currentTarget.getBoundingClientRect();
            const yr = x0 + ((e.clientX - b.left - M.left) / iw) * (x1 - x0);
            if (years.length) setHy(years.reduce((a, c) => (Math.abs(c - yr) < Math.abs(a - yr) ? c : a)));
          }}
        >
          {dom.ticks.map((v) => (
            <g key={v}>
              <line x1={M.left} x2={M.left + iw} y1={yy(v)} y2={yy(v)} className="chart__grid" />
              <text x={M.left - 6} y={yy(v) + 4} textAnchor="end" className="chart__tick">
                {tick(v)}
              </text>
            </g>
          ))}
          {[x0, tg.baselineYear, 2020, SDG_YEAR].filter((y, i, a) => y >= x0 && a.indexOf(y) === i).map((y) => (
            <text key={y} x={x(y)} y={H - 8} textAnchor="middle" className="chart__tick">
              {y}
            </text>
          ))}
          {r.baseline && r.target !== null ? (
            <>
              <path d={`M${x(r.baseline.y)},${yy(r.baseline.v)}L${x(SDG_YEAR)},${yy(r.target)}`} className="m1-line m1-c2 m1-line--dash" />
              <path d={`M${x(SDG_YEAR)},${yy(r.target) - 6}l6,6l-6,6l-6,-6z`} className="m1-sdg-target" />
            </>
          ) : null}
          {pts.some((p) => p.lo !== undefined) ? (
            // a year can hold two points (two surveys, or a survey and a re-analysis): key by position
            pts.map((p, i) => (p.lo !== undefined && p.hi !== undefined ? <line key={`w${i}`} x1={x(p.y)} x2={x(p.y)} y1={yy(p.lo)} y2={yy(p.hi)} className="m1-whisker m1-c1" /> : null))
          ) : null}
          {pts.length > 1 ? <path d={`M${pts.map((p) => `${x(p.y)},${yy(p.v)}`).join("L")}`} className="m1-line m1-c1" /> : null}
          {pts.map((p, i) => (
            <circle key={i} cx={x(p.y)} cy={yy(p.v)} r={p.y === hy ? 5.5 : 3.5} className="m1-dot m1-c1" />
          ))}
          {hy !== null ? <line x1={x(hy)} x2={x(hy)} y1={M.top} y2={M.top + ih} className="chart__crosshair" /> : null}
        </svg>
        {at ? (
          <Tip x={x(at.y)} y={M.top} width={W}>
            <div className="chart__tooltip-value">{at.p}</div>
            <div>
              <span className="chart__tooltip-key m1-key m1-k1" /> <strong>{at.f?.includes("below_threshold") ? `< ${pct(at.v)}` : pct(at.v)}</strong>
            </div>
            {at.lo !== undefined && at.hi !== undefined ? (
              <div className="muted">
                {fill(t("m1.sdg.interval"), { lo: pct(at.lo), hi: pct(at.hi) })}
              </div>
            ) : null}
            {pathAt(at.y) !== null && r.baseline && at.y >= r.baseline.y ? (
              <div>
                <span className="chart__tooltip-key m1-key m1-k2" /> {t("m1.sdg.path")}: {pct(pathAt(at.y)!)}
              </div>
            ) : null}
          </Tip>
        ) : null}
      </div>
    </figure>
  );
}

/** Long-term progress against the 2030 targets: the selected country's charts, then each member's status. */
export function SdgProgress({ ov, series, members, names, selected, hrefFor, groupName }: { ov: M1Overview; series: (id: string) => M1Pt[]; members: string[]; names: Record<string, string>; selected: string; hrefFor: (c: string) => string; groupName: string }) {
  const { locale, t } = useI18n();
  const tableId = useId();
  // Collapsed by default: the counts and the selected country's row; the full group list opens on request.
  const [showAll, setShowAll] = useState(false);
  const mName = (id: string) => t(`m1.m.${id}` as MessageKey);
  const rows = showAll ? [...members].sort((a, b) => (names[a] ?? a).localeCompare(names[b] ?? b)) : [selected];
  // the selected country's prevalence series come from its summary (full points); numbers from the overview
  const ptsOf = (tg: SdgTarget, c: string) => (tg.unit !== "number" && c === selected ? series(tg.measure) : sdgSeries(ov, tg, c));
  const tgs = activeSdgTargets(ov, (tg) => tg.unit !== "number" && series(tg.measure).length > 0);
  const targetText = (tg: SdgTarget, r: SdgReading) =>
    fill(t(`m1.sdg.tg.${tg.measure}` as MessageKey), { target: r.target === null ? "–" : formatter(tg, locale)(r.target), base: r.baseline ? String(r.baseline.y) : String(tg.baselineYear), cut: fmtNumber(100 * (1 - tg.value), locale, 0) });
  // the SDG indicator itself is a prevalence: shown beside the count its WHO target is set in
  const prevalence = (tg: SdgTarget): string | null => {
    const p = tg.prevalence_measure ? series(tg.prevalence_measure).at(-1) : undefined;
    if (!p) return null;
    const f = (v: number) => `${fmtNumber(v, locale, 1)}%`;
    return fill(t("m1.sdg.prevalence"), { n: tg.sdg ?? "", v: f(p.v), ci: p.lo !== undefined && p.hi !== undefined ? ` (${f(p.lo)}–${f(p.hi)})` : "", p: p.p });
  };
  const validity = (tg: SdgTarget, c: string) => (tg.unit === "number" ? undefined : ov.freshness?.[tg.measure]?.[c]);
  const code = (tg: SdgTarget) => (tg.sdg ? fill(t("m1.sdg.code"), { n: tg.sdg }) : t("m1.sdg.codeWho"));
  const notes = (tg: SdgTarget, r: SdgReading): string[] => {
    const out: string[] = [];
    const f = formatter(tg, locale);
    if (r.status !== "insufficient" && r.intervalCrosses && r.latest && r.target !== null)
      out.push(fill(t(r.status === "achieved" && tg.cmp !== "ge" ? "m1.sdg.crossesMet" : "m1.sdg.crosses"), { v: f(r.latest.v), lo: f(r.latest.lo!), hi: f(r.latest.hi!), target: f(r.target) }));
    if (r.status === "met_worsening" && r.baseline && r.latest) out.push(fill(t("m1.sdg.metWorse"), { from: f(r.baseline.v), fy: r.baseline.y, to: f(r.latest.v), ty: r.latest.y }));
    if (r.status === "achieved") out.push(fill(t("m1.sdg.oneEstimate"), { y: r.latest!.y }));
    if (r.latest && r.outdated) out.push(fill(t(r.outdated === "survey" ? "m1.sdg.stale" : "m1.sdg.expired"), { y: r.latest.y }));
    if (tg.unit === "number" && r.status === "insufficient") out.push(t("m1.sdg.noNumbers"));
    return out;
  };
  const counts = tgs.map((tg) => {
    const c = noCounts();
    for (const m of members) c[sdgReading(sdgSeries(ov, tg, m), tg, validity(tg, m)).status] += 1;
    return c;
  });
  return (
    <>
      <div className="small-multiples">
        {tgs.map((tg) => {
          const pts = ptsOf(tg, selected);
          const r = sdgReading(pts, tg, validity(tg, selected));
          return (
            <div key={tg.measure}>
              {pts.length ? (
                <SdgChart pts={pts} tg={tg} r={r} title={`${code(tg)} · ${mName(tg.measure)} · ${names[selected] ?? selected}`} />
              ) : (
                <figure className="chart m1-chart">
                  <figcaption className="chart__title">
                    {code(tg)} · {mName(tg.measure)} · {names[selected] ?? selected} <SdgBadge status={r.status} />
                  </figcaption>
                  <p className="small muted">{t("m1.ch.noData")}</p>
                </figure>
              )}
              {notes(tg, r).map((n) => (
                <p key={n} className="small m1-warn">
                  {n}
                </p>
              ))}
              {prevalence(tg) ? <p className="small">{prevalence(tg)}</p> : null}
              {r.target !== null || pts.length ? <p className="small muted">{targetText(tg, r)}</p> : null}
            </div>
          );
        })}
      </div>
      <p className="small muted">
        {t("m1.sdg.rule")}{" "}
        {ov.sdg_targets ? (
          <a href={ov.sdg_targets.source_url} target="_blank" rel="noopener noreferrer">
            {fill(t("m1.sdg.version"), { v: ov.sdg_targets.version })}
          </a>
        ) : null}
      </p>
      <h3 className="chart__title">{fill(t("m1.sdg.groupTitle"), { group: groupName })}</h3>
      <div id={tableId} className="table-wrap" tabIndex={0} role="region" aria-label={fill(t("m1.sdg.groupTitle"), { group: groupName })}>
        <table className="data data--compact m1-sdg-table">
          <thead>
            <tr>
              <th scope="col">{t("m1.f.country")}</th>
              {tgs.map((tg) => (
                <th key={tg.measure} scope="col">
                  {code(tg)}
                  <div className="small muted">{mName(tg.measure)}</div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr className="m1-sdg-counts">
              <th scope="row">{t("m1.sdg.counts")}</th>
              {counts.map((c, i) => (
                <td key={i} className="small">
                  {/* icon and number, the words in the key below the table and for screen readers */}
                  <span className="m1-sdg-counts__list">
                    {STATUSES.map((k) => (
                      <span key={k} className={`m1-sdg-badge m1-sdg-badge--${k}`} title={`${t(`m1.sdg.st.${k}` as MessageKey)}: ${c[k]}`}>
                        <span aria-hidden="true">{ICON[k]}</span> {c[k]}
                        <span className="visually-hidden"> {t(`m1.sdg.st.${k}` as MessageKey)}</span>
                      </span>
                    ))}
                  </span>
                </td>
              ))}
            </tr>
            {rows.map((c) => (
              <tr key={c} className={c === selected ? "m1-row--sel" : undefined}>
                <th scope="row">
                  <Link href={hrefFor(c)} scroll={false}>
                    {names[c] ?? c}
                  </Link>
                </th>
                {tgs.map((tg) => {
                  const r = sdgReading(ptsOf(tg, c), tg, validity(tg, c));
                  return (
                    <td key={tg.measure} className="small">
                      <SdgBadge status={r.status} year={r.latest?.y} />
                      {r.latest && r.status !== "insufficient" ? <span className="muted"> {formatter(tg, locale)(r.latest.v)} ({r.latest.p})</span> : null}
                      {r.latest && r.outdated ? <div className="m1-warn">{fill(t("m1.sdg.staleShort"), { y: r.latest.y })}</div> : null}
                      {r.intervalCrosses && r.status !== "insufficient" ? <div className="m1-warn">{t("m1.sdg.crossesShort")}</div> : null}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted m1-sdg-key">
        {t("m1.sdg.key")}:{" "}
        {STATUSES.map((k) => (
          <SdgBadge key={k} status={k} />
        ))}
      </p>
      {members.length > 1 ? (
        <p>
          <button type="button" className="btn btn--secondary btn--small" aria-expanded={showAll} aria-controls={tableId} onClick={() => setShowAll((s) => !s)}>
            {showAll ? fill(t("m1.sdg.showSelected"), { country: names[selected] ?? selected }) : fill(t("m1.sdg.showAll"), { n: String(members.length) })}
          </button>
        </p>
      ) : null}
      <KampalaTargets ov={ov} series={series} members={members} country={names[selected] ?? selected} selected={selected} groupName={groupName} />
    </>
  );
}

/** The Kampala CAADP targets for 2035: the selected country's latest value and status, and how many members have each status.
 * A reduction has no target value, and no status, before the baseline year's own estimate is published. */
function KampalaTargets({ ov, series, members, country, selected, groupName }: { ov: M1Overview; series: (id: string) => M1Pt[]; members: string[]; country: string; selected: string; groupName: string }) {
  const { locale, t } = useI18n();
  const k = ov.kampala_targets;
  if (!k) return null;
  const pct = (v: number) => `${fmtNumber(v, locale, 1)}%`;
  const years = { base: String(k.baseline_year), year: String(k.target_year) };
  const read = (tg: SdgTarget, c: string) => sdgReading(c === selected && series(tg.measure).length ? series(tg.measure) : (ov.series[tg.measure]?.[c] ?? []), tg, ov.freshness?.[tg.measure]?.[c]);
  return (
    <>
      <h3 id="m1-kampala" className="m1-anchor">{fill(t("m1.ka.title"), { country })}</h3>
      <p className="small">{fill(t("m1.ka.basis"), years)}</p>
      <div className="table-wrap" tabIndex={0} role="region" aria-label={fill(t("m1.ka.title"), { country })}>
        <table className="data data--compact">
          <thead>
            <tr>
              <th scope="col">{t("m1.ka.target")}</th>
              <th scope="col">{t("m1.ka.latest")}</th>
              <th scope="col">{fill(t("m1.ka.value"), years)}</th>
              <th scope="col">{t("m1.ka.status")}</th>
              <th scope="col">{fill(t("m1.ka.group"), { group: groupName })}</th>
            </tr>
          </thead>
          <tbody>
            {k.targets.map((tg) => {
              const r = read(tg, selected);
              const n = noCounts();
              for (const m of members) n[read(tg, m).status] += 1;
              const why = r.outdated ? fill(t("m1.sdg.staleShort"), { y: r.latest!.y }) : r.status === "too_early" ? fill(t(tg.survey ? "m1.ka.waitSurvey" : tg.kind === "relative" && !r.baseline ? "m1.ka.waitBase" : "m1.ka.waitLater"), years) : null;
              return (
                <tr key={tg.measure}>
                  <th scope="row">
                    {t(`m1.ka.tg.${tg.measure}` as MessageKey)}
                    <div className="small muted">{t(`m1.m.${tg.measure}` as MessageKey)}</div>
                  </th>
                  <td>{r.latest ? `${r.latest.f?.includes("below_threshold") ? "< " : ""}${pct(r.latest.v)} (${r.latest.p})` : t("m1.k.noValue")}</td>
                  <td>{r.target === null ? "–" : `${tg.cmp === "lt" ? "< " : "≤ "}${pct(r.target)}`}</td>
                  <td className="small">
                    <SdgBadge status={r.status} year={r.status === "too_early" ? undefined : r.latest?.y} />
                    {why ? <div className="muted">{why}</div> : null}
                    {r.intervalCrosses ? <div className="m1-warn">{t("m1.sdg.crossesShort")}</div> : null}
                  </td>
                  <td className="small">
                    <span className="m1-sdg-counts__list">
                      {K_STATUSES.filter((s) => n[s]).map((s) => (
                        <span key={s} className={`m1-sdg-badge m1-sdg-badge--${s}`} title={`${t(`m1.sdg.st.${s}` as MessageKey)}: ${n[s]}`}>
                          <span aria-hidden="true">{ICON[s]}</span> {n[s]}
                          <span className="visually-hidden"> {t(`m1.sdg.st.${s}` as MessageKey)}</span>
                        </span>
                      ))}
                    </span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="small muted m1-sdg-key">
        {t("m1.sdg.key")}:{" "}
        {K_STATUSES.map((s) => (
          <SdgBadge key={s} status={s} />
        ))}
      </p>
      <p className="small muted">
        {t("m1.ka.rule")}{" "}
        <a href={k.source_url} target="_blank" rel="noopener noreferrer">
          {fill(t("m1.sdg.version"), { v: k.version })}
        </a>
      </p>
    </>
  );
}
