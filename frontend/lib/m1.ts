// M1 dashboard: types of the overview and summary payloads, and the pure helpers the page and its charts share.
// No React here, and only relative imports, so `npm test` can load it directly.

/** One point of a series, compact: year shown under (`y`), value, period label (`p`), flags; the country's own
 * series also carry period, source, evidence type, observation id and confidence bounds. */
export interface M1Pt {
  y: number;
  v: number;
  p: string;
  f?: string[];
  s?: string;
  e?: string;
  d?: string;
  t?: string;
  id?: string;
  lo?: number;
  hi?: number;
}

export type M1Domain = "acute" | "food_access" | "nutrition" | "diet_cost";
export type M1Basis = "hub" | "who_unicef" | "fao_hunger_map";

export interface M1Measure {
  id: string;
  domain: M1Domain;
  unit: string;
  /** Lower bounds of map classes 2-5. */
  breaks: number[];
  basis: M1Basis;
  /** Which direction is a deterioration; null when there is none (a cost in current PPP dollars). */
  worse: "up" | null;
  name: string | null;
  stale_after_days: number | null;
  expire_after_days: number | null;
  datasets: string[];
}

export interface M1Analysis {
  situation: "current" | "projected";
  period_start: string;
  period_end: string;
  phase3plus?: number;
  population_analysed?: number;
  share_phase3plus_pct?: number;
  classification_system?: string;
  flags?: string[];
  analysed_share_of_national_pct?: number;
}

export interface M1Overview {
  as_of: string;
  countries: { iso3: string; name_en: string; name_fr: string }[];
  measures: M1Measure[];
  series: Record<string, Record<string, M1Pt[]>>;
  acute: Record<string, { analyses: M1Analysis[]; national_population: number | null }>;
  acute_max_age_days: number;
  freshness: Record<string, Record<string, string>>;
  findings_rules: string;
}

export interface M1Finding {
  kind: "concern" | "finding" | "limitation";
  code: string;
  measure: string | null;
  params: Record<string, unknown>;
  observation_ids: string[];
}

export interface M1Findings {
  items: M1Finding[];
  rules: string;
  counts: { concern: number; finding: number; limitation: number };
  benchmark: { group: string; members: number; medians: Record<string, { median: number; n: number; members: number }> };
}

export type Situation = "current" | "projected";

export const ACUTE_IDS = ["acute_fi_phase3plus_share", "acute_fi_phase3plus"];
export const isAcute = (id: string) => ACUTE_IDS.includes(id);
export const DEFAULT_MEASURE = "acute_fi_phase3plus_share";

/** The value a map, a ranking or a table shows for one country. */
export interface Cell {
  v: number;
  /** Year it is shown under. */
  y: number;
  /** Period label: "2023-2025", "2024", or the analysis period's ISO dates "2025-10-01/2025-12-31". */
  p: string;
  flags: string[];
  persons?: number;
  analysed?: number;
  analysedShareOfNational?: number;
  system?: string;
  stale?: boolean;
  partial?: boolean;
}

const yearOf = (iso: string) => Number(iso.slice(0, 4));
const days = (a: string, b: string) => (Date.parse(a) - Date.parse(b)) / 86_400_000;

/** The CH/IPC analysis shown for a country: the latest of the situation (in `year` when given, by start of
 * period), preferring one that covers the usual area over a later partial re-analysis, as the API does. */
export function pickAnalysis(analyses: M1Analysis[], situation: Situation, year: number | null): M1Analysis | null {
  const of = analyses.filter((a) => a.situation === situation && a.population_analysed && (year === null || yearOf(a.period_start) === year));
  const full = of.filter((a) => !(a.flags ?? []).includes("partial_area_coverage"));
  const pool = full.length ? full : of;
  return pool.length ? pool.reduce((a, b) => (b.period_start >= a.period_start ? b : a)) : null;
}

