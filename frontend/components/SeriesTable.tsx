import Link from "next/link";
import type { Locale, Translator } from "@/lib/i18n";
import type { Series } from "@/lib/types";
import { fmtMonth, fmtNumber } from "@/lib/format";
import { Tag } from "./StatusChip";

/** Flagged-points list (always visible) and the full data table (disclosure) for one series. */
export function SeriesTable({ series, locale, t, caption }: { series: Series; locale: Locale; t: Translator; caption: string }) {
  const pts = [...series.points].sort((a, b) => (a.period_start < b.period_start ? 1 : -1));
  const flagged = pts.filter((p) => p.flags.length > 0);

  const table = (rows: typeof pts, cap: string) => (
    <div className="table-wrap" tabIndex={0} role="region" aria-label={cap}>
      <table className="data">
        <caption>{cap}</caption>
        <thead>
          <tr>
            <th scope="col">{t("common.period")}</th>
            <th scope="col" className="num">
              {t("common.value")} ({series.unit})
            </th>
            <th scope="col" className="num">
              {t("common.original")}
            </th>
            <th scope="col">{t("common.flags")}</th>
            <th scope="col">{t("common.evidenceType")}</th>
            <th scope="col">
              <span className="visually-hidden">{t("evidence.panel")}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((p) => (
            <tr key={p.observation_id} className={p.flags.length ? "row--flagged" : undefined}>
              <th scope="row" className="nowrap">
                {fmtMonth(p.period_start, locale)}
              </th>
              <td className="num">{fmtNumber(p.value, locale, 2)}</td>
              <td className="num">
                {p.original_value !== null ? `${fmtNumber(p.original_value, locale, 2)} ${p.original_unit ?? ""}` : "—"}
              </td>
              <td>
                {p.flags.length ? (
                  <span className="chip-row">
                    {p.flags.map((f) => (
                      <Tag key={f} flag>
                        {f}
                      </Tag>
                    ))}
                  </span>
                ) : (
                  <span className="muted">{t("common.none")}</span>
                )}
              </td>
              <td>{p.evidence_type}</td>
              <td>
                <Link href={`/evidence/${p.observation_id}`}>{t("evidence.panel")}</Link>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );

  return (
    <div>
      <h4 style={{ marginTop: "0.75rem" }}>
        {t("chart.flagged")} ({flagged.length})
      </h4>
      {flagged.length === 0 ? <p className="muted small">{t("chart.flaggedNone")}</p> : table(flagged, `${t("chart.flagged")} — ${caption}`)}
      <details className="disclosure">
        <summary>
          {t("chart.table")} ({pts.length})
        </summary>
        {table(pts, `${t("chart.table")} — ${caption}`)}
      </details>
    </div>
  );
}
