import type { Locale, MessageKey } from "./i18n";
import { fmtMonth, fmtNumber } from "./format";
import type { MapLayer, MapLayerValue } from "./types";

export type LayerId = "coverage" | MapLayer["id"];

export const LAYER_LABEL: Record<LayerId, MessageKey> = {
  coverage: "lx.coverage",
  stunting: "lx.stunting",
  poverty: "lx.poverty",
  phase3: "lx.phase3",
  social_assistance: "lx.social_assistance",
};

/** Coverage is the Hub's own measure (share of indicators with any value), on fixed 20-point bands. */
export const COVERAGE_BREAKS = [20, 40, 60, 80];

/** Class 0-4 for a value on fixed breaks (value below breaks[0] -> 0). */
export function classOf(value: number, breaks: number[]): number {
  let k = 0;
  while (k < breaks.length && value >= breaks[k]) k += 1;
  return k;
}

export function bandLabels(breaks: number[], locale: Locale): string[] {
  const f = (v: number) => fmtNumber(v, locale, 1);
  const labels = [`< ${f(breaks[0])}`, ...breaks.slice(0, -1).map((b, i) => `${f(b)}–${f(breaks[i + 1])}`), `≥ ${f(breaks.at(-1)!)}`];
  // Marks (U+2066, U+2069) that keep "10–50" and "< 10" in this order inside a right-to-left page.
  return locale === "ar" ? labels.map((l) => `\u2066${l}\u2069`) : labels;
}

/** Period label: a calendar year as the year, a shorter span as "Sep 2025 – Dec 2025". */
export function periodLabel(v: Pick<MapLayerValue, "period_start" | "period_end">, locale: Locale): string {
  const s = v.period_start, e = v.period_end;
  if (s.slice(5) === "01-01" && e.slice(5) === "12-31" && s.slice(0, 4) === e.slice(0, 4)) return s.slice(0, 4);
  const a = fmtMonth(s, locale), b = fmtMonth(e, locale);
  return a === b ? a : `${a} – ${b}`;
}
