"use client";

import { useEffect, useId, useMemo, useRef, useState } from "react";
import { AFRICA as G, UnBoundaryLines } from "@/components/map/UnBoundaries";
import { useI18n } from "@/components/Providers";
import { PUBLIC_API_BASE } from "@/lib/api";
import { fmtDate, fmtInt, fmtMonth, fmtShare } from "@/lib/format";
import type { MessageKey } from "@/lib/i18n";
import { bandLabels } from "@/lib/map-layers";
import { classIndex, fill, inForce, PHASE_SHARE_BREAKS, type AcuteValidity, type PhaseKey } from "@/lib/m1";
import { TableTwin } from "./chartKit";

type Ph = "1" | "2" | "3" | "4" | "5" | "3+" | "4+";
interface UnitValue {
  population: number;
  phases: Partial<Record<Ph, number>>;
  phase_share_pct?: Partial<Record<Ph, number | null>>;
  share_phase3plus_pct: number | null;
  areas: number;
  areas_without_population: number;
  highest_area_phase: number | null;
  partial_admin1?: boolean;
  possible_overlap?: boolean;
  /** Areas split between this and another region by an admin-1 reform, so not included (Mali). */
  incomplete_areas?: string[];
}
interface SpecialGroup {
  name: string;
  adm1: string | null;
  group: string;
  population: number | null;
  phase_class: number | null;
  share_phase3plus_pct: number | null;
}
interface SubAnalysis {
  situation: "current" | "projected";
  period_start: string;
  period_end: string;
  analysis_cycle: string;
  classification_system: string;
  validity: AcuteValidity;
  coverage: "full" | "partial" | "unknown";
  units: Record<string, UnitValue>;
  unmatched_areas: number;
  unmatched_population?: number;
  split_areas?: { name: string; population: number | null }[];
  special_groups: SpecialGroup[];
  basis?: string;
}
export interface Subnational {
  iso3: string;
  method_version: string;
  boundary?: { source: string; licence: string; boundary_version: string; disclaimer: string };
  units: { pcode: string; name: string; d: string; cx: number; cy: number }[];
  crosswalk?: {
    matched: number;
    unmatched: { ch_adm1: string; ch_pcode?: string | null; reason: string }[];
    /** Countries whose admin-1 units were redrawn: CH areas placed from the former cercles or provinces. */
    reform?: { boundary_version: string; reform: string; placed_areas: number; split: { name: string; regions: string[] }[] } | null;
  };
  analyses: SubAnalysis[];
  reason?: string;
}

const PHASES: Ph[] = ["3+", "4+", "1", "2", "3", "4", "5"];
const cache = new Map<string, Promise<Subnational>>();
const load = (iso3: string) => {
  let p = cache.get(iso3);
  if (!p) {
    p = fetch(`${PUBLIC_API_BASE}/api/v1/food-security/${encodeURIComponent(iso3)}/subnational`).then((r) => (r.ok ? (r.json() as Promise<Subnational>) : Promise.reject(new Error(String(r.status)))));
    p.catch(() => cache.delete(iso3));
    cache.set(iso3, p);
  }
  return p;
};

/** The bounding box of a set of SVG paths made of absolute x,y pairs (the map's own paths), padded. */
function boundsOf(ds: string[], pad = 0.06): [number, number, number, number] {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const d of ds) {
    const n = d.match(/-?\d+(?:\.\d+)?/g) ?? [];
    for (let i = 0; i + 1 < n.length; i += 2) {
      const x = Number(n[i]), y = Number(n[i + 1]);
      if (x < x0) x0 = x;
      if (x > x1) x1 = x;
      if (y < y0) y0 = y;
      if (y > y1) y1 = y;
    }
  }
  if (!Number.isFinite(x0)) return [0, 0, 905, 740];
  const w = x1 - x0, h = y1 - y0, p = Math.max(w, h) * pad;
  return [x0 - p, y0 - p, w + 2 * p, h + 2 * p];
}

/** CH/IPC figures per admin-1 unit, computed by the API from the areas' figures (not an official admin-1 phase),
 * on COD-AB admin-1 boundaries clipped to the UN country polygon. Units are selectable (pointer, Enter or Space);
 * special population groups (displaced people, refugees, camps) are listed apart, never mapped or added in. The UN
 * lines draw the international borders; the UN disclaimer is on the map; a table carries the same values. */
