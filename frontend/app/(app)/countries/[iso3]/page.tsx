import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { apiGet } from "@/lib/api";
import { getI18n } from "@/lib/locale-server";
import { placeName, subregionLabel } from "@/lib/i18n";
import { fmtInt, fmtPeriod, na } from "@/lib/format";
import type { CountryProfile, CountrySummary } from "@/lib/types";
import { AfricaMap, type MapCell } from "@/components/AfricaMap";
import { ErrorState, LoadingState } from "@/components/States";
import { StatusChip } from "@/components/StatusChip";
import { FoodPriceEstimate } from "@/components/FoodPriceEstimate";
import { MarketPricePanel } from "@/components/MarketPricePanel";
import { ClimatePanel } from "@/components/climate/ClimatePanel";
import { BaselineIndicators } from "@/components/baseline/BaselineIndicators";
import { FoodSecurityPanel } from "@/components/foodsec/FoodSecurityPanel";
import { Suspense, cache } from "react";

type SP = Promise<Record<string, string | string[] | undefined>>;

// One API call shared by the page title and the page.
const getProfile = cache((iso3: string) => apiGet<CountryProfile>(`/api/v1/countries/${iso3}/profile`));

export async function generateMetadata({ params }: { params: Promise<{ iso3: string }> }): Promise<Metadata> {
  const iso3 = (await params).iso3.toUpperCase();
  if (!/^[A-Z]{3}$/.test(iso3)) return { title: iso3 };
  const [{ locale }, res] = await Promise.all([getI18n(), getProfile(iso3)]);
  return { title: res.ok ? placeName(locale, res.data.country.name_en, res.data.country.name_fr) : iso3 };
}