export function cellFor(ov: M1Overview, measure: string, iso3: string, year: number | null, situation: Situation): Cell | null {
  if (isAcute(measure)) {
    const a = pickAnalysis(ov.acute[iso3]?.analyses ?? [], situation, year);
    if (!a) return null;
    const v = measure === "acute_fi_phase3plus" ? a.phase3plus : a.share_phase3plus_pct;
    if (v === undefined || v === null) return null;
    const flags = a.flags ?? [];
    return {
      v,
      y: yearOf(a.period_start),
      p: `${a.period_start}/${a.period_end}`,
      flags,
      persons: a.phase3plus,
      analysed: a.population_analysed,
      analysedShareOfNational: a.analysed_share_of_national_pct,
      system: a.classification_system,
      stale: situation === "current" && days(ov.as_of, a.period_end) > ov.acute_max_age_days,
      partial: flags.includes("partial_area_coverage"),
    };
  }
  const pts = ov.series[measure]?.[iso3] ?? [];
  const pt = year === null ? pts.at(-1) : pts.filter((p) => p.y === year).at(-1);
  return pt ? { v: pt.v, y: pt.y, p: pt.p, flags: pt.f ?? [] } : null;
}

/** Years with at least one value of the measure, newest first. */
export function yearsOf(ov: M1Overview, measure: string, situation: Situation): number[] {
  const ys = new Set<number>();
  if (isAcute(measure)) {
    for (const c of Object.values(ov.acute)) for (const a of c.analyses) if (a.situation === situation) ys.add(yearOf(a.period_start));
  } else {
    for (const pts of Object.values(ov.series[measure] ?? {})) for (const p of pts) ys.add(p.y);
  }
  return [...ys].sort((a, b) => b - a);
}

/** Class 0-4 on the measure's breaks (below the first break: 0). */
export function classIndex(v: number, breaks: number[]): number {
  let k = 0;
  while (k < breaks.length && v >= breaks[k]) k += 1;
  return k;
}

/** The point about five years before the latest, in the same series (for "then and now"); null when none. */
export function earlierPoint(pts: M1Pt[], years = 5): M1Pt | null {
  const last = pts.at(-1);
  if (!last) return null;
  return pts.filter((p) => p.y <= last.y - years).at(-1) ?? null;
}

export function median(xs: number[]): number | null {
  const s = [...xs].sort((a, b) => a - b);
  if (!s.length) return null;
  const n = s.length;
  return n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2;
}

/** Whether a change is a deterioration, an improvement or neither (no direction, or below `min`). */
export function tone(worse: "up" | null, delta: number | null | undefined, min = 0): "worse" | "better" | "neutral" {
  if (delta === null || delta === undefined || worse === null || Math.abs(delta) < min || delta === 0) return "neutral";
  return delta > 0 === (worse === "up") ? "worse" : "better";
}

/** RFC 4180 CSV, with a byte-order mark so spreadsheet programs read accents right. */
export function toCsv(rows: (string | number | null | undefined)[][]): string {
  const q = (x: string | number | null | undefined) => {
    const s = x === null || x === undefined ? "" : String(x);
    return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  return "﻿" + rows.map((r) => r.map(q).join(",")).join("\r\n") + "\r\n";
}

/** "{name} rose by {n}" + {name: "x", n: 2} -> "x rose by 2". Unknown placeholders are left as they are. */
export function fill(template: string, params: Record<string, string | number>): string {
  return template.replace(/\{(\w+)\}/g, (m, k: string) => (k in params ? String(params[k]) : m));
}

export interface M1Query {
  country: string;
  group: string;
  measure: string;
  year: number | null;
  situation: Situation;
}

/** The page URL for a state: defaults are left out so shared links stay short. */
export function m1Href(q: M1Query): string {
  const sp = new URLSearchParams();
  sp.set("country", q.country);
  if (q.group && q.group !== "africa") sp.set("group", q.group);
  if (q.measure !== DEFAULT_MEASURE) sp.set("measure", q.measure);
  if (q.year !== null) sp.set("year", String(q.year));
  if (q.situation !== "current") sp.set("situation", q.situation);
  return `/modules/M1?${sp.toString()}`;
}
