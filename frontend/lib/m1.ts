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
  /** Validation status of the observation (one country's full series only). */
  vs?: string | null;
  lo?: number;
  hi?: number;
}

/** The anaemia share shown against WHO's own value for the same year. */
export interface AnaemiaCheck {
  status: "agrees" | "differs" | "fallback" | "no_who_value" | "no_unicef_value" | "unavailable";
  period: string;
  value: number;
  who_value: number | null;
  observation_id: string;
}

/** The published number of people behind a share (`people` of the country summary), by the share's measure id. */
export type PeopleNumber = M1Pt & { indicator: string };
/** That number, when it is of the same period as the share shown: two periods are never set side by side as one figure. */
export const peopleAt = (people: Record<string, PeopleNumber> | undefined, measure: string, period: string): PeopleNumber | null => {
  const n = people?.[measure];
  return n && n.p === period ? n : null;
};

/** Food insecurity among adult women and adult men (FAO, FIES), one measure at its latest period. */
export interface SexValue {
  value: number | null;
  lower: number | null;
  upper: number | null;
  observation_id: string;
}
export interface FiesBySex {
  measure: string;
  period: string;
  women: { share: SexValue | null; people: SexValue | null };
  men: { share: SexValue | null; people: SexValue | null };
}
/** What the published intervals allow to say of women and men: overlapping ones establish no difference. */
export function sexGap(w: SexValue | null, m: SexValue | null): "women" | "men" | "overlap" | "unknown" {
  if (!w || !m || w.lower === null || w.upper === null || m.lower === null || m.upper === null) return "unknown";
  return w.lower > m.upper ? "women" : m.lower > w.upper ? "men" : "overlap";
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
  /** "down": a higher value is better (breastfeeding, child diets). */
  worse: "up" | "down" | null;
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
  /** Year of the national population that share is of: the analysis's own year, else the nearest year held. */
  national_population_year?: number;
  analysis_cycle?: string;
  /** People by household phase: "1".."5", "3+", "4+". */
  phases?: Partial<Record<PhaseKey, number | null>>;
  phase_share_pct?: Partial<Record<PhaseKey, number | null>>;
  /** Official area classifications: number of areas analysed in each phase ("5" = Famine). */
  areas_by_phase?: Partial<Record<"1" | "2" | "3" | "4" | "5", number>>;
  highest_area_phase?: number | null;
  famine_areas?: number;
  areas_analysed?: number;
  /** M1 validity policy: type, validity for the reference period, coverage, days since the period ended. */
  assessment_type?: AssessmentType;
  validity?: AcuteValidity;
  coverage?: AcuteCoverage;
  evidence_age_days?: number;
}

export type AssessmentType = "current_analysis" | "projection";
/** Applicability of a CH/IPC figure, decided by its reference period alone. */
export type AcuteValidity = "active" | "upcoming" | "historical" | "expired_projection";
export type AcuteCoverage = "full" | "partial" | "unknown";
export const inForce = (v: AcuteValidity | undefined) => v === "active";
/** Its period is over. An upcoming assessment is neither in force nor ended: it is never carried into the months before
 * it starts. */
export const ended = (v: AcuteValidity | undefined) => v === "historical" || v === "expired_projection";

/** The one validity policy the API applies (and serves), read by every component. */
export interface ValidityPolicy {
  version: string;
  acute: { applicability: "reference_period"; full_coverage_min_pct: number; partial_flag: string; validity: AcuteValidity[]; coverage: AcuteCoverage[] };
  measures: { applicability: "indicator_freshness"; rule: string };
}

/** Household phases, plus the two cumulative groups. Phase 5 for people is Catastrophe; for an area, Famine. */
export type PhaseKey = "1" | "2" | "3" | "4" | "5" | "3+" | "4+";
export const PHASE_KEYS: PhaseKey[] = ["1", "2", "3", "4", "5", "3+", "4+"];

export interface M1Overview {
  as_of: string;
  countries: { iso3: string; name_en: string; name_fr: string }[];
  measures: M1Measure[];
  series: Record<string, Record<string, M1Pt[]>>;
  /** `national_population` is the latest on record; each analysis is compared with its own year's. */
  acute: Record<string, { analyses: M1Analysis[]; national_population: number | null }>;
  validity_policy: ValidityPolicy;
  freshness: Record<string, Record<string, string>>;
  findings_rules: string;
  /** Latest national population of every member State (World Bank WDI), for population-weighted group estimates. */
  population?: Record<string, { v: number; y: number }>;
  /** Under-five population by year (UN WPP via UNICEF DM), persons: the weight of the modelled child-nutrition series. */
  population_under5?: Record<string, Record<string, number>>;
  /** Numbers of children affected (JME modelled), per measure and country, for the SDG 2.2 reading. */
  sdg_numbers?: Record<string, Record<string, M1Pt[]>>;
  /** The 2030 targets, defined once in the API (app/registry/nutrition_targets.py). */
  /** The Kampala CAADP targets; the baseline year is ECA's reading. Absent from an older API. */
  kampala_targets?: { version: string; target_year: number; baseline_year: number; source: string; source_url: string; targets: SdgTarget[] };
  sdg_targets?: { version: string; target_year: number; source: string; source_url: string; targets: SdgTarget[] };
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
}

