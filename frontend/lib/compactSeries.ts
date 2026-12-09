import type { Series } from "./types";

/**
 * Compact wire form of a series for the client chart (page weight): one tuple per point
 * [period_start, value, original_value ("=" when equal to value), flags, original_unit (only when it differs), evidence_type (only when it differs)].
 * Observation ids are not needed by the chart; the data table links each point to its evidence record.
 */
export type CompactPoint = [string, number, number | null | "=", string[], (string | null)?, string?];
export interface CompactSeries {
  price_type: string;
  currency: string;
  unit: string;
  original_unit: string | null;
  evidence_type: string;
  p: CompactPoint[];
}

/** Server-side: shrink a series before passing it to the client chart. */
export function toCompactSeries(s: Series): CompactSeries {
  const ou = s.points[0]?.original_unit ?? null;
  const ev = s.points[0]?.evidence_type ?? "";
  return {
    price_type: s.price_type,
    currency: s.currency,
    unit: s.unit,
    original_unit: ou,
    evidence_type: ev,
    p: s.points.map((pt) => {
      const tuple: CompactPoint = [pt.period_start, pt.value, pt.original_value === pt.value ? "=" : pt.original_value, pt.flags];
      if (pt.original_unit !== ou || pt.evidence_type !== ev) {
        tuple.push(pt.original_unit);
        if (pt.evidence_type !== ev) tuple.push(pt.evidence_type);
      }
      return tuple;
    }),
  };
}

