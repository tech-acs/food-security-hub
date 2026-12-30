import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { cache } from "react";
import { apiGet } from "@/lib/api";
import { getI18n } from "@/lib/locale-server";
import { fmtInt, fmtMonth, fmtNumber, na } from "@/lib/format";
import { type Locale, placeName, statusLabel } from "@/lib/i18n";
import type { CommodityOverview } from "@/lib/types";
import { ErrorState } from "@/components/States";
import { StatusChip } from "@/components/StatusChip";
import { AfricaMap, changeFill, type MapCell } from "@/components/AfricaMap";

// One API call shared by the page title and the page.
const getOverview = cache((id: string) => apiGet<CommodityOverview>(`/api/v1/commodity-overview/${encodeURIComponent(id)}`));

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }): Promise<Metadata> {
  const id = decodeURIComponent((await params).id);
  const res = await getOverview(id);
  return { title: res.ok ? res.data.commodity.name : id };
}

/** The standardized unit usually already names the currency (e.g. "DZD/kg"). */
function priceUnit(currency?: string | null, unit?: string | null): string {
  if (!unit) return currency ?? "";
  if (!currency || unit.toUpperCase().includes(currency.toUpperCase())) return unit;
  return `${currency}/${unit}`;
}

function signed(v: number, locale: Locale): string {
  return `${v > 0 ? "+" : v < 0 ? "−" : ""}${fmtNumber(Math.abs(v), locale, 1)}%`;
}

export default async function CommodityPage({ params }: { params: Promise<{ id: string }> }) {
  const { id: raw } = await params;
  const id = decodeURIComponent(raw);
  const { locale, t } = await getI18n();
  const res = await getOverview(id);
  if (!res.ok) {
    if (res.status === 404) notFound();
    return (
      <>
        <h1>{id}</h1>
        <ErrorState t={t} status={res.status} message={res.message} />
      </>
    );
  }
  const { commodity, countries, summary } = res.data;
  const nameOf = (c: { name_en: string; name_fr: string }) => placeName(locale, c.name_en, c.name_fr);
  const cells: Record<string, MapCell> = {};
  for (const c of countries) {
    const pct = c.yoy_change_pct;
    let title = `${nameOf(c)}: ${t("map.noData")}`;
    if (c.availability === "available") {
      title =
        pct === null || pct === undefined
          ? `${nameOf(c)}: ${t("commodity.noChange")} (${fmtMonth(c.latest_month, locale)})`
          : `${nameOf(c)}: ${signed(pct, locale)} · ${fmtMonth(c.latest_month, locale)} · ${c.yoy_matched_markets} ${t("commodity.matched").toLowerCase()}`;
    }
    // an expired series is not "the current change": it stays in the table but is not coloured on the map
    const expired = c.freshness === "expired";
    if (expired && c.availability === "available") title = `${title} · ${statusLabel(locale, "expired")}`;
    cells[c.iso3] = { fill: expired ? "missing" : changeFill(pct), title, href: `/countries/${c.iso3}` };
  }
  const rows = [...countries].sort((a, b) => {
    if (a.availability !== b.availability) return a.availability === "available" ? -1 : 1;
    return nameOf(a).localeCompare(nameOf(b), locale);
  });

  return (
    <>
      <p className="breadcrumb">
        <Link href="/commodities">{t("commodities.title")}</Link> / {commodity.name}
      </p>
      <div className="page-header">
        <p className="eyebrow">M8 · {commodity.category ?? commodity.id}</p>
        <h1>{commodity.name}</h1>
        <p className="lede">
          {t("commodities.countries")}: {summary.countries_with_data} / {summary.countries_with_data + summary.countries_missing} ·{" "}
          {t("commodity.yoy")}: {summary.countries_with_change}
        </p>
      </div>

      <section aria-labelledby="cmap-h">
        <h2 id="cmap-h">{t("commodity.mapTitle")}</h2>
        <AfricaMap
          id="commodity-map"
          title={`${t("commodity.mapTitle")}: ${commodity.name}`}
          description={`${t("commodity.mapDesc")} ${t("map.tableNote")}`}
          cells={cells}
          legend={[
            { fill: "dn3", label: `${t("commodity.fall")} ≥ 25%` },
            { fill: "dn2", label: "−10 to −25%" },
            { fill: "dn1", label: "−2 to −10%" },
            { fill: "mid", label: t("commodity.stable") },
            { fill: "up1", label: "+2 to +10%" },
            { fill: "up2", label: "+10 to +25%" },
            { fill: "up3", label: `${t("commodity.rise")} ≥ 25%` },
          ]}
          missingLabel={t("commodity.mapMissing")}
          otherLabel={t("map.other")}
          disclaimer={t("map.disclaimer")}
        />
        <details className="small">
          <summary>{t("commodity.methodTitle")}</summary>
          <p>{locale === "fr" ? t("commodity.methodText") : res.data.method}</p>
          <p>{t("commodity.notProduct")}</p>
        </details>
      </section>

      <section>
        <h2 id="ctab-h">{t("commodities.countries")}</h2>
        <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="ctab-h">
          <table className="data" aria-labelledby="ctab-h">
            <thead>
              <tr>
                <th scope="col">{t("common.country")}</th>
                <th scope="col">{t("common.availability")}</th>
                <th scope="col">{t("commodity.series")}</th>
                <th scope="col" className="num">
                  {t("commodities.markets")}
                </th>
                <th scope="col">{t("commodity.latestMonth")}</th>
                <th scope="col">{t("common.freshness")}</th>
                <th scope="col" className="num">
                  {t("commodity.median")}
                </th>
                <th scope="col" className="num">
                  {t("commodity.yoy")}
                </th>
                <th scope="col" className="num">
                  {t("commodity.matched")}
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((c) => (
                <tr key={c.iso3}>
                  <th scope="row">
                    <Link href={`/countries/${c.iso3}`}>{nameOf(c)}</Link>
                  </th>
                  <td>
                    <StatusChip kind="availability" value={c.availability} locale={locale} />
                  </td>
                  {c.availability === "available" ? (
                    <>
                      <td className="small">
                        {[c.price_type, priceUnit(c.currency, c.unit)].filter(Boolean).join(" · ")}
                        {c.series_count && c.series_count > 1 ? ` (+${c.series_count - 1})` : ""}
                      </td>
                      <td className="num">{fmtInt(c.markets, locale)}</td>
                      <td className="nowrap">{fmtMonth(c.latest_month, locale)}</td>
                      <td>
                        <StatusChip kind="freshness" value={c.freshness} locale={locale} label={statusLabel(locale, c.freshness)} />
                      </td>
                      <td className="num">
                        {c.latest_median_price !== null && c.latest_median_price !== undefined
                          ? `${fmtNumber(c.latest_median_price, locale, 2)} ${priceUnit(c.currency, c.unit)}`
                          : na(locale)}
                      </td>
                      <td className="num">
                        {c.yoy_change_pct !== null && c.yoy_change_pct !== undefined ? signed(c.yoy_change_pct, locale) : <span className="muted">{t("commodity.noChange")}</span>}
                      </td>
                      <td className="num">{fmtInt(c.yoy_matched_markets ?? 0, locale)}</td>
                    </>
                  ) : (
                    <td colSpan={7} className="muted small">
                      {t("map.noData")}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