export type Situation = "current" | "projected";

export const ACUTE_IDS = ["acute_fi_phase3plus_share", "acute_fi_phase3plus"];
export const isAcute = (id: string) => ACUTE_IDS.includes(id);
export const DEFAULT_MEASURE = "acute_fi_phase3plus_share";

/** Measures that belong to another module (the cost of a healthy diet: Module 3). Module 1 does not offer them, but shows one
 * that an older link asks for. */
const OTHER_MODULES = ["healthy_diet_cost_ppp"];
export const offeredInM1 = (id: string, chosen?: string | null) => !OTHER_MODULES.includes(id) || id === chosen;

/** Module 1's findings are on outcomes in people. An API older than this page still sends findings on the group median, on
 * conflict and on the cost of a diet: they are left out, and the counts follow. */
const RETIRED_CODES = ["above_median", "below_median", "change", "conflict_12m", "conflict_none", "conflict_candidate"];
export function outcomeFindings(f: M1Findings): M1Findings {
  const items = f.items.filter((i) => !RETIRED_CODES.includes(i.code));
  const n = (k: M1Finding["kind"]) => items.filter((i) => i.kind === k).length;
  return { ...f, items, counts: { concern: n("concern"), finding: n("finding"), limitation: n("limitation") } };
}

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
  /** Acute values: validity for the reference period and geographic coverage (M1 validity policy). */
  validity?: AcuteValidity;
  coverage?: AcuteCoverage;
  partial?: boolean;
  /** Acute layers: the analysis the value comes from (phases, area classifications). */
  analysis?: M1Analysis;
}

const yearOf = (iso: string) => Number(iso.slice(0, 4));

/** Coverage as the API states it; an older payload without it is read by the same rule. */
export function coverageOfAnalysis(a: M1Analysis, minPct = 80): AcuteCoverage {
  if (a.coverage) return a.coverage;
  if ((a.flags ?? []).includes("partial_area_coverage")) return "partial";
  if (a.analysed_share_of_national_pct === undefined || a.analysed_share_of_national_pct === null) return "unknown";
  return a.analysed_share_of_national_pct >= minPct ? "full" : "partial";
}

/** FEWS NET's own latest current assessment, summed up by the API (services/food_security.py, fews_net_summary). */
export interface FewsSummary {
  source: string;
  reporting_date: string;
  /** Highest phase mapped in any area: not the phase of the country. Null without a current map: the range stands alone. */
  highest_phase: number | null;
  period_start: string;
  period_end: string;
  ended: boolean;
  /** Range for the latest month estimated as current, which can differ from the map's month; no `high`: an open range. */
  people: { month: string; low: number; high: number | null } | null;
  observation_ids: string[];
}

/** What leads the acute card of the executive summary: a CH/IPC assessment in force; else FEWS NET's own assessment; else
 * the latest CH/IPC analysis, as history. `status` is that of acute_fi_situation, null when the country has no analysis. */
export type AcuteLead = "in_force" | "fews_net" | "latest" | "none";
export function acuteLead(status: "valid" | "none_valid" | null | undefined, hasAnalysis: boolean, fews: FewsSummary | null | undefined): AcuteLead {
  if (hasAnalysis && status === "valid") return "in_force";
  // an API older than the validity policy gives no status: nothing is known to have ended, so CH/IPC keeps the card
  if (fews && (!hasAnalysis || status === "none_valid")) return "fews_net";
  return hasAnalysis ? "latest" : "none";
}

/** Analyses of populations that differ by more than this are not compared (the API's COMPARABLE_POPULATION_CHANGE_PCT). */
const COMPARABLE_POPULATION_PCT = 10;

/** The CH/IPC analysis whose figure heads the acute card: the projection in force when the latest current analysis has
 * ended, else that current analysis. `previous` is the ended analysis then shown beneath it, and `change` the difference
 * in people from it, null when the two populations analysed are not alike. */
export function acuteHeadline<T extends Pick<M1Analysis, "situation" | "validity"> & { population_analysed?: number | null; phase3plus?: number | null }>(o: {
  current: T;
  valid_now?: T | null;
}): { main: T; previous: T | null; change: number | null } {
  const { current, valid_now: now } = o;
  if (!now || now.situation !== "projected" || !inForce(now.validity) || !ended(current.validity)) return { main: current, previous: null, change: null };
  const [a, b] = [now.population_analysed, current.population_analysed];
  const alike = !!a && !!b && (100 * Math.abs(a - b)) / b <= COMPARABLE_POPULATION_PCT;
  const known = typeof now.phase3plus === "number" && typeof current.phase3plus === "number";
  return { main: now, previous: current, change: alike && known ? now.phase3plus! - current.phase3plus! : null };
}

/** FEWS NET's maps with the outlines a later answer brought. An answer from another report replaces them: two reports are
 * never shown as one set. */
