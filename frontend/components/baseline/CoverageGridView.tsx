"use client";

import Link from "next/link";

// Same order as CELL_STATES in CoverageGrid.tsx: current, stale, expired, unknown, restricted, missing.
const GLYPHS = ["✓", "!", "▲", "◐", "✕", "○"];
const CLASSES = ["current", "stale", "expired", "unknown", "restricted", "missing"];

/** Presentational grid: one digit per cell in `rows` indexes GLYPHS/labels. */
export function CoverageGridView({
  labelledBy,
  countryHeader,
  countries,
  indicators,
  rows,
  labels,
  footer,
}: {
  labelledBy: string;
  countryHeader: string;
  countries: [string, string][];
  indicators: [string, string][];
  rows: string[];
  labels: string[];
  footer: { k: number; counts: string[] }[];
}) {
  return (
    <div className="table-wrap cov-wrap" tabIndex={0} role="region" aria-labelledby={labelledBy}>
      <table className="data cov-grid">
        <thead>
          <tr>
            <th scope="col" className="cov-grid__corner">
              {countryHeader}
            </th>
            {indicators.map(([id, name]) => (
              <th key={id} scope="col" className="cov-grid__ind">
                <span className="cov-grid__vert" title={id}>
                  {name}
                </span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {countries.map(([iso3, name], r) => (
            <tr key={iso3}>
              <th scope="row" className="cov-grid__country">
                <Link href={`/countries/${iso3}`}>{name}</Link>
              </th>
              {Array.from(rows[r]).map((d, j) => {
                const k = Number(d);
                return (
                  <td key={j} className={`cov-cell cov-cell--${CLASSES[k]}`}>
                    <i aria-hidden="true">{GLYPHS[k]}</i>
                    <span className="visually-hidden">{labels[k]}</span>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
        <tfoot>
          {footer.map((f) => (
            <tr key={f.k}>
              <th scope="row" className="cov-grid__country">
                <span aria-hidden="true">{GLYPHS[f.k]} </span>
                {labels[f.k]}
              </th>
              {f.counts.map((n, j) => (
                <td key={indicators[j][0]} className="num cov-grid__count">
                  {n}
                </td>
              ))}
            </tr>
          ))}
        </tfoot>
      </table>
    </div>
  );
}
