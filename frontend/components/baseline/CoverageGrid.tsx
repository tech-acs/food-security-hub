import Link from "next/link";
import { fmtInt } from "@/lib/format";
import type { Locale, MessageKey, Translator } from "@/lib/i18n";
import type { AvailabilityMatrix } from "@/lib/types";
import { CoverageGridView } from "./CoverageGridView";

type Cell = AvailabilityMatrix["cells"][number];
export type CellState = "current" | "stale" | "expired" | "unknown" | "missing" | "restricted";

export const CELL_STATES: { state: CellState; glyph: string; key: MessageKey }[] = [
  { state: "current", glyph: "✓", key: "cov.current" },
  { state: "stale", glyph: "!", key: "cov.stale" },
  { state: "expired", glyph: "▲", key: "cov.expired" },
  { state: "unknown", glyph: "◐", key: "cov.unknown" },
  { state: "restricted", glyph: "✕", key: "cov.restricted" },
  { state: "missing", glyph: "○", key: "cov.missing" },
];

export function cellState(c: Cell | undefined): CellState {
  if (!c || c.availability === "missing" || c.availability === "not_applicable") return "missing";
  if (c.availability === "restricted") return "restricted";
  if (c.freshness === "current" || c.freshness === "stale" || c.freshness === "expired") return c.freshness;
  return "unknown";
}

export function countsFor(m: AvailabilityMatrix, indicatorId: string): Record<CellState, number> {
  const out: Record<CellState, number> = { current: 0, stale: 0, expired: 0, unknown: 0, restricted: 0, missing: 0 };
  const byCountry = new Map(m.cells.filter((c) => c.indicator_id === indicatorId).map((c) => [c.iso3, c]));
  for (const country of m.countries) out[cellState(byCountry.get(country.iso3))] += 1;
  return out;
}

export function CoverageLegend({ t }: { t: Translator }) {
  return (
    <ul className="cov-legend small" aria-label={t("cov.legend")}>
      {CELL_STATES.map((s) => (
        <li key={s.state}>
          <span className={`cov-cell cov-cell--${s.state}`} aria-hidden="true">
            {s.glyph}
          </span>{" "}
          {t(s.key)}
        </li>
      ))}
    </ul>
  );
}

/**
 * Countries × indicators grid. Glyph shape carries the state (never colour alone); a list view is the table
 * alternative. Rendered by a client component from a compact state string to keep the page light.
 */
export function CoverageGrid({ m, names, locale, t, labelledBy }: { m: AvailabilityMatrix; names: Record<string, string>; locale: Locale; t: Translator; labelledBy: string }) {
  const idx = new Map(m.cells.map((c) => [`${c.iso3}|${c.indicator_id}`, c]));
  const code = Object.fromEntries(CELL_STATES.map((s, i) => [s.state, String(i)])) as Record<CellState, string>;
  const rows = m.countries.map((c) => m.indicators.map((i) => code[cellState(idx.get(`${c.iso3}|${i.id}`))]).join(""));
  const counts = m.indicators.map((i) => countsFor(m, i.id));
  const footer = CELL_STATES.map((s, k) => ({ k, counts: counts.map((c) => c[s.state]) })).filter((r) => r.counts.some((n) => n > 0));
  return (
    <CoverageGridView
      labelledBy={labelledBy}
      countryHeader={t("common.country")}
      countries={m.countries.map((c) => [c.iso3, names[c.iso3] ?? c.name_en])}
      indicators={m.indicators.map((i) => [i.id, i.name])}
      rows={rows}
      labels={CELL_STATES.map((s) => t(s.key))}
      footer={footer.map((f) => ({ k: f.k, counts: f.counts.map((n) => fmtInt(n, locale)) }))}
    />
  );
}

/** Table alternative: one row per indicator with counts and the countries missing it. */
export function CoverageList({ m, names, locale, t, labelledBy }: { m: AvailabilityMatrix; names: Record<string, string>; locale: Locale; t: Translator; labelledBy: string }) {
  const states = CELL_STATES.filter((s) => m.indicators.some((i) => countsFor(m, i.id)[s.state] > 0));
  return (
    <div className="table-wrap" tabIndex={0} role="region" aria-labelledby={labelledBy}>
      <table className="data" aria-labelledby={labelledBy}>
        <thead>
          <tr>
            <th scope="col">{t("common.indicator")}</th>
            <th scope="col">{t("common.module")}</th>
            {states.map((s) => (
              <th key={s.state} scope="col" className="num">
                <span aria-hidden="true">{s.glyph} </span>
                {t(s.key)}
              </th>
            ))}
            <th scope="col">{t("cov.missingIn")}</th>
          </tr>
        </thead>
        <tbody>
          {m.indicators.map((i) => {
            const k = countsFor(m, i.id);
            const byCountry = new Map(m.cells.filter((c) => c.indicator_id === i.id).map((c) => [c.iso3, c]));
            const missing = m.countries.filter((c) => cellState(byCountry.get(c.iso3)) === "missing");
            return (
              <tr key={i.id}>
                <th scope="row">
                  {i.name}
                  <br />
                  <code className="muted">{i.id}</code>
                </th>
                <td>
                  <Link href={`/modules/${i.module_id}`}>{i.module_id}</Link>
                </td>
                {states.map((s) => (
                  <td key={s.state} className="num">
                    {fmtInt(k[s.state], locale)}
                  </td>
                ))}
                <td className="small">
                  {missing.length === 0
                    ? t("common.none")
                    : missing.map((c, n) => (
                        <span key={c.iso3}>
                          {n ? ", " : ""}
                          <Link href={`/countries/${c.iso3}`} title={names[c.iso3] ?? c.name_en}>
                            {c.iso3}
                          </Link>
                        </span>
                      ))}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