export function mergeFewsMaps<S extends { scenario: string; zones: unknown }>(
  have: { reporting_date: string; scenarios: S[] },
  got: { reporting_date: string; scenarios: S[] },
): { reporting_date: string; scenarios: S[] } {
  if (have.reporting_date !== got.reporting_date) return got;
  return { ...have, scenarios: have.scenarios.map((s) => (s.zones ? s : (got.scenarios.find((g) => g.scenario === s.scenario && g.zones) ?? s))) };
}

/** What Module 1 shows of FEWS NET: its current map and the ranges it gives for current months. The near and medium term are
 * in Module 7. The ranges have ended once the month of the last one is over. */
export function fewsCurrent<D extends { maps: { scenarios: { scenario: string }[] } | null; people: { month: string; scenario: string }[]; people_ended: boolean }>(d: D, today: string): D {
  const scenarios = d.maps?.scenarios.filter((s) => s.scenario === "current") ?? [];
  const people = d.people.filter((p) => p.scenario === "current");
  return { ...d, maps: d.maps && scenarios.length ? { ...d.maps, scenarios } : null, people, people_ended: people.length > 0 && people[people.length - 1].month.slice(0, 7) < today.slice(0, 7) };
}

/** The two ends of a FEWS NET range as shown: published upper ends are 4,999,999, read as 5 million. Never one number. */
export const fewsRangeEnds = (r: { low: number; high: number | null }): { low: number; high: number | null } => ({
  low: r.low,
  high: r.high === null ? null : r.high % 10 === 9 ? r.high + 1 : r.high,
});

/** The CH/IPC analysis shown for a country: the latest of the situation (in `year` when given, by start of
 * period). Partial-coverage analyses (flagged by the source, or covering under the policy's share of the national
 * population) are left out unless `withPartial`, and even then one covering the usual area is preferred. */
export function pickAnalysis(analyses: M1Analysis[], situation: Situation, year: number | null, withPartial = false): M1Analysis | null {
  const of = analyses.filter((a) => a.situation === situation && a.population_analysed && (year === null || yearOf(a.period_start) === year));
  const usual = of.filter((a) => coverageOfAnalysis(a) !== "partial");
  const pool = usual.length || !withPartial ? usual : of;
  return pool.length ? pool.reduce((a, b) => (b.period_start >= a.period_start ? b : a)) : null;
}

/** A value that may stand in a median: an acute value must have broad coverage. */
export const comparable = (c: Cell) => c.coverage === undefined || c.coverage === "full";

function acuteFields(a: M1Analysis) {
  const flags = a.flags ?? [];
  const coverage = coverageOfAnalysis(a);
  return {
    y: yearOf(a.period_start),
    p: `${a.period_start}/${a.period_end}`,
    flags,
    persons: a.phase3plus,
    analysed: a.population_analysed,
    analysedShareOfNational: a.analysed_share_of_national_pct,
    system: a.classification_system,
    validity: a.validity,
    coverage,
    partial: coverage === "partial",
  };
}

/** Usable history kept apart from applicability: how many countries have CH/IPC analyses at all, how many the default
 * map shows (current analyses of broad coverage, or partial ones too when included), and how many have an analysis
 * whose reference period covers the as-of date (in force) or is still to come. An expired assessment is never a zero. */
export interface AcuteEvidenceCounts {
  withEvidence: number;
  shown: number;
  active: number;
  upcoming: number;
  of: number;
  /** For a chosen year: countries with a current analysis that year, and those of broad coverage. */
  inYear: number;
  broadInYear: number;
}
export function acuteEvidenceCounts(ov: M1Overview, members: string[], withPartial = false, year: number | null = null): AcuteEvidenceCounts {
  const out: AcuteEvidenceCounts = { withEvidence: 0, shown: 0, active: 0, upcoming: 0, of: members.length, inYear: 0, broadInYear: 0 };
  for (const c of members) {
    const an = (ov.acute[c]?.analyses ?? []).filter((a) => a.population_analysed);
    if (!an.length) continue;
    out.withEvidence += 1;
    if (cellFor(ov, "acute_fi_phase3plus_share", c, null, "current", withPartial)) out.shown += 1;
    if (year !== null) {
      if (cellFor(ov, "acute_fi_phase3plus_share", c, year, "current", true)) out.inYear += 1;
      const broad = cellFor(ov, "acute_fi_phase3plus_share", c, year, "current", false);
      if (broad?.coverage === "full") out.broadInYear += 1;
    }
    if (an.some((a) => a.validity === "active")) out.active += 1;
    else if (an.some((a) => a.validity === "upcoming")) out.upcoming += 1;
  }
  return out;
}

