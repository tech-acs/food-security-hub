import Link from "next/link";
import { apiGet } from "@/lib/api";
import type { Locale, Translator } from "@/lib/i18n";
import type { Commodity, Market, ProfileIndicator, SeriesResponse } from "@/lib/types";
import { fmtDateTime, fmtInt, fmtMonth, na } from "@/lib/format";
import { EmptyState, ErrorState } from "./States";
import { EvidencePanel } from "./EvidencePanel";
import { StatusChip } from "./StatusChip";
import { PriceChart } from "./PriceChart";
import { toCompactSeries } from "@/lib/compactSeries";
import { SeriesTable } from "./SeriesTable";
import { PriceChangeCalculator } from "./PriceChangeCalculator";

/**
 * Market price panel (server component). Selection lives in the URL: ?market=&commodity=&ptype=.
 * Defaults (when a parameter is absent) are the market / commodity with the most observations.
 */
export async function MarketPricePanel({
  iso3,
  indicator,
  selection,
  locale,
  t,
}: {
  iso3: string;
  indicator: ProfileIndicator;
  selection: { market: string; commodity: string; ptype: string };
  locale: Locale;
  t: Translator;
}) {
  const markets = await apiGet<Market[]>("/api/v1/markets", { iso3 });
  if (!markets.ok) return <ErrorState t={t} status={markets.status} message={markets.message} />;
  if (markets.data.length === 0) return <EmptyState>{t("state.empty")}</EmptyState>;

  const byObs = [...markets.data].sort((a, b) => b.observations - a.observations);
  const market = markets.data.find((m) => m.id === selection.market) ?? byObs[0];
  const marketFallback = !!selection.market && selection.market !== market.id;

  const commodities = await apiGet<Commodity[]>("/api/v1/commodities", { iso3, market_id: market.id });
  if (!commodities.ok) return <ErrorState t={t} status={commodities.status} message={commodities.message} />;
  const priceCommodities = commodities.data.filter((c) => c.indicator_id === "market_price");
  if (priceCommodities.length === 0) return <EmptyState>{t("chart.noSeries")}</EmptyState>;
  const commodity =
    priceCommodities.find((c) => c.id === selection.commodity) ??
    [...priceCommodities].sort((a, b) => b.observations - a.observations)[0];
  const commodityFallback = !!selection.commodity && selection.commodity !== commodity.id;

  const series = await apiGet<SeriesResponse>("/api/v1/series", {
    iso3,
    market_id: market.id,
    commodity_id: commodity.id,
    indicator: "market_price",
  });

  const sorted = [...markets.data].sort((a, b) => a.name.localeCompare(b.name));
  const ptypes = series.ok ? Array.from(new Set(series.data.series.map((s) => s.price_type))) : [];
  const ptype = ptypes.includes(selection.ptype) ? selection.ptype : "";
  const shown = series.ok ? series.data.series.filter((s) => !ptype || s.price_type === ptype) : [];
  const ranges: Record<string, { first: string; last: string }> = {};
  if (series.ok) {
    for (const s of series.data.series) {
      const ds = s.points.map((p) => p.period_start).sort();
      if (!ds.length) continue;
      const r = ranges[s.price_type];
      ranges[s.price_type] = r
        ? { first: ds[0] < r.first ? ds[0] : r.first, last: ds[ds.length - 1] > r.last ? ds[ds.length - 1] : r.last }
        : { first: ds[0], last: ds[ds.length - 1] };
    }
  }
  const evidenceTypes = Array.from(new Set(shown.flatMap((s) => s.points.map((p) => p.evidence_type))));
  const allDates = shown.flatMap((s) => s.points.map((p) => p.period_start)).sort();
  const panelKey = `${market.id}|${commodity.id}`;

  return (
    <div>
      <form className="filters" method="get" action={`/countries/${iso3}`} aria-label={t("country.marketPanel")}>
        <div className="field field--grow">
          <label htmlFor="mp-market">{t("common.market")}</label>
          <select id="mp-market" name="market" defaultValue={market.id}>
            {sorted.map((m) => (
              <option key={m.id} value={m.id}>
                {m.name}
                {m.admin1 ? ` (${m.admin1})` : ""} · {fmtInt(m.observations, locale)}
              </option>
            ))}
          </select>
        </div>
        <div className="field field--grow">
          <label htmlFor="mp-commodity">{t("common.commodity")}</label>
          <select id="mp-commodity" name="commodity" defaultValue={commodity.id}>
            {priceCommodities.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} · {fmtInt(c.observations, locale)}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="mp-ptype">{t("common.priceType")}</label>
          <select id="mp-ptype" name="ptype" defaultValue={ptype}>
            <option value="">{t("common.all")}</option>
            {ptypes.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        </div>
        <button type="submit" className="btn">
          {t("common.apply")}
        </button>
        <p className="small muted" style={{ margin: 0, flexBasis: "100%" }}>
          {locale === "fr"
            ? "La liste des produits correspond au marché affiché ; après un changement de marché, appliquez puis choisissez le produit."
            : "The commodity list is for the market shown; after changing market, apply, then choose the commodity."}
        </p>
      </form>

      {marketFallback || commodityFallback ? (
        <div className="callout callout--warning" role="status">
          <span className="callout__icon" aria-hidden="true">
            !
          </span>
          <p>
            {locale === "fr"
              ? `La sélection demandée n'existe pas pour ce marché ; affichage de ${market.name} / ${commodity.name}.`
              : `The requested selection has no data at this market; showing ${market.name} / ${commodity.name}.`}
          </p>
        </div>
      ) : null}

      {!series.ok ? (
        <ErrorState t={t} status={series.status} message={series.message} />
      ) : shown.length === 0 ? (
        <EmptyState>{t("chart.noSeries")}</EmptyState>
      ) : (
        <div className="with-panel">
          <div className="card" style={{ marginBottom: 0 }}>
            {shown.length > 1 ? (
              <div className="callout callout--info">
                <span className="callout__icon" aria-hidden="true">
                  ⓘ
                </span>
                <p>{t("chart.separate")}</p>
              </div>
            ) : null}
            <div className={shown.length > 1 ? "small-multiples" : undefined}>
              {shown.map((s) => {
                const title = `${commodity.name} · ${market.name}: ${s.price_type} (${s.unit})`;
                return (
                  <div key={`${s.price_type}|${s.currency}|${s.unit}`}>
                    <PriceChart
                      series={toCompactSeries(s)}
                      title={title}
                      subtitle={`${s.price_type} · ${s.currency} · ${s.points.length} ${t("common.observations").toLowerCase()}`}
                    />
                    <SeriesTable
                      series={s}
                      locale={locale}
                      t={t}
                      caption={title}
                      moreHref={`/evidence?iso3=${iso3}&indicator=market_price&market_id=${encodeURIComponent(market.id)}&commodity_id=${encodeURIComponent(commodity.id)}`}
                    />
                  </div>
                );
              })}
            </div>
          </div>
          <EvidencePanel
            t={t}
            unit={Array.from(new Set(shown.map((s) => s.unit))).join("; ")}
            period={allDates.length ? `${fmtMonth(allDates[0], locale)} – ${fmtMonth(allDates[allDates.length - 1], locale)}` : na(locale)}
            source={
              <>
                {series.data.sources.map((s) => (
                  <span key={s.dataset_id} style={{ display: "block" }}>
                    {s.provider} · {s.platform} · <code>{s.dataset_id}</code> · {t("common.licence")}: {s.license}
                  </span>
                ))}
                {series.data.releases.map((r) => (
                  <span key={r.id} className="small muted" style={{ display: "block", marginTop: "0.25rem" }}>
                    {t("evidence.release")}: {r.label} · {t("evidence.retrieved")} {fmtDateTime(r.retrieved_at, locale)}
                  </span>
                ))}
              </>
            }
            method={
              <>
                {locale === "fr"
                  ? "Prix normalisé par kg/litre lorsque l'unité le permet ; version de méthode par observation"
                  : "Price standardized per kg/litre where the unit allows; method version per observation"}{" "}
                (<Link href={`/evidence?iso3=${iso3}&market_id=${encodeURIComponent(market.id)}&commodity_id=${encodeURIComponent(commodity.id)}`}>
                  {t("nav.evidence")}
                </Link>
                )
              </>
            }
            status={
              <>
                <StatusChip kind="availability" value={indicator.availability} locale={locale} prefix={t("common.availability")} />
                <StatusChip kind="freshness" value={indicator.freshness} locale={locale} prefix={t("common.freshness")} />
                {evidenceTypes.map((e) => (
                  <span key={e} className="tag">
                    {e}
                  </span>
                ))}
              </>
            }
          />
        </div>
      )}

      {series.ok && Object.keys(ranges).length > 0 ? (
        <div style={{ marginTop: "1rem" }}>
          <PriceChangeCalculator
            key={panelKey}
            iso3={iso3}
            marketId={market.id}
            commodityId={commodity.id}
            ranges={ranges}
            defaultPriceType={ptype || shown[0]?.price_type || Object.keys(ranges)[0]}
          />
        </div>
      ) : null}
    </div>
  );
}