export function SubnationalMap({ iso3, name, preferred }: { iso3: string; name: string; preferred?: { period_start: string; situation: string } | null }) {
  const { locale, t } = useI18n();
  const uid = useId().replace(/:/g, "");
  const [data, setData] = useState<Subnational | null>(null);
  const [error, setError] = useState(false);
  const [ai, setAi] = useState<number | null>(null);
  const [phase, setPhase] = useState<Ph>("3+");
  const [sel, setSel] = useState<string | null>(null);
  const [tip, setTip] = useState<{ pcode: string; x: number; y: number; w: number } | null>(null);
  const wrap = useRef<HTMLDivElement>(null);
  const [prevIso, setPrevIso] = useState(iso3);
  if (prevIso !== iso3) {
    setPrevIso(iso3);
    setData(null);
    setError(false);
    setAi(null);
    setSel(null);
  }
  useEffect(() => {
    let live = true;
    load(iso3).then(
      (d) => live && setData(d),
      () => live && setError(true),
    );
    return () => {
      live = false;
    };
  }, [iso3]);

  const analyses = useMemo(() => data?.analyses ?? [], [data]);
  // default: the analysis the page shows (the latest broadly covered current analysis), else the latest current one
  const defaultIdx = useMemo(() => {
    if (!analyses.length) return null;
    const i = preferred ? analyses.findIndex((a) => a.period_start === preferred.period_start && a.situation === preferred.situation) : -1;
    if (i >= 0) return i;
    const cur = analyses.map((a, k) => [a, k] as const).filter(([a]) => a.situation === "current");
    return (cur.at(-1) ?? [null, analyses.length - 1])[1];
  }, [analyses, preferred]);
  const idx = ai ?? defaultIdx;
  const a = idx === null ? null : analyses[idx];
  const vb = useMemo(() => boundsOf((data?.units ?? []).map((u) => u.d)), [data]);

  if (error) return <p className="small m1-warn">{t("m1.sn.error")}</p>;
  if (!data) return <p className="small muted">{t("m1.f.loading")}</p>;
  if (!data.units.length || !analyses.length || !a)
    return (
      <p className="small muted">
        {t("m1.sn.none")} {data.reason ? <span className="small">({data.reason.split(":")[0]})</span> : null}
      </p>
    );

  const unitName = Object.fromEntries(data.units.map((u) => [u.pcode, u.name]));
  const share = (v: UnitValue | undefined): number | null => {
    if (!v) return null;
    if (phase === "3+") return v.share_phase3plus_pct;
    const s = v.phase_share_pct?.[phase];
    if (s !== undefined && s !== null) return s;
    const n = v.phases[phase];
    return n !== undefined && v.population ? (100 * n) / v.population : null;
  };
  const breaks = PHASE_SHARE_BREAKS[phase as PhaseKey];
  const phName = (p: string) => t(`m1.ph.${p}` as MessageKey);
  const span = (x: { period_start: string; period_end: string }) => `${fmtMonth(x.period_start, locale)} – ${fmtMonth(x.period_end, locale)}`;
  const withValue = data.units.filter((u) => share(a.units[u.pcode]) !== null);
  const rows = [...withValue].sort((p, q) => (share(a.units[q.pcode]) ?? 0) - (share(a.units[p.pcode]) ?? 0));
  const selV = sel ? a.units[sel] : undefined;
  const others = Object.entries(G.countries).filter(([c]) => c !== iso3);
  const place = (pcode: string, cx?: number, cy?: number) => {
    const box = wrap.current?.getBoundingClientRect();
    if (!box) return;
    if (cx !== undefined && cy !== undefined) return setTip({ pcode, x: cx - box.left, y: cy - box.top, w: box.width });
    const u = data.units.find((x) => x.pcode === pcode);
    if (!u) return;
    const k = Math.min(box.width / vb[2], box.height / vb[3]);
    setTip({ pcode, x: (box.width - vb[2] * k) / 2 + (u.cx - vb[0]) * k, y: (box.height - vb[3] * k) / 2 + (u.cy - vb[1]) * k, w: box.width });
  };
  const label = (pcode: string) => {
    const v = a.units[pcode];
    const s = share(v);
    return `${unitName[pcode]}: ${s === null ? t("m1.sn.noValue") : `${fmtShare(s, locale)} ${phName(phase)}`}`;
  };
  const tipV = tip ? a.units[tip.pcode] : undefined;

  return (
    <div className="m1-sn">
      <div className="m1-maptools" role="group" aria-label={t("m1.sn.title")}>
        <div className="field">
          <label htmlFor={`${uid}-a`}>{t("m1.sn.analysis")}</label>
          <select id={`${uid}-a`} value={idx ?? ""} onChange={(e) => (setAi(Number(e.target.value)), setSel(null))}>
            {analyses
              .map((x, k) => [x, k] as const)
              .reverse()
              .map(([x, k]) => (
                <option key={k} value={k}>
                  {span(x)} · {t(x.situation === "current" ? "m1.f.current" : "m1.f.projected")} · {t(`m1.va.${x.validity}` as MessageKey)}
                </option>
              ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor={`${uid}-p`}>{t("m1.ly.phase")}</label>
          <select id={`${uid}-p`} value={phase} onChange={(e) => setPhase(e.target.value as Ph)}>
            {PHASES.map((p) => (
              <option key={p} value={p}>
                {phName(p)}
              </option>
            ))}
          </select>
        </div>
      </div>
      <p className="small m1-layer-warn" role="note">
        <strong>{t("m1.sn.basisTitle")}.</strong> {t("m1.sn.basis")}
      </p>
      {!inForce(a.validity) ? <p className="small m1-warn">{fill(t("m1.sn.notInForce"), { period: span(a), status: t(`m1.va.${a.validity}` as MessageKey) })}</p> : null}
      {a.unmatched_areas || (data.crosswalk?.unmatched.length ?? 0) || withValue.length < data.units.length ? (
        <p className="small m1-cov-warn" role="note">
          <strong>{t("m1.map.covWarnTitle")}.</strong> {fill(t("m1.sn.cov"), { n: withValue.length, of: data.units.length })}
          {a.unmatched_areas ? ` ${fill(t("m1.sn.unmatchedAreas"), { n: fmtInt(a.unmatched_areas, locale), people: fmtInt(a.unmatched_population ?? 0, locale) })}` : ""}
          {data.crosswalk?.unmatched.length ? ` ${fill(t("m1.sn.unmatchedUnits"), { list: data.crosswalk.unmatched.map((u) => `${u.ch_adm1} (${t(`m1.sn.r.${u.reason}` as MessageKey)})`).join(", ") })}` : ""}
        </p>
      ) : null}
      {data.crosswalk?.reform ? (
        <p className="small m1-layer-warn" role="note">
          <strong>{t("m1.sn.reformTitle")}.</strong> {fill(t("m1.sn.reform"), { version: data.crosswalk.reform.boundary_version })}
          {a.split_areas?.length
            ? ` ${fill(t("m1.sn.reformSplit"), { list: a.split_areas.map((x) => `${x.name} (${fmtInt(x.population ?? 0, locale)})`).join(", ") })}`
            : ""}
        </p>
      ) : null}
      <figure className="africa-map m1-map" aria-labelledby={`${uid}-cap`}>
        <h3 className="m1-map__heading">
          {fill(t("m1.sn.mapTitle"), { phase: phName(phase), country: name, period: span(a) })}
        </h3>
        <div className="m1-map__wrap" ref={wrap} onMouseLeave={() => setTip(null)}>
          <svg viewBox={vb.join(" ")} role="img" aria-labelledby={`${uid}-t`} preserveAspectRatio="xMidYMid meet">
            <title id={`${uid}-t`}>{fill(t("m1.sn.mapTitle"), { phase: phName(phase), country: name, period: span(a) })}</title>
            <defs>
              <pattern id={`${uid}-h`} width="3" height="3" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
                <rect width="3" height="3" className="map-hatch-bg" />
                <line x1="0" y1="0" x2="0" y2="3" className="map-hatch-line" />
              </pattern>
            </defs>
            {others.map(([c, s]) => (
              <path key={c} d={s.d} className="map-other-fill" aria-hidden="true" />
            ))}
            {[...G.others, ...G.undetermined].map((o) => (
              <path key={o.id} d={o.d} className="map-other-fill" aria-hidden="true" />
            ))}
            {data.units.map((u) => {
              const v = a.units[u.pcode];
              const s = share(v);
              const cls = s === null ? "map-missing" : `map-s${classIndex(s, breaks) + 1}`;
              return (
                <g
                  key={u.pcode}
                  role="button"
                  tabIndex={0}
                  aria-pressed={sel === u.pcode}
                  aria-label={`${label(u.pcode)}. ${t("m1.sn.select")}`}
                  className="m1-sn__unit"
                  onClick={() => setSel(sel === u.pcode ? null : u.pcode)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      setSel(sel === u.pcode ? null : u.pcode);
                    }
                  }}
                  onMouseEnter={(e) => place(u.pcode, e.clientX, e.clientY)}
                  onMouseMove={(e) => place(u.pcode, e.clientX, e.clientY)}
                  onFocus={() => place(u.pcode)}
                  onBlur={() => setTip(null)}
                >
                  <path d={u.d} className={`map-shape ${cls} m1-adm1${v?.partial_admin1 || v?.incomplete_areas?.length ? " m1-adm1--partial" : ""}`} fill={s === null ? `url(#${uid}-h)` : undefined} />
                </g>
              );
            })}
            <UnBoundaryLines />
            {sel ? <path d={data.units.find((u) => u.pcode === sel)?.d} className="m1-map__sel m1-adm1__sel" aria-hidden="true" /> : null}
          </svg>
          {tip ? (
            <div className="chart__tooltip m1-map__tip" style={{ left: Math.max(4, Math.min(tip.x + 12, tip.w - 260)), top: tip.y + 14 }} aria-hidden="true">
              <div className="chart__tooltip-value">{unitName[tip.pcode]}</div>
              {tipV ? (
                <>
                  <div>
                    {phName(phase)}: <strong>{share(tipV) === null ? t("m1.sn.noValue") : fmtShare(share(tipV), locale)}</strong>
                    {tipV.phases[phase] !== undefined ? <span className="muted"> · {fmtInt(tipV.phases[phase], locale)}</span> : null}
                  </div>
                  <div className="muted">
                    {fmtInt(tipV.population, locale)} {t("m1.map.analysed")} · {fill(t("m1.sn.areas"), { n: tipV.areas })}
                  </div>
                  {tipV.partial_admin1 ? <div className="m1-warn">{t("m1.sn.partialUnit")}</div> : null}
                  {tipV.incomplete_areas?.length ? <div className="m1-warn">{fill(t("m1.sn.incompleteUnit"), { list: tipV.incomplete_areas.join(", ") })}</div> : null}
                </>
              ) : (
                <div className="muted">{t("m1.sn.noValue")}</div>
              )}
              <div className="small muted">{t("m1.sn.select")}</div>
            </div>
          ) : null}
          <p className="small muted m1-map__attrib">{data.boundary?.disclaimer ?? t("map.disclaimer")}</p>
        </div>
        <figcaption id={`${uid}-cap`} className="m1-map__side">
          <div className="m1-map__focus" aria-live="polite">
            {sel ? (
              <>
                <p className="m1-map__focus-name">{unitName[sel]}</p>
                {selV ? (
                  <>
                    <p className="m1-map__focus-value">
                      {fmtShare(selV.share_phase3plus_pct, locale)} <span className="small">{t("fs.phase3")}</span>
                    </p>
                    <p className="small">
                      {fmtInt(selV.phases["3+"], locale)} {t("m1.map.persons")} · {fmtInt(selV.population, locale)} {t("m1.map.analysed")}
                    </p>
                    <table className="data data--compact m1-sn__phases">
                      <tbody>
                        {(["1", "2", "3", "4", "5"] as const).map((p) => (
                          <tr key={p}>
                            <th scope="row">
                              <span className={`m1-swatch m1-ipc${p}`} aria-hidden="true" />
                              {phName(p)}
                            </th>
                            <td className="num">{fmtInt(selV.phases[p], locale)}</td>
                            <td className="num">{fmtShare(selV.phase_share_pct?.[p] ?? (selV.population ? (100 * (selV.phases[p] ?? 0)) / selV.population : null), locale)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    <p className="small muted">
                      {fill(t("m1.sn.areas"), { n: selV.areas })}
                      {selV.areas_without_population ? ` · ${fill(t("m1.sn.noPop"), { n: selV.areas_without_population })}` : ""}
                      {selV.highest_area_phase ? ` · ${fill(t("m1.sn.highest"), { p: phName(String(selV.highest_area_phase)) })}` : ""}
                    </p>
                    {selV.partial_admin1 ? <p className="small m1-warn">{t("m1.sn.partialUnit")}</p> : null}
                    {selV.incomplete_areas?.length ? <p className="small m1-warn">{fill(t("m1.sn.incompleteUnit"), { list: selV.incomplete_areas.join(", ") })}</p> : null}
                  </>
                ) : (
                  <p className="small">{t("m1.sn.noValue")}</p>
                )}
                <button type="button" className="btn btn--secondary btn--small" onClick={() => setSel(null)}>
                  {t("m1.sn.clear")}
                </button>
              </>
            ) : (
              <p className="small">{t("m1.sn.prompt")}</p>
            )}
          </div>
          <p className="small m1-legend-title">
            <strong>
              {phName(phase)} · % {t("fs.shareAnalysed")}
            </strong>
          </p>
          <ul className="map-legend">
            {bandLabels(breaks, locale).map((b, k) => (
              <li key={k}>
                <svg width="18" height="12" aria-hidden="true">
                  <rect width="18" height="12" rx="2" className={`map-shape map-s${k + 1}`} />
                </svg>
                {b}%
              </li>
            ))}
            <li>
              <svg width="18" height="12" aria-hidden="true">
                <rect width="18" height="12" rx="2" className="map-shape" fill={`url(#${uid}-h)`} />
              </svg>
              {t("m1.sn.noValue")}
            </li>
            <li>
              <svg width="18" height="12" aria-hidden="true">
                <rect x="1" y="1" width="16" height="10" rx="2" className="map-shape map-s2 m1-adm1--partial" />
              </svg>
              {t("m1.sn.partialUnit")}
            </li>
          </ul>
          <p className="small muted">
            {t("m1.sn.boundary")} {data.boundary ? `${data.boundary.source} · ${data.boundary.boundary_version} · ${data.boundary.licence}` : ""}
          </p>
        </figcaption>
      </figure>
      <TableTwin summary={t("m1.sn.table")}>
        <table className="data data--compact">
          <caption className="visually-hidden">{t("m1.sn.table")}</caption>
          <thead>
            <tr>
              <th scope="col">{t("m1.sn.unit")}</th>
              <th scope="col" className="num">{phName(phase)}</th>
              <th scope="col" className="num">{t("m1.map.persons")}</th>
              <th scope="col" className="num">{t("fs.analysed")}</th>
              <th scope="col" className="num">{t("m1.sn.areasCol")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((u) => {
              const v = a.units[u.pcode];
              return (
                <tr key={u.pcode} className={sel === u.pcode ? "m1-row--sel" : undefined}>
                  <th scope="row">
                    {u.name}
                    {v.partial_admin1 ? <span className="small m1-warn"> · {t("m1.sn.partialShort")}</span> : null}
                    {v.incomplete_areas?.length ? <span className="small m1-warn"> · {t("m1.sn.incompleteShort")}</span> : null}
                  </th>
                  <td className="num">{fmtShare(share(v), locale)}</td>
                  <td className="num">{fmtInt(v.phases[phase], locale)}</td>
                  <td className="num">{fmtInt(v.population, locale)}</td>
                  <td className="num">{fmtInt(v.areas, locale)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </TableTwin>
      {a.special_groups.length ? (
        <div className="m1-sn__special">
          <h3 className="chart__title">{t("m1.sn.specialTitle")}</h3>
          <p className="small muted">{t("m1.sn.specialNote")}</p>
          <div className="table-wrap" tabIndex={0} role="region" aria-label={t("m1.sn.specialTitle")}>
            <table className="data data--compact">
              <thead>
                <tr>
                  <th scope="col">{t("m1.sn.group")}</th>
                  <th scope="col">{t("m1.sn.kind")}</th>
                  <th scope="col">{t("m1.sn.unit")}</th>
                  <th scope="col" className="num">{t("fs.analysed")}</th>
                  <th scope="col" className="num">{t("fs.phase3")}</th>
                  <th scope="col">{t("m1.sn.groupPhase")}</th>
                </tr>
              </thead>
              <tbody>
                {a.special_groups.map((g, i) => (
                  <tr key={i}>
                    <th scope="row">{g.name}</th>
                    <td className="small">{t(`m1.sn.g.${g.group}` as MessageKey)}</td>
                    <td className="small">{g.adm1 ?? "–"}</td>
                    <td className="num">{fmtInt(g.population, locale)}</td>
                    <td className="num">{fmtShare(g.share_phase3plus_pct, locale)}</td>
                    <td className="small">{g.phase_class ? phName(String(g.phase_class)) : "–"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}
      <p className="small muted">
        {fill(t("m1.sn.method"), { version: data.method_version, date: fmtDate(a.period_end, locale), cycle: a.analysis_cycle, system: a.classification_system })}
      </p>
    </div>
  );
}