/** The value shown for a country. `since` keeps the CH/IPC analyses whose reference period ended on that date or later. */
export function cellFor(ov: M1Overview, measure: string, iso3: string, year: number | null, situation: Situation, withPartial = false, since: string | null = null): Cell | null {
  if (isAcute(measure)) {
    const all = ov.acute[iso3]?.analyses ?? [];
    const a = pickAnalysis(since ? all.filter((x) => x.period_end >= since) : all, situation, year, withPartial);
    if (!a) return null;
    const v = measure === "acute_fi_phase3plus" ? a.phase3plus : a.share_phase3plus_pct;
    if (v === undefined || v === null) return null;
    return { v, ...acuteFields(a) };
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

/** The shade (1 light to 5 dark) of class `k`: dark is the worse end, so the order is reversed where higher is better. */
export const shade = (k: number, worse: "up" | "down" | null): number => (worse === "down" ? 5 - k : k + 1);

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

// ------------------------------------------------------------------ comparison between countries
/** Countries are compared on CH/IPC analyses whose reference period ended within this many months: 18, or 12 for a
 * stricter comparison. A period still running or to come is inside the window. */
export const COMPARE_WINDOWS = [18, 12] as const;
export type CompareWindow = (typeof COMPARE_WINDOWS)[number];
export const DEFAULT_WINDOW: CompareWindow = 18;
export const readWindow = (v: unknown): CompareWindow => COMPARE_WINDOWS.find((w) => String(w) === String(v)) ?? DEFAULT_WINDOW;
/** Other measures: a median counts values within this many years of the newest in the group. */
export const MEDIAN_MAX_LAG_YEARS = 5;
export const MEDIAN_MIN_COUNTRIES = 3;

/** The same day `months` months before `asOf`, or that month's last day when it is shorter. */
export function monthsBefore(asOf: string, months: number): string {
  const [y, m, d] = asOf.slice(0, 10).split("-").map(Number);
  const k = y * 12 + (m - 1) - months;
  const yy = Math.floor(k / 12), mm = k % 12;
  const last = new Date(Date.UTC(yy, mm + 1, 0)).getUTCDate();
  return `${yy}-${String(mm + 1).padStart(2, "0")}-${String(Math.min(d, last)).padStart(2, "0")}`;
}

/** Why a country is not in the comparison, or is shown but not counted in the median. */
export type LeftOutReason = "no_value" | "no_analysis" | "ended_before" | "partial" | "unknown_coverage" | "old_value";
export interface LeftOut {
  iso3: string;
  reason: LeftOutReason;
  /** In the ranking, but not in the median. */
  shown: boolean;
  /** The value shown, or the analysis left out. */
  cell: Cell | null;
}
export interface GroupComparison {
  cells: Record<string, Cell>;
  /** Null with fewer than MEDIAN_MIN_COUNTRIES comparable values. */
  median: number | null;
  n: number;
  out: LeftOut[];
}

/** The one comparison of a group on a measure: the value of each country, the median of the comparable ones, and every
 * country left out with its reason. The window applies to CH/IPC measures at their latest; with a year chosen, the values
 * are that year's. */
export function compareGroup(ov: M1Overview, measure: string, members: string[], o: { year?: number | null; situation?: Situation; withPartial?: boolean; months?: CompareWindow } = {}): GroupComparison {
  const { year = null, situation = "current", withPartial = false, months = DEFAULT_WINDOW } = o;
  const acute = isAcute(measure);
  const since = acute && year === null ? monthsBefore(ov.as_of, months) : null;
  const cells: Record<string, Cell> = {};
  const out: LeftOut[] = [];
  for (const c of members) {
    const cell = cellFor(ov, measure, c, year, situation, withPartial, since);
    if (cell) {
      cells[c] = cell;
      continue;
    }
    if (!acute) {
      out.push({ iso3: c, reason: "no_value", shown: false, cell: null });
      continue;
    }
    const partial = cellFor(ov, measure, c, year, situation, true, since);
    const any = partial ?? cellFor(ov, measure, c, year, situation, true);
    out.push({ iso3: c, reason: partial ? "partial" : any ? "ended_before" : "no_analysis", shown: false, cell: any });
  }
  const shown = Object.entries(cells);
  const newest = Math.max(...shown.map(([, c]) => c.y));
  const counted: number[] = [];
  for (const [c, cell] of shown) {
    const reason: LeftOutReason | null = !comparable(cell) ? (cell.coverage === "partial" ? "partial" : "unknown_coverage") : !acute && year === null && cell.y < newest - MEDIAN_MAX_LAG_YEARS ? "old_value" : null;
    if (reason) out.push({ iso3: c, reason, shown: true, cell });
    else counted.push(cell.v);
  }
  return { cells, median: counted.length >= MEDIAN_MIN_COUNTRIES ? median(counted) : null, n: counted.length, out };
}

/** Whether a change is a deterioration, an improvement or neither (no direction, or below `min`). */
export function tone(worse: "up" | "down" | null, delta: number | null | undefined, min = 0): "worse" | "better" | "neutral" {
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

/** Which way a small projected change goes, for its wording: never a percentage without its direction. */
export const similarKey = (pct: number): "m1.t.similarMore" | "m1.t.similarFewer" | "m1.t.similarSame" =>
  pct > 0 ? "m1.t.similarMore" : pct < 0 ? "m1.t.similarFewer" : "m1.t.similarSame";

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
  /** Include partial-coverage CH/IPC analyses in the map and comparisons (default: left out). */
  partial?: boolean;
  /** Map layer, phase and comparison year (defaults left out). */
  layer?: string | null;
  phase?: PhaseKey | null;
  cmp?: number | null;
  /** A second map layer shown beside the first (two indicators compared). */
  layer2?: string | null;
  /** Comparison window in months (CH/IPC). */
  months?: CompareWindow;
}

/** The page URL for a state, in Module 1 or in the comparison of Module 8: defaults are left out so shared links stay short. */
export function m1Href(q: M1Query, module: "M1" | "M8" = "M1"): string {
  const sp = new URLSearchParams();
  sp.set("country", q.country);
  if (q.group && q.group !== "africa") sp.set("group", q.group);
  if (q.measure !== DEFAULT_MEASURE) sp.set("measure", q.measure);
  if (q.year !== null) sp.set("year", String(q.year));
  if (q.situation !== "current") sp.set("situation", q.situation);
  if (q.partial) sp.set("partial", "1");
  if (q.layer && q.layer !== DEFAULT_LAYER) sp.set("layer", q.layer);
  if (q.phase && q.phase !== "3+") sp.set("phase", q.phase);
  if (q.cmp) sp.set("cmp", String(q.cmp));
  if (q.layer2) sp.set("layer2", q.layer2);
  if (q.months && q.months !== DEFAULT_WINDOW) sp.set("win", String(q.months));
  return `/modules/${module}?${sp.toString()}`;
}

// ------------------------------------------------------------------ map layers
/** How a map layer draws its values. */
export type LayerKind = "choropleth" | "symbols" | "phase" | "change" | "coverage";
export interface LayerDef {
  id: string;
  kind: LayerKind;
  /** The measure the layer reads (choropleth and change; acute layers read the analyses). */
  measure?: string;
  /** Acute layers: which household phase (or group) the layer shows. */
  phased?: boolean;
  group: "acute" | "food_access" | "nutrition" | "diet_cost" | "context";
}

// The acute layers in their order of authority: official subnational phases would come first, but the sources
// publish no area boundaries, so the national share in Phase 3+ is the default; the people affected as graduated
// symbols; the most severe area phase only as context, with a permanent warning (it is not the country's phase).
export const LAYERS: LayerDef[] = [
  { id: "acute_share", kind: "choropleth", phased: true, group: "acute" },
  { id: "acute_people", kind: "symbols", phased: true, group: "acute" },
  { id: "ch_area_phase", kind: "phase", group: "acute" },
  { id: "undernourishment_prevalence", kind: "choropleth", measure: "undernourishment_prevalence", group: "food_access" },
  { id: "fies_moderate_severe_prevalence", kind: "choropleth", measure: "fies_moderate_severe_prevalence", group: "food_access" },
  { id: "fies_severe_prevalence", kind: "choropleth", measure: "fies_severe_prevalence", group: "food_access" },
  { id: "stunting_prevalence_modelled", kind: "choropleth", measure: "stunting_prevalence_modelled", group: "nutrition" },
  { id: "wasting_prevalence", kind: "choropleth", measure: "wasting_prevalence", group: "nutrition" },
  { id: "anaemia_women_prevalence", kind: "choropleth", measure: "anaemia_women_prevalence", group: "nutrition" },
  { id: "exclusive_breastfeeding_rate", kind: "choropleth", measure: "exclusive_breastfeeding_rate", group: "nutrition" },
  { id: "minimum_dietary_diversity_children", kind: "choropleth", measure: "minimum_dietary_diversity_children", group: "nutrition" },
  { id: "minimum_acceptable_diet_children", kind: "choropleth", measure: "minimum_acceptable_diet_children", group: "nutrition" },
  { id: "low_birthweight_prevalence", kind: "choropleth", measure: "low_birthweight_prevalence", group: "nutrition" },
  { id: "adult_obesity_prevalence", kind: "choropleth", measure: "adult_obesity_prevalence", group: "nutrition" },
  { id: "healthy_diet_unaffordable_pct", kind: "choropleth", measure: "healthy_diet_unaffordable_pct", group: "diet_cost" },
  { id: "healthy_diet_cost_ppp", kind: "choropleth", measure: "healthy_diet_cost_ppp", group: "diet_cost" },
  { id: "change", kind: "change", group: "context" },
  { id: "coverage", kind: "coverage", group: "context" },
];
export const DEFAULT_LAYER = "acute_share";

/** Map classes for the share of the population analysed in a phase (Hub bands; 3+ uses the measure's own). */
export const PHASE_SHARE_BREAKS: Record<PhaseKey, number[]> = {
  "1": [20, 40, 60, 80],
  "2": [10, 20, 30, 40],
  "3": [5, 10, 20, 30],
  "4": [1, 2, 5, 10],
  "5": [0.1, 0.5, 1, 2],
  "3+": [5, 10, 20, 30],
  "4+": [1, 2, 5, 10],
};

/** The acute value of one analysis for a phase: people, or the share of the population analysed. */
export function phaseValue(a: M1Analysis, phase: PhaseKey, what: "people" | "share"): number | null {
  if (what === "people") {
    if (phase === "3+") return a.phase3plus ?? a.phases?.["3+"] ?? null;
    return a.phases?.[phase] ?? null;
  }
  if (phase === "3+") return a.share_phase3plus_pct ?? a.phase_share_pct?.["3+"] ?? null;
  return a.phase_share_pct?.[phase] ?? null;
}

/** The analysis-based cell of an acute layer (people or share in a phase; the most severe area phase). */
export function acuteCell(ov: M1Overview, iso3: string, year: number | null, situation: Situation, value: (a: M1Analysis) => number | null | undefined, withPartial = false): Cell | null {
  const a = pickAnalysis(ov.acute[iso3]?.analyses ?? [], situation, year, withPartial);
  if (!a) return null;
  const v = value(a);
  if (v === undefined || v === null) return null;
  return { v, ...acuteFields(a), analysis: a };
}

/** Diverging class 0-4 of a change: clear fall, fall, little change, rise, clear rise (thresholds `[small, large]`). */
export function divergingIndex(d: number, [small, large]: [number, number]): number {
  if (d <= -large) return 0;
  if (d <= -small) return 1;
  if (d < small) return 2;
  if (d < large) return 3;
  return 4;
}

/** Thresholds of "little change" and "clear change" for a measure's unit. */
export function changeThresholds(unit: string): [number, number] {
  if (unit === "persons") return [10, 50]; // % change in people
  if (unit.startsWith("PPP$")) return [0.1, 0.5];
  return [1, 5]; // percentage points
}

/** Change of a value between two cells: points (or PPP$) for rates and costs, per cent for numbers of people. */
export function changeOf(unit: string, now: Cell | null, then: Cell | null): number | null {
  if (!now || !then) return null;
  if (unit === "persons") return then.v ? (100 * (now.v - then.v)) / then.v : null;
  return now.v - then.v;
}

export type CoverageClass = "in_force" | "upcoming" | "historical" | "partial" | "projected_only";
/** Assessment coverage of a country by the validity policy: is an assessment of the usual area in force (its
 * reference period running or to come), has the latest one ended, or do analyses cover only part of the country? */
export function coverageOf(ov: M1Overview, iso3: string, year: number | null): { cls: CoverageClass; analysis: M1Analysis } | null {
  const all = (ov.acute[iso3]?.analyses ?? []).filter((a) => a.population_analysed && (year === null || yearOf(a.period_start) === year));
  const usual = all.filter((a) => coverageOfAnalysis(a) !== "partial");
  const cur = pickAnalysis(all, "current", null, true);
  if (!cur) {
    const proj = pickAnalysis(all, "projected", null, true);
    return proj ? { cls: "projected_only", analysis: proj } : null;
  }
  if (!usual.some((a) => a.situation === "current")) return { cls: "partial", analysis: cur };
  const live = usual.filter((a) => inForce(a.validity)).sort((a, b) => (a.situation === b.situation ? 0 : a.situation === "current" ? -1 : 1));
  if (live.length) return { cls: "in_force", analysis: live[0] };
  const ahead = usual.filter((a) => a.validity === "upcoming").sort((a, b) => a.period_start.localeCompare(b.period_start));
  if (ahead.length) return { cls: "upcoming", analysis: ahead[0] };
  return { cls: "historical", analysis: pickAnalysis(usual, "current", null) ?? cur };
}
export const COVERAGE_CLASSES: CoverageClass[] = ["in_force", "upcoming", "historical", "partial", "projected_only"];

// ------------------------------------------------------------------ change: direction and significance
/** Whether a change between two estimates is beyond their published uncertainty. Kept apart from the direction:
 * "significant" when the two intervals do not overlap (a conservative test), "within_uncertainty" when they do,
 * "not_tested" when either estimate has no interval (most FAO and survey figures). */
export type Significance = "significant" | "within_uncertainty" | "not_tested";
export function changeSignificance(then: M1Pt | null | undefined, now: M1Pt | null | undefined): Significance {
  if (!then || !now) return "not_tested";
  const ok = (p: M1Pt) => typeof p.lo === "number" && typeof p.hi === "number";
  if (!ok(then) || !ok(now)) return "not_tested";
  return now.lo! > then.hi! || now.hi! < then.lo! ? "significant" : "within_uncertainty";
}

// ------------------------------------------------------------------ population-weighted group estimates
/** The population a measure is a share of, so a group estimate weighted by it is valid:
 * - "total": shares of the whole population, weighted by the latest national population (WDI);
 * - "under5": the modelled child-nutrition series (one estimate per country and year), weighted by the under-five
 *   population of the same year (UN WPP via UNICEF DM).
 * Not weighted: survey child nutrition (surveys fall in different years by country, so each year would be a
 * different set of countries), CH/IPC (periods and areas differ by country), a cost in PPP dollars (not a share). */
export const WEIGHT_BASE: Record<string, "total" | "under5"> = {
  undernourishment_prevalence: "total",
  fies_moderate_severe_prevalence: "total",
  fies_severe_prevalence: "total",
  healthy_diet_unaffordable_pct: "total",
  stunting_prevalence_modelled: "under5",
  overweight_prevalence_modelled: "under5",
};
export const WEIGHTABLE = Object.keys(WEIGHT_BASE);
/** A group estimate is computed only when the countries with a value hold at least this share of its population. */
export const GROUP_COVERAGE_MIN_PCT = 80;
/** A year with no under-five population yet (UNICEF DM ends before the modelled series) is weighted by the latest
 * earlier year, at most this many years back; the estimate names the weight year. */
export const UNDER5_WEIGHT_MAX_LAG = 2;

export interface GroupEstimate {
  y: number;
  v: number;
  /** Share of the group's population held by the countries with a value that year. */
  coveragePct: number;
  n: number;
  of: number;
  /** Under-five weights only: the year of the weights when earlier than `y` (the latest population available). */
  weightYear?: number;
}

/** The under-five population of a country for year `y`, or of the latest earlier year within UNDER5_WEIGHT_MAX_LAG. */
export function under5Weight(ov: M1Overview, iso3: string, y: number): { w: number; y: number } | null {
  const by = ov.population_under5?.[iso3];
  if (!by) return null;
  for (let k = 0; k <= UNDER5_WEIGHT_MAX_LAG; k++) {
    const w = by[String(y - k)];
    if (typeof w === "number" && w > 0) return { w, y: y - k };
  }
  return null;
}

/** Population-weighted estimate of a measure for a group, per year shown, where the countries with a value hold at
 * least GROUP_COVERAGE_MIN_PCT of the group's population (that year's, for under-five weights); other years are
 * returned in `skipped`. */
export function groupEstimates(ov: M1Overview, measure: string, members: string[]): { points: GroupEstimate[]; skipped: GroupEstimate[] } {
  const base = WEIGHT_BASE[measure];
  if (!base) return { points: [], skipped: [] };
  const pop = ov.population ?? {};
  const weight = (c: string, y: number): { w: number; y: number } | null =>
    base === "under5" ? under5Weight(ov, c, y) : pop[c] ? { w: pop[c].v, y } : null;
  const byYear = new Map<number, { c: string; v: number }[]>();
  for (const c of members) for (const p of ov.series[measure]?.[c] ?? []) {
    const row = byYear.get(p.y) ?? [];
    row.push({ c, v: p.v });
    byYear.set(p.y, row);
  }
  const points: GroupEstimate[] = [], skipped: GroupEstimate[] = [];
  for (const [y, rows] of [...byYear.entries()].sort((a, b) => a[0] - b[0])) {
    // the group's population that year: every member with a weight, valued or not
    const total = members.reduce((s, c) => s + (weight(c, y)?.w ?? 0), 0);
    let w = 0, sum = 0, n = 0, wy = y;
    for (const r of rows) {
      const k = weight(r.c, y);
      if (!k) continue;
      w += k.w;
      sum += r.v * k.w;
      n += 1;
      wy = Math.min(wy, k.y);
    }
    if (total <= 0 || w <= 0) continue;
    const est: GroupEstimate = { y, v: sum / w, coveragePct: (100 * w) / total, n, of: members.length };
    if (wy < y) est.weightYear = wy;
    (est.coveragePct >= GROUP_COVERAGE_MIN_PCT ? points : skipped).push(est);
  }
  return { points, skipped };
}

// ------------------------------------------------------------------ SDG progress
/** One target of `M1Overview.sdg_targets`: the global nutrition targets for 2030 as WHO adopted them (WHA78, 2025; 2012 baseline): a 40% reduction in the
 * *number* of stunted children under five, read against the JME modelled numbers; wasting and overweight below 5%.
 * Undernourishment is read against FAO's "<2.5" floor. The straight-line path to the target is a Hub method. */
export interface SdgTarget {
  measure: string;
  /** The SDG indicator; null for a WHO target outside the SDGs, absent for a Kampala target. */
  sdg?: string | null;
  /** "absolute": reach `value` by 2030; "relative": reach `value` x the baseline-year value. */
  kind: "absolute" | "relative";
  value: number;
  baselineYear: number;
  /** "number": a count of children, from `sdg_numbers`; otherwise a prevalence (%) from `series`. */
  unit?: "pct" | "number";
  /** "lt": the value must be strictly below the target ("below 5%": 5% itself does not meet it); "le": at or below
   * (reaching the reduced number meets it); "ge": at least the target (a higher value is better). */
  cmp: "lt" | "le" | "ge";
  /** The year to reach it; 2030 when absent. */
  targetYear?: number;
  /** Only a value of the baseline year itself is a baseline. */
  exactBaseline?: boolean;
  /** Read on survey estimates: a survey past the indicator's age limit gives no status. */
  survey?: boolean;
  /** A count target: the prevalence series of the same SDG indicator, shown beside it. */
  prevalence_measure?: string;
}
export const SDG_YEAR = 2030;
/** One country's series for a target: numbers of children, or the prevalence. */
export function sdgSeries(ov: M1Overview, tg: SdgTarget, iso3: string): M1Pt[] {
  return (tg.unit === "number" ? ov.sdg_numbers?.[tg.measure]?.[iso3] : ov.series[tg.measure]?.[iso3]) ?? [];
}
/** The targets with data for at least one country (a country without data for one reads "insufficient data"). */
export function activeSdgTargets(ov: M1Overview, has: (tg: SdgTarget) => boolean = () => false): SdgTarget[] {
  return (ov.sdg_targets?.targets ?? []).filter((tg) => has(tg) || Object.keys((tg.unit === "number" ? ov.sdg_numbers?.[tg.measure] : ov.series[tg.measure]) ?? {}).length > 0);
}
/** "met_worsening": the target is met, but the value is worse than the baseline by WORSENING_MIN or more. "too_early": no value
 * after the baseline year exists yet, so there is no path to read (an absolute target already met reads "achieved"). */
export type SdgStatus = "achieved" | "met_worsening" | "on_track" | "off_track" | "too_early" | "insufficient";
/** Percentage points from which a met target reads as worsening. */
export const WORSENING_MIN = 0.5;
export interface SdgReading {
  status: SdgStatus;
  baseline: M1Pt | null;
  latest: M1Pt | null;
  target: number | null;
  /** The value the straight-line path from the baseline to the target gives for the latest year. */
  pathAtLatest: number | null;
  /** The latest value's published interval contains the target: the point estimate alone decides the status. */
  intervalCrosses: boolean;
  /** Why no status is given although values exist: a survey past its age limit, or any value past its expiry. */
  outdated: "survey" | "expired" | null;
}
/** Reads a series against a target: the baseline is the first point at or after the target's baseline year, or that year's
 * own point where the target asks for it (`exactBaseline`);
 * the required path (a Hub method) is a straight line from it to the target in the target year; "achieved" when the latest
 * value meets the target ("below" is strict); "on track" when it is at or beyond the path for its year. `validity` is the
 * series' freshness for the country: a survey past its age limit, or an expired value, gives no status. One estimate shows
 * where the latest year stands, not that a level is kept. */
export function sdgReading(pts: M1Pt[], tg: SdgTarget, validity?: string): SdgReading {
  const end = tg.targetYear ?? SDG_YEAR;
  const up = tg.cmp === "ge"; // a higher value is better
  const baseline = (tg.exactBaseline ? pts.find((p) => p.y === tg.baselineYear) : pts.find((p) => p.y >= tg.baselineYear)) ?? null;
  const latest = pts.at(-1) ?? null;
  const target = tg.kind === "absolute" ? tg.value : baseline ? baseline.v * tg.value : null;
  const none = (status: SdgStatus, outdated: SdgReading["outdated"] = null): SdgReading => ({ status, baseline, latest, target, pathAtLatest: null, intervalCrosses: false, outdated });
  if (!latest) return none("insufficient");
  if (validity === "expired" || (tg.survey && validity === "stale")) return none("insufficient", tg.survey ? "survey" : "expired");
  const meets = (x: number) => (up ? x >= target! : tg.cmp === "lt" ? x < target! : x <= target!);
  const met = target !== null && (!!latest.f?.includes("below_threshold") || meets(latest.v));
  const intervalCrosses = target !== null && latest.lo !== undefined && latest.hi !== undefined && latest.lo < target && latest.hi >= target;
  if (!baseline || latest.y <= baseline.y) {
    if (!tg.exactBaseline) return none("insufficient");
    if (tg.kind === "absolute" && met) return { ...none("achieved"), intervalCrosses };
    return none(latest.y <= tg.baselineYear ? "too_early" : "insufficient");
  }
  const pathAtLatest = baseline.v + ((target! - baseline.v) * (latest.y - baseline.y)) / (end - baseline.y);
  // rounded: 3.0 - 2.5 must count as 0.5
  const worse = tg.unit !== "number" && Math.round(100 * (up ? baseline.v - latest.v : latest.v - baseline.v)) / 100 >= WORSENING_MIN;
  const status: SdgStatus = met ? (worse ? "met_worsening" : "achieved") : (up ? latest.v >= pathAtLatest : latest.v <= pathAtLatest) ? "on_track" : "off_track";
  return { status, baseline, latest, target, pathAtLatest, intervalCrosses, outdated: null };
}

// ------------------------------------------------------------------ acute: reference period status
/** Days from `asOf` to the end of an analysis's reference period (negative once it has ended), and to its start. */
export function periodDays(a: { period_start: string; period_end: string }, asOf: string): { toEnd: number; toStart: number } {
  const d = (s: string) => Date.UTC(Number(s.slice(0, 4)), Number(s.slice(5, 7)) - 1, Number(s.slice(8, 10)));
  const day = 86_400_000;
  return { toEnd: Math.round((d(a.period_end) - d(asOf)) / day), toStart: Math.round((d(a.period_start) - d(asOf)) / day) };
}

/** Coverage as written in the exports: the API's code "full" means broad coverage (80% or more), not the whole country. */
export const coverageCode = (c: string | null | undefined): string => (c === "full" ? "broad" : (c ?? ""));

/** The bounding box of a set of SVG paths made of absolute x,y pairs (the map's own paths), padded. */
export function boundsOf(ds: string[], pad = 0.06): [number, number, number, number] {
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
