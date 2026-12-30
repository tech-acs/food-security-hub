import Link from "next/link";
import { apiGet } from "@/lib/api";
import { fmtMonth, fmtNumber } from "@/lib/format";
import type { Locale, Translator } from "@/lib/i18n";
import type { ObservationPage } from "@/lib/types";

const CHANGE = "food_price_inflation_estimated";
const MONTHS = 13;

/** The World Bank's national food price estimate. A model output, so it is kept apart from the market prices; nothing is shown
 *  for the countries it does not cover. */
export async function FoodPriceEstimate({ iso3, locale, t }: { iso3: string; locale: Locale; t: Translator }) {
  const res = await apiGet<ObservationPage>("/api/v1/observations", { iso3, indicator: CHANGE, availability: "available", page_size: MONTHS });
  const rows = res.ok ? res.data.items.filter((r) => r.value !== null) : [];
  if (!rows.length) return null;
  const pct = (v: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${fmtNumber(Math.abs(v), locale, 1)}%`;
  return (
    <section aria-labelledby="fpe-h">
      <h3 id="fpe-h">{t("fpe.title")}</h3>
      <p>
        <strong>{t("fpe.latest").replace("{pct}", pct(rows[0].value!)).replace("{month}", fmtMonth(rows[0].period_start, locale))}</strong>
      </p>
      <p className="muted small">{t("fpe.note")}</p>
      <details>
        <summary>{t("fpe.table")}</summary>
        <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="fpe-h">
          <table className="data data--compact" aria-labelledby="fpe-h">
            <thead>
              <tr>
                <th scope="col">{t("common.period")}</th>
                <th scope="col" className="num">
                  {t("fpe.change")}
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id}>
                  <th scope="row">{fmtMonth(r.period_start, locale)}</th>
                  <td className="num">
                    <Link href={`/evidence/${r.id}`}>{pct(r.value!)}</Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </section>
  );
}
