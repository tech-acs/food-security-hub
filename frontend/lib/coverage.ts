// Coverage slicing for the overview: one definition used by the table, the map, the country lists and the CSV
// export, so they can never disagree. Pure functions (no React, no fetch) so they can be unit-tested.
import type { AvailabilityMatrix, Freshness, MatrixCell, MissingCategory } from "./types";

export const GEO_AFRICA = "AFRICA";

export interface CoverageFilter {
  /** "AFRICA", an ISO3 code, an ECA grouping "grp:<id>", or (older links) "rec:<CODE>". */
  geo: string;
  module: string | null;
  indicator: string | null;
  /** Only count a country as "with data" when its latest reference period ends in or after this year. */
  since: number | null;
}

export interface CountryCell {
  iso3: string;
  name: string;
  freshness: Freshness;
  first: string | null;
  last: string | null;
  n: number;
  flags: string[];
}

export interface MissingCell {
  iso3: string;
  name: string;
  /** Why it is missing: a source category, or "before_period" when data exists but ends before `since`. */
  reason: MissingCategory | "before_period";
  last: string | null;
}

export interface CoverageRow {
  id: string;
  name: string;
  module_id: string;
  withData: CountryCell[];
  missing: MissingCell[];
  total: number;
  latest: string | null;
  freshness: Record<Freshness, number>;
}

export type SortKey = "missing" | "name" | "latest" | "with";

export function parseFilter(
  sp: Record<string, string | string[] | undefined>,
  known: { iso3: Set<string>; recs: Set<string>; modules: Set<string>; indicators: Set<string>; groups?: Set<string> },
): CoverageFilter {
  const s = (v: unknown) => (typeof v === "string" ? v.trim() : "");
  const geoRaw = s(sp.geo).toUpperCase();
  const groupOf = (raw: string) => {
    const id = raw.toLowerCase().replace(/-/g, "_");
    return known.groups?.has(id) ? `grp:${id}` : null;
  };
  const geo =
    geoRaw === GEO_AFRICA || !geoRaw
      ? GEO_AFRICA
      : known.iso3.has(geoRaw)
        ? geoRaw
        : geoRaw.startsWith("GRP:")
          ? groupOf(geoRaw.slice(4)) ?? GEO_AFRICA
          : geoRaw.startsWith("REC:")
            ? groupOf(geoRaw.slice(4)) ?? (known.recs.has(geoRaw.slice(4)) ? `rec:${geoRaw.slice(4)}` : GEO_AFRICA)
            : GEO_AFRICA;
  const mod = s(sp.module).toUpperCase();
  const ind = s(sp.indicator);
  const sinceN = Number.parseInt(s(sp.since), 10);
  return {
    geo,
    module: known.modules.has(mod) ? mod : null,
    indicator: known.indicators.has(ind) ? ind : null,
    since: Number.isFinite(sinceN) && sinceN >= 1900 && sinceN <= 2100 ? sinceN : null,
  };
}

/** True for a filter on a set of countries (an ECA grouping or a REC) rather than Africa or one country. */
export const isGroupGeo = (geo: string) => geo.startsWith("grp:") || geo.startsWith("rec:");

/** Countries in scope for a geography filter. `groupMembers` is keyed by grouping id and by REC code. */
export function geoCountries(m: AvailabilityMatrix, geo: string, groupMembers: Record<string, string[]>): string[] {
  if (geo === GEO_AFRICA) return m.countries.map((c) => c.iso3);
  if (isGroupGeo(geo)) return (groupMembers[geo.slice(4)] ?? []).filter((iso) => m.countries.some((c) => c.iso3 === iso));
  return m.countries.some((c) => c.iso3 === geo) ? [geo] : [];
}

