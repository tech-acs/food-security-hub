import Link from "next/link";
import { apiGet } from "@/lib/api";
import { placeName, statusLabel, type Locale, type Translator } from "@/lib/i18n";
import { na } from "@/lib/format";
import type { CountrySummary, TradeCoverageCell } from "@/lib/types";
import { ErrorState, EmptyState } from "./States";
import { StatusChip } from "./StatusChip";

const COMMODITIES = ["wheat", "maize", "sorghum", "rice"];

/** Country × year grid of UN Comtrade import reporting, as acquired by the Hub (M4). */
export async function TradeCoverageGrid({ commodity, locale, t }: { commodity: string; locale: Locale; t: Translator }) {
  const c = COMMODITIES.includes(commodity) ? commodity : "wheat";
  const [cov, countries] = await Promise.all([
    apiGet<TradeCoverageCell[]>("/api/v1/trade/coverage", { commodity: c }),
    apiGet<CountrySummary[]>("/api/v1/countries"),
  ]);

  const form = (
    <form className="filters" method="get" action="/modules/M4#trade-cov">
      <div className="field">
        <label htmlFor="tc-commodity">{t("common.commodity")}</label>
        <select id="tc-commodity" name="commodity" defaultValue={c}>
          {COMMODITIES.map((x) => (
            <option key={x} value={x}>
              {x}
            </option>
          ))}
        </select>
      </div>
      <button className="btn" type="submit">
        {t("common.apply")}
      </button>
    </form>
  );

  const legend = (
    <p className="chip-row" aria-label={t("trade.legend")}>
      <StatusChip kind="reporting" value="reported" locale={locale} label={t("wb.rs.reported")} />
      <StatusChip kind="reporting" value="gap" locale={locale} label={`${statusLabel(locale, "gap")} = ${t("wb.rs.no_record_at_retrieval")}`} />
      <StatusChip kind="reporting" value="not_yet_acquired_by_hub" locale={locale} label={t("wb.rs.not_yet_acquired_by_hub")} />
    </p>
  );

  if (!cov.ok || !countries.ok) {
    const r = !cov.ok ? cov : !countries.ok ? countries : null;
    return (
      <>
        {form}
        <ErrorState t={t} status={r && !r.ok ? r.status : null} message={r && !r.ok ? r.message : ""} />
      </>
    );
  }

  const years = Array.from(new Set(cov.data.map((x) => x.year))).sort((a, b) => a - b);
  const byKey = new Map(cov.data.map((x) => [`${x.iso3}|${x.year}`, x.status]));
  const acquired = new Set(cov.data.map((x) => x.iso3));
  const rows = [...countries.data].sort((a, b) =>
    placeName(locale, a.name_en, a.name_fr).localeCompare(placeName(locale, b.name_en, b.name_fr), locale),
  );
  const notAcquired = rows.filter((r) => !acquired.has(r.iso3)).length;

  return (
    <>
      {form}
      {legend}
      <p className="small muted">
        {notAcquired} {t("trade.notAcquiredCount")} · {years.length ? `${years[0]}–${years[years.length - 1]}` : na(locale)}
      </p>
      {years.length === 0 ? (
        <EmptyState>{t("state.empty")}</EmptyState>
      ) : (
        <div className="table-wrap" tabIndex={0} role="region" aria-label={`${t("trade.title")} · ${c}`}>
          <table className="data coverage-grid">
            <caption>
              {t("trade.title")} · {c}
            </caption>
            <thead>
              <tr>
                <th scope="col">{t("common.country")}</th>
                {years.map((y) => (
                  <th key={y} scope="col" className="num">
                    {y}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.iso3}>
                  <th scope="row" className="nowrap">
                    <Link href={`/countries/${r.iso3}`}>{placeName(locale, r.name_en, r.name_fr)}</Link>
                  </th>
                  {acquired.has(r.iso3) ? (
                    years.map((y) => {
                      const s = byKey.get(`${r.iso3}|${y}`);
                      return (
                        <td key={y} className="cov-cell">
                          {s ? (
                            <StatusChip kind="reporting" value={s} locale={locale} />
                          ) : (
                            <span className="muted">{na(locale)}</span>
                          )}
                        </td>
                      );
                    })
                  ) : (
                    <td colSpan={years.length}>
                      <StatusChip kind="reporting" value="not_yet_acquired_by_hub" locale={locale} label={t("wb.rs.not_yet_acquired_by_hub")} />
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
