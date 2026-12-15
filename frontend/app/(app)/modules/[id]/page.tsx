import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { ModuleView } from "@/components/ModuleView";
import { apiGet } from "@/lib/api";
import { getI18n } from "@/lib/locale-server";
import type { CountryProfile, CountrySummary, ModuleDetail, WatchRule } from "@/lib/types";
import type { Locale, Translator } from "@/lib/i18n";
import Link from "next/link";
import { ClimatePanel } from "@/components/climate/ClimatePanel";
import { BaselineIndicators } from "@/components/baseline/BaselineIndicators";
import { FoodSecurityPanel } from "@/components/foodsec/FoodSecurityPanel";
import { ExperimentalBadge, ExperimentalNotice } from "@/components/watch/WatchRules";
import { StatusChip } from "@/components/StatusChip";
import { ErrorState, LoadingState } from "@/components/States";
import { TradeCoverageGrid } from "@/components/TradeCoverageGrid";
import { Suspense } from "react";

const IDS = new Set(["M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8", "M9"]);

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }): Promise<Metadata> {
  const { id } = await params;
  return { title: id.toUpperCase() };
}

export default async function ModulePage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { id: raw } = await params;
  const sp = await searchParams;
  const id = raw.toUpperCase();
  if (!IDS.has(id)) notFound();
  const { locale, t } = await getI18n();
  const res = await apiGet<ModuleDetail>(`/api/v1/modules/${encodeURIComponent(id)}`);
  if (!res.ok) {
    if (res.status === 404) notFound();
    return (
      <>
        <h1>{id}</h1>
        <ErrorState t={t} status={res.status} message={res.message} />
      </>
    );
  }
  return (
    <>
      <ModuleView module={res.data} locale={locale} t={t} />
      {id === "M4" ? (
        <section aria-labelledby="trade-cov" id="trade-cov-section">
          <h2 id="trade-cov">{t("trade.title")}</h2>
          <p className="muted small">{t("trade.intro")}</p>
          <Suspense fallback={<LoadingState label={t("state.loading")} />}>
            <TradeCoverageGrid commodity={typeof sp.commodity === "string" ? sp.commodity : "wheat"} locale={locale} t={t} />
          </Suspense>
        </section>
      ) : null}
      {id === "M1" || id === "M5" || id === "M6" ? (
        <CountryModuleSection id={id} country={typeof sp.country === "string" ? sp.country.toUpperCase() : "ETH"} locale={locale} t={t} />
      ) : null}
      {id === "M7" ? <WatchRuleSummary locale={locale} t={t} /> : null}
    </>
  );
}

/** Country-level evidence for M1/M5/M6: baseline indicators or the climate panel for one selected country. */
async function CountryModuleSection({ id, country, locale, t }: { id: "M1" | "M5" | "M6"; country: string; locale: Locale; t: Translator }) {
  const countries = await apiGet<CountrySummary[]>("/api/v1/countries");
  const list = countries.ok
    ? countries.data.map((c) => ({ iso3: c.iso3, name: locale === "fr" ? c.name_fr : c.name_en })).sort((a, b) => a.name.localeCompare(b.name, locale))
    : [];
  const iso3 = list.some((c) => c.iso3 === country) ? country : list[0]?.iso3 ?? "ETH";
  const name = list.find((c) => c.iso3 === iso3)?.name ?? iso3;
  return (
    <section aria-labelledby="mod-country-h">
      <h2 id="mod-country-h">{t("module.countryEvidence")}</h2>
      <form className="filters" method="get" action={`/modules/${id}`}>
        <div className="field">
          <label htmlFor="mod-country">{t("common.country")}</label>
          <select id="mod-country" name="country" defaultValue={iso3}>
            {list.map((c) => (
              <option key={c.iso3} value={c.iso3}>
                {c.name} ({c.iso3})
              </option>
            ))}
          </select>
        </div>
        <button className="btn" type="submit">
          {t("common.apply")}
        </button>
        <Link className="small" href={`/baseline?module=${id}`}>
          {t("cov.allCountriesLink")}
        </Link>
      </form>
      {!countries.ok ? <ErrorState t={t} status={countries.status} message={countries.message} /> : null}
      <Suspense key={iso3} fallback={<LoadingState label={t("state.loading")} />}>
        <CountryModuleBody id={id} iso3={iso3} name={name} locale={locale} t={t} />
      </Suspense>
    </section>
  );
}

async function CountryModuleBody({ id, iso3, name, locale, t }: { id: "M1" | "M5" | "M6"; iso3: string; name: string; locale: Locale; t: Translator }) {
  const profile = await apiGet<CountryProfile>(`/api/v1/countries/${iso3}/profile`);
  if (!profile.ok) return <ErrorState t={t} status={profile.status} message={profile.message} />;
  const rows = profile.data.indicators;
  if (id === "M5") {
    return (
      <>
        <ClimatePanel iso3={iso3} countryName={name} profile={rows} locale={locale} t={t} headingLevel={3} />
        <p className="small">
          <Link href={`/early-warning?iso3=${iso3}`}>{t("climate.ewLink")}</Link>
        </p>
      </>
    );
  }
  return (
    <>
      <p className="small">
        <Link href={`/countries/${iso3}`}>
          {t("module.fullProfile")}: {name}
        </Link>
      </p>
      {id === "M1" ? <FoodSecurityPanel iso3={iso3} countryName={name} locale={locale} t={t} headingLevel={3} /> : null}
      <BaselineIndicators iso3={iso3} module={id} profile={rows} locale={locale} t={t} headingLevel={3} />
    </>
  );
}

/** M7: the documented watch rules (public) and the route to the analyst review queue. */
async function WatchRuleSummary({ locale, t }: { locale: Locale; t: Translator }) {
  const rules = await apiGet<WatchRule[]>("/api/v1/watch/rules");
  return (
    <section aria-labelledby="m7-rules-h">
      <h2 id="m7-rules-h">{t("ew.rules")}</h2>
      <ExperimentalNotice t={t} />
      {!rules.ok ? (
        <ErrorState t={t} status={rules.status} message={rules.message} />
      ) : (
        <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="m7-rules-h">
          <table className="data">
            <thead>
              <tr>
                <th scope="col">{t("ew.rule")}</th>
                <th scope="col">{t("common.module")}</th>
                <th scope="col">{t("common.status")}</th>
                <th scope="col">{t("ew.ruleState")}</th>
                <th scope="col">{t("ew.automated")}</th>
              </tr>
            </thead>
            <tbody>
              {rules.data.map((r) => (
                <tr key={r.id}>
                  <th scope="row">
                    <Link href={`/early-warning#rule-${r.id}`}>
                      <code>{r.id}</code> {r.title}
                    </Link>{" "}
                    <span className="small muted">v{r.version}</span>
                  </th>
                  <td>
                    <Link href={`/modules/${r.module_id}`}>{r.module_id}</Link>
                  </td>
                  <td>
                    <ExperimentalBadge t={t} status={r.status} />
                  </td>
                  <td>
                    <StatusChip kind="check" value={r.active ? "passed" : "failed"} locale={locale} label={r.active ? t("ew.active") : t("ew.inactive")} />
                    {!r.active && r.inactive_reason ? <div className="small">{r.inactive_reason}</div> : null}
                  </td>
                  <td className="small">
                    {r.automated_trigger_allowed ? t("ew.yes") : t("ew.no")} · {r.policy_reason}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p>
        <Link className="btn" href="/early-warning">
          {t("ew.openWorkspace")}
        </Link>
      </p>
    </section>
  );
}