export function sliceCoverage(m: AvailabilityMatrix, f: CoverageFilter, recMembers: Record<string, string[]>, names: Record<string, string>): CoverageRow[] {
  const scope = new Set(geoCountries(m, f.geo, recMembers));
  const sinceDate = f.since ? `${f.since}-01-01` : null;
  const inds = m.indicators.filter((i) => (!f.module || i.module_id === f.module) && (!f.indicator || i.id === f.indicator));
  const byKey = new Map<string, MatrixCell>(m.cells.map((c) => [`${c.iso3}|${c.indicator_id}`, c]));
  return inds.map((ind) => {
    const withData: CountryCell[] = [];
    const missing: MissingCell[] = [];
    const freshness: Record<Freshness, number> = { current: 0, stale: 0, expired: 0, unknown: 0, projection: 0, future_dated: 0 };
    for (const c of m.countries) {
      if (!scope.has(c.iso3)) continue;
      const cell = byKey.get(`${c.iso3}|${ind.id}`);
      const name = names[c.iso3] ?? c.name_en;
      if (cell && cell.availability === "available") {
        // A period filter is applied to the latest reference date: older data is reported, not hidden.
        if (sinceDate && (!cell.last || cell.last < sinceDate)) {
          missing.push({ iso3: c.iso3, name, reason: "before_period", last: cell.last });
          continue;
        }
        withData.push({ iso3: c.iso3, name, freshness: cell.freshness, first: cell.first ?? null, last: cell.last, n: cell.n, flags: cell.flags ?? [] });
        freshness[cell.freshness] = (freshness[cell.freshness] ?? 0) + 1;
      } else {
        missing.push({ iso3: c.iso3, name, reason: cell?.missing_category ?? "no_source", last: null });
      }
    }
    const latest = withData.map((w) => w.last).filter((x): x is string => !!x).sort().at(-1) ?? null;
    return { id: ind.id, name: ind.name, module_id: ind.module_id, withData, missing, total: scope.size, latest, freshness };
  });
}

export function sortRows(rows: CoverageRow[], key: SortKey, locale: string): CoverageRow[] {
  const out = [...rows];
  const byName = (a: CoverageRow, b: CoverageRow) => a.name.localeCompare(b.name, locale);
  if (key === "name") return out.sort(byName);
  if (key === "latest") return out.sort((a, b) => (b.latest ?? "").localeCompare(a.latest ?? "") || byName(a, b));
  if (key === "with") return out.sort((a, b) => b.withData.length - a.withData.length || byName(a, b));
  return out.sort((a, b) => b.missing.length - a.missing.length || byName(a, b));
}

/** CSV of the selected slice: one row per indicator x country in scope, with dates and status definitions. */
export function coverageCsv(rows: CoverageRow[], f: CoverageFilter, generatedAt: string, definitions: Record<string, string> = {}): string {
  const esc = (v: string | number | null | undefined) => {
    const s = v === null || v === undefined ? "" : String(v);
    return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const lines: string[] = [];
  lines.push(`# ECA Food Security Hub coverage export, generated ${generatedAt}`);
  lines.push(`# Filter: geography=${f.geo}; module=${f.module ?? "all"}; indicator=${f.indicator ?? "all"}; latest period from=${f.since ?? "any"}`);
  lines.push("# status=available: at least one record holding a value (reported zeros count; placeholders do not).");
  for (const [k, v] of Object.entries(definitions)) lines.push(`# ${k}: ${v.replace(/\s+/g, " ")}`);
  lines.push(["indicator_id", "indicator_name", "module_id", "iso3", "country", "status", "freshness_or_reason", "first_period", "latest_period", "records", "quality_flags"].join(","));
  for (const r of rows) {
    for (const w of r.withData) {
      lines.push([r.id, r.name, r.module_id, w.iso3, w.name, "available", w.freshness, w.first, w.last, w.n, w.flags.join(" ")].map(esc).join(","));
    }
    for (const m of r.missing) {
      lines.push([r.id, r.name, r.module_id, m.iso3, m.name, "missing", m.reason, "", m.last ?? "", 0, ""].map(esc).join(","));
    }
  }
  return lines.join("\r\n") + "\r\n";
}

/** Query string for an overview state (only non-default values), used by links, reset and copy-link. */
export function overviewQuery(f: Partial<CoverageFilter> & { sort?: SortKey | null; view?: string | null }): string {
  const p = new URLSearchParams();
  if (f.geo && f.geo !== GEO_AFRICA) p.set("geo", f.geo);
  if (f.module) p.set("module", f.module);
  if (f.indicator) p.set("indicator", f.indicator);
  if (f.since) p.set("since", String(f.since));
  if (f.sort && f.sort !== "missing") p.set("sort", f.sort);
  if (f.view && f.view !== "table") p.set("view", f.view);
  const s = p.toString();
  return s ? `?${s}` : "";
}
