import Link from "next/link";
import { fmtNumber, na } from "@/lib/format";
import type { Locale, Translator } from "@/lib/i18n";
import type { UncertaintyInterval } from "@/lib/types";

export type SparsePoint = { x: number; y: number | null; interval: UncertaintyInterval | null; id: string };
export type SparseSeries = { key: string; label: string; shape: "filled" | "hollow"; points: SparsePoint[] };

const W = 560;
const H = 200;
const PAD = { l: 40, r: 12, t: 12, b: 26 };

/**
 * Sparse series as markers only (no connecting lines: survey years are irregular and a line would imply values
 * between surveys). Survey points are filled circles with their published 95 % interval; modelled points are
 * hollow diamonds. A data table follows as the accessible alternative.
 */
export function SparsePointsChart({ id, title, unit, series, locale, t }: { id: string; title: string; unit: string; series: SparseSeries[]; locale: Locale; t: Translator }) {
  const pts = series.flatMap((s) => s.points.filter((p) => p.y !== null));
  if (!pts.length) return null;
  const xs = pts.map((p) => p.x);
  let x0 = Math.min(...xs);
  let x1 = Math.max(...xs);
  if (x0 === x1) {
    x0 -= 1;
    x1 += 1;
  }
  const hi = Math.max(...pts.map((p) => Math.max(p.y as number, p.interval?.upper_bound ?? -Infinity)));
  const y1 = hi <= 0 ? 1 : niceCeil(hi * 1.08);
  const sx = (x: number) => PAD.l + ((x - x0) / (x1 - x0)) * (W - PAD.l - PAD.r);
  const sy = (y: number) => H - PAD.b - (Math.max(0, y) / y1) * (H - PAD.t - PAD.b);
  const yTicks = [0, y1 / 2, y1];
  const span = x1 - x0;
  const step = span > 30 ? 10 : span > 12 ? 5 : span > 5 ? 2 : 1;
  const xTicks: number[] = [];
  for (let x = Math.ceil(x0 / step) * step; x <= x1; x += step) xTicks.push(x);
  const rows = series
    .flatMap((s) => s.points.map((p) => ({ s, p })))
    .filter((r) => r.p.y !== null)
    .sort((a, b) => b.p.x - a.p.x || a.s.key.localeCompare(b.s.key));

  return (
    <figure className="sparse-chart" aria-labelledby={`${id}-cap`}>
      <figcaption id={`${id}-cap`} className="small">
        {title} <span className="muted">({unit})</span>
      </figcaption>
      <ul className="sparse-chart__legend small" aria-label={t("base.legend")}>
        {series.map((s) => (
          <li key={s.key}>
            <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">
              {s.shape === "filled" ? <circle cx="7" cy="7" r="4.5" className="mk mk--filled" /> : <path d="M7 2 L12 7 L7 12 L2 7 Z" className="mk mk--hollow" />}
            </svg>{" "}
            {s.label}
            {s.shape === "filled" && s.points.some((p) => p.interval) ? <span className="muted"> · {t("base.whisker")}</span> : null}
          </li>
        ))}
        <li className="muted">{t("base.noLines")}</li>
      </ul>
      <svg viewBox={`0 0 ${W} ${H}`} className="sparse-chart__svg" role="img" aria-label={`${title}. ${t("base.chartAlt")}`}>
        {yTicks.map((y) => (
          <g key={y}>
            <line x1={PAD.l} x2={W - PAD.r} y1={sy(y)} y2={sy(y)} className="grid" />
            <text x={PAD.l - 6} y={sy(y) + 4} textAnchor="end" className="tick">
              {fmtNumber(y, locale, y1 < 10 ? 1 : 0)}
            </text>
          </g>
        ))}
        {xTicks.map((x) => (
          <text key={x} x={sx(x)} y={H - 8} textAnchor="middle" className="tick">
            {x}
          </text>
        ))}
        {series.map((s) =>
          s.points.map((p) => {
            if (p.y === null) return null;
            const cx = sx(p.x);
            const cy = sy(p.y);
            return (
              <g key={`${s.key}-${p.id}`}>
                {p.interval && p.interval.lower_bound !== null && p.interval.upper_bound !== null ? (
                  <g className="whisker">
                    <line x1={cx} x2={cx} y1={sy(p.interval.lower_bound)} y2={sy(p.interval.upper_bound)} />
                    <line x1={cx - 4} x2={cx + 4} y1={sy(p.interval.lower_bound)} y2={sy(p.interval.lower_bound)} />
                    <line x1={cx - 4} x2={cx + 4} y1={sy(p.interval.upper_bound)} y2={sy(p.interval.upper_bound)} />
                  </g>
                ) : null}
                {s.shape === "filled" ? (
                  <circle cx={cx} cy={cy} r={4.5} className="mk mk--filled" />
                ) : (
                  <path d={`M${cx} ${cy - 5} L${cx + 5} ${cy} L${cx} ${cy + 5} L${cx - 5} ${cy} Z`} className="mk mk--hollow" />
                )}
              </g>
            );
          }),
        )}
      </svg>
      <details className="disclosure">
        <summary>
          {t("base.dataTable")} ({rows.length})
        </summary>
        <div className="table-wrap" tabIndex={0} role="region" aria-label={`${title} · ${t("base.dataTable")}`}>
          <table className="data data--compact">
            <thead>
              <tr>
                <th scope="col">{t("base.year")}</th>
                <th scope="col">{t("base.series")}</th>
                <th scope="col" className="num">
                  {t("common.value")}
                </th>
                <th scope="col">{t("base.interval")}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(({ s, p }) => (
                <tr key={`${s.key}-${p.id}`}>
                  <th scope="row">
                    <Link href={`/evidence/${p.id}`}>{p.x}</Link>
                  </th>
                  <td>
                    <span aria-hidden="true">{s.shape === "filled" ? "● " : "◇ "}</span>
                    {s.label}
                  </td>
                  <td className="num">{fmtNumber(p.y, locale, 1)}</td>
                  <td>{p.interval ? `${fmtNumber(p.interval.lower_bound, locale, 1)}–${fmtNumber(p.interval.upper_bound, locale, 1)}` : na(locale)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </figure>
  );
}

function niceCeil(v: number): number {
  const p = 10 ** Math.floor(Math.log10(v));
  const m = v / p;
  const n = m <= 1 ? 1 : m <= 2 ? 2 : m <= 2.5 ? 2.5 : m <= 5 ? 5 : 10;
  return n * p;
}