export default async function CountryPage({ params, searchParams }: { params: Promise<{ iso3: string }>; searchParams: SP }) {
  const { iso3: raw } = await params;
  const sp = await searchParams;
  const iso3 = raw.toUpperCase();
  if (!/^[A-Z]{3}$/.test(iso3)) notFound();
  const { locale, t } = await getI18n();
  const [res, list] = await Promise.all([
    getProfile(iso3),
    apiGet<CountrySummary[]>("/api/v1/countries"),
  ]);
  if (!res.ok) {
    if (res.status === 404) notFound();
    return (
      <>
        <h1>{iso3}</h1>
        <ErrorState t={t} status={res.status} message={res.message} />
      </>
    );
  }
  const { country, indicators } = res.data;
  const name = placeName(locale, country.name_en, country.name_fr);
  const mp = indicators.find((i) => i.indicator_id === "market_price");
  const str = (v: string | string[] | undefined) => (typeof v === "string" ? v : "");

  return (
    <>
      <p className="breadcrumb">
        <Link href="/countries">{t("countries.title")}</Link> / {iso3}
      </p>
      <div className="page-header">
        <p className="eyebrow">M8 · {iso3}</p>
        <h1>{name}</h1>
        <p className="lede">
          {t("country.subregion")}: {subregionLabel(locale, country.eca_subregion)} · {t("countries.recs")}:{" "}
          {country.recs.map((r, i) => (
            <span key={r}>
              {i > 0 ? ", " : ""}
              <Link href={`/recs/${r}`}>{r}</Link>
            </span>
          ))}
          {country.is_island ? (locale === "fr" ? " · État insulaire" : " · Island State") : ""}
        </p>
        {country.groups?.length ? (
          <details className="grp-list">
            <summary>
              {t("grp.title")} ({country.groups.length})
            </summary>
            <p className="small muted">{t("grp.intro")}</p>
            <ul>
              {country.groups.map((g) => {
                const note = locale === "fr" ? g.note_fr : g.note;
                return (
                  <li key={g.id}>
                    {placeName(locale, g.name, g.name_fr)} <span className="muted small">({g.count})</span>
                    {note && g.id !== "africa" ? <span className="grp-note">{note}</span> : null}
                  </li>
                );
              })}
            </ul>
          </details>
        ) : null}
      </div>

      {list.ok ? (
        <AfricaMap
          id={`loc-${iso3}`}
          compact
          title={`${t("country.mapTitle")}: ${name}`}
          description={`${name} ${t("country.mapDesc")}`}
          cells={Object.fromEntries(
            list.data.map((c): [string, MapCell] => {
              const n = placeName(locale, c.name_en, c.name_fr);
              const fill = c.iso3 === iso3 ? "s4" : c.eca_subregion === country.eca_subregion ? "s1" : "mid";
              return [c.iso3, { fill, title: n, href: `/countries/${c.iso3}` }];
            }),
          )}
          legend={[
            { fill: "s4", label: t("country.mapThis") },
            { fill: "s1", label: `${t("country.mapSub")} (${subregionLabel(locale, country.eca_subregion)})` },
            { fill: "mid", label: t("country.mapOthers") },
          ]}
          highlight={iso3}
          missingLabel={t("map.noData")}
          otherLabel={t("map.other")}
          disclaimer={t("map.disclaimer")}
        />
      ) : null}

      <nav aria-label={t("ew.onThisPage")} className="jump-links small">
        <a href="#cov-h">{t("country.coverage")}</a> · <a href={`#base-M1-${iso3}`}>{t("base.titleM1")}</a> · <a href={`#base-M6-${iso3}`}>{t("base.titleM6")}</a> ·{" "}
        <a href={`#climate-${iso3}`}>{t("climate.title")}</a> · <a href="#mpp-h">{t("country.marketPanel")}</a>
      </nav>

      <section>
        <h2 id="cov-h">{t("country.coverage")}</h2>
        <p className="muted small">{t("country.coverageIntro")}</p>
        <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="cov-h">
          <table className="data" aria-labelledby="cov-h">
            <thead>
              <tr>
                <th scope="col">{t("common.indicator")}</th>
                <th scope="col">{t("common.module")}</th>
                <th scope="col">{t("common.availability")}</th>
                <th scope="col">{t("common.referencePeriod")}</th>
                <th scope="col">{t("common.freshness")}</th>
                <th scope="col" className="num">
                  {t("common.observations")}
                </th>
                <th scope="col">{t("common.datasets")}</th>
                <th scope="col">{t("common.missingReason")}</th>
              </tr>
            </thead>
            <tbody>
              {indicators.map((i) => (
                <tr key={i.indicator_id}>
                  <th scope="row">
                    {i.indicator_name}
                    <br />
                    <code className="muted">{i.indicator_id}</code>
                  </th>
                  <td>
                    <Link href={`/modules/${i.module_id}`}>{i.module_id}</Link>
                  </td>
                  <td>
                    <StatusChip kind="availability" value={i.availability} locale={locale} />
                  </td>
                  <td className="nowrap">{fmtPeriod(i.reference_period, locale)}</td>
                  <td>
                    <StatusChip kind="freshness" value={i.freshness} locale={locale} />
                  </td>
                  <td className="num">
                    {i.availability === "available" ? (
                      <Link href={`/evidence?iso3=${iso3}&indicator=${i.indicator_id}`}>{fmtInt(i.observations, locale)}</Link>
                    ) : (
                      fmtInt(i.observations, locale)
                    )}
                    {i.markets !== undefined ? (
                      <div className="small muted">
                        {fmtInt(i.markets, locale)} / {fmtInt(i.commodities ?? 0, locale)} {t("country.marketsCommodities")}
                      </div>
                    ) : null}
                  </td>
                  <td>
                    {i.datasets.length
                      ? i.datasets.map((d) => (
                          <code key={d} style={{ display: "block" }}>
                            {d}
                          </code>
                        ))
                      : na(locale)}
                  </td>
                  <td className="reason">{i.availability === "available" ? na(locale) : i.missing_reason ?? t("common.notProvided")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <Suspense fallback={<LoadingState label={t("state.loading")} />}>
        <BaselineIndicators iso3={iso3} module="M1" profile={indicators} locale={locale} t={t} />
      </Suspense>
      <Suspense fallback={<LoadingState label={t("state.loading")} />}>
        <FoodSecurityPanel iso3={iso3} countryName={name} locale={locale} t={t} />
      </Suspense>
      <Suspense fallback={<LoadingState label={t("state.loading")} />}>
        <BaselineIndicators iso3={iso3} module="M6" profile={indicators} locale={locale} t={t} />
      </Suspense>
      <Suspense fallback={<LoadingState label={t("state.loading")} />}>
        <ClimatePanel iso3={iso3} countryName={name} profile={indicators} locale={locale} t={t} />
      </Suspense>

      <section aria-labelledby="mpp-h">
        <h2 id="mpp-h">{t("country.marketPanel")}</h2>
        {mp && mp.availability === "available" ? (
          <MarketPricePanel
            iso3={iso3}
            indicator={mp}
            selection={{ market: str(sp.market), commodity: str(sp.commodity), ptype: str(sp.ptype) }}
            locale={locale}
            t={t}
          />
        ) : (
          <div className="callout">
            <span className="callout__icon" aria-hidden="true">
              ○
            </span>
            <div>
              <p>{t("country.noMarketPrice")}</p>
              {mp?.missing_reason ? <p className="reason">{mp.missing_reason}</p> : null}
            </div>
          </div>
        )}
        <Suspense fallback={null}>
          <FoodPriceEstimate iso3={iso3} locale={locale} t={t} />
        </Suspense>
      </section>
    </>
  );
}
