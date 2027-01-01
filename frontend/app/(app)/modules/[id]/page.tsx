import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { ModuleView } from "@/components/ModuleView";
import { apiGet } from "@/lib/api";
import { getI18n } from "@/lib/locale-server";
import type { CountryGroups, CountryProfile, CountrySummary, FoodSecuritySummary, ModuleDetail, WatchRule } from "@/lib/types";
import { placeName, type Locale, type MessageKey, type Translator } from "@/lib/i18n";
import Link from "next/link";
import { ClimatePanel } from "@/components/climate/ClimatePanel";
import { BaselineIndicators } from "@/components/baseline/BaselineIndicators";
import { FoodSecurityPanel } from "@/components/foodsec/FoodSecurityPanel";
import { ExperimentalBadge, ExperimentalNotice } from "@/components/watch/WatchRules";
import { StatusChip } from "@/components/StatusChip";
import { ErrorState, LoadingState } from "@/components/States";
import { TradeCoverageGrid } from "@/components/TradeCoverageGrid";
import { Suspense, cache } from "react";
import { CompareDashboard } from "@/components/foodsec/m1/CompareDashboard";
import { ConflictPanel } from "@/components/foodsec/m1/ConflictPanel";
import { DietCosts } from "@/components/foodsec/m1/DietCosts";
import { M1Dashboard } from "@/components/foodsec/m1/M1Dashboard";
import { Outlooks } from "@/components/foodsec/m1/Outlooks";
import { findGroup, groupOptions } from "@/lib/country-groups";
import { DEFAULT_MEASURE, readWindow, type M1Overview } from "@/lib/m1";
import { moduleText } from "@/lib/modules-fr";

const IDS = new Set(["M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8", "M9"]);

// One API call shared by the page title and the page.
const getModule = cache((id: string) => apiGet<ModuleDetail>(`/api/v1/modules/${encodeURIComponent(id)}`));

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }): Promise<Metadata> {
  const id = (await params).id.toUpperCase();
  if (!IDS.has(id)) return { title: id };
  const [{ locale }, res] = await Promise.all([getI18n(), getModule(id)]);
  return { title: res.ok ? `${id} · ${moduleText(locale, res.data).name}` : id };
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
  const res = await getModule(id);
  if (!res.ok) {
    if (res.status === 404) notFound();
    return (
      <>
        <h1>{id}</h1>
        <ErrorState t={t} status={res.status} message={res.message} />
      </>
    );
  }
  if (id === "M1") return <M1Page module={res.data} sp={sp} locale={locale} t={t} />;
  return (
    <>
      <ModuleView module={res.data} locale={locale} t={t}>
        {id === "M3" || id === "M6" || id === "M7" ? <CountryModuleSection id={id} country={(one(sp.country) ?? "ETH").toUpperCase()} locale={locale} t={t} /> : null}
        {id === "M8" ? (
          <Suspense fallback={<LoadingState label={t("state.loading")} />}>
            <CompareSection sp={sp} locale={locale} t={t} />
          </Suspense>
        ) : null}
      </ModuleView>
      {id === "M4" ? (
        <section aria-labelledby="trade-cov" id="trade-cov-section">
          <h2 id="trade-cov">{t("trade.title")}</h2>
          <p className="muted small">{t("trade.intro")}</p>
          <Suspense fallback={<LoadingState label={t("state.loading")} />}>
            <TradeCoverageGrid commodity={typeof sp.commodity === "string" ? sp.commodity : "wheat"} locale={locale} t={t} />
          </Suspense>
        </section>
      ) : null}
      {id === "M5" ? <CountryModuleSection id={id} country={(one(sp.country) ?? "ETH").toUpperCase()} locale={locale} t={t} /> : null}
      {id === "M7" ? <WatchRuleSummary locale={locale} t={t} /> : null}
    </>
  );
}

const one = (v: string | string[] | undefined) => (typeof v === "string" ? v : undefined);

/**
 * M1 as a decision-maker's dashboard, on outcomes in people only: filters, then seven sections (situation now, acute food
 * insecurity, chronic hunger and food access, nutrition, latest status map, progress to targets, interpretation with data
 * and methods; the module's technical documentation and product outputs are folded away at the end).
 */
async function M1Page({ module: mod, sp, locale, t }: { module: ModuleDetail; sp: Record<string, string | string[] | undefined>; locale: Locale; t: Translator }) {
  const txt = moduleText(locale, mod);
  const [ov, grp] = await Promise.all([apiGet<M1Overview>("/api/v1/food-security/overview"), apiGet<CountryGroups>("/api/v1/country-groups")]);
  const groups = grp.ok ? groupOptions(grp.data, locale) : null;
  const wanted = one(sp.group) ?? "africa";
  const group = groups && findGroup(groups, wanted) ? wanted : "africa";
  const asked = (one(sp.country) ?? "ETH").toUpperCase();
  const iso3 = ov.ok && !ov.data.countries.some((c) => c.iso3 === asked) ? "ETH" : asked;
  const [sm, profile] = await Promise.all([
    apiGet<FoodSecuritySummary>(`/api/v1/food-security/${iso3}/summary`),
    apiGet<CountryProfile>(`/api/v1/countries/${iso3}/profile`),
  ]);
  const yr = Number(one(sp.year));
  const name = ov.ok ? (ov.data.countries.find((c) => c.iso3 === iso3)?.[locale === "fr" ? "name_fr" : "name_en"] ?? iso3) : iso3;
  return (
    <>
      <div className="page-header">
        <p className="eyebrow">
          M1 · {txt.kind}
        </p>
        <h1>
          {txt.name} · {name}
        </h1>
        <p className="lede">{t("m1.lead")}</p>
      </div>
      <M1Dashboard
        overview={ov.ok ? ov.data : null}
        summary={sm.ok ? sm.data : null}
        iso3={iso3}
        group={group}
        groups={groups}
        init={{
          measure: one(sp.measure) ?? DEFAULT_MEASURE,
          year: Number.isFinite(yr) && yr > 1900 ? yr : null,
          situation: one(sp.situation) === "projected" ? "projected" : "current",
          partial: one(sp.partial) === "1",
          layer: one(sp.layer) ?? null,
          phase: one(sp.phase) ?? null,
          cmp: Number(one(sp.cmp)) > 1900 ? Number(one(sp.cmp)) : null,
          layer2: one(sp.layer2) ?? null,
          months: readWindow(one(sp.win)),
        }}
        errors={
          <>
            {!ov.ok ? <ErrorState t={t} status={ov.status} message={ov.message} /> : null}
            {!sm.ok ? <ErrorState t={t} status={sm.status} message={sm.message} /> : null}
          </>
        }
      >
        <details className="m1-twin m1-tech">
          <summary>{t("m1.mt.products")}</summary>
          <FoodSecurityPanel iso3={iso3} countryName={name} locale={locale} t={t} headingLevel={3} />
        </details>
        <details className="m1-twin m1-tech">
          <summary>{t("m1.mt.coverage")}</summary>
          {profile.ok ? (
            <BaselineIndicators iso3={iso3} module="M1" profile={profile.data.indicators} locale={locale} t={t} headingLevel={3} />
          ) : (
            <ErrorState t={t} status={profile.status} message={profile.message} />
          )}
          <p className="small">
            <Link href={`/countries/${iso3}`}>
              {t("module.fullProfile")}: {name}
            </Link>{" "}
            · <Link href="/baseline?module=M1">{t("cov.allCountriesLink")}</Link>
          </p>
        </details>
        <details className="m1-twin m1-tech">
          <summary>{t("m1.mt.module")}</summary>
          <ModuleView module={mod} locale={locale} t={t} hideHeader />
        </details>
      </M1Dashboard>
    </>
  );
}

type CountryModule = "M3" | "M5" | "M6" | "M7";
const SECTION_TITLE: Record<CountryModule, MessageKey> = { M3: "module.countryEvidence", M5: "module.countryEvidence", M6: "module.countryEvidence", M7: "m7.section" };

/** Evidence of a module for one selected country. */
async function CountryModuleSection({ id, country, locale, t }: { id: CountryModule; country: string; locale: Locale; t: Translator }) {
  const countries = await apiGet<CountrySummary[]>("/api/v1/countries");
  const list = countries.ok
    ? countries.data.map((c) => ({ iso3: c.iso3, name: placeName(locale, c.name_en, c.name_fr) })).sort((a, b) => a.name.localeCompare(b.name, locale))
    : [];
  const iso3 = list.some((c) => c.iso3 === country) ? country : list[0]?.iso3 ?? "ETH";
  const name = list.find((c) => c.iso3 === iso3)?.name ?? iso3;
  return (
    <section aria-labelledby="mod-country-h">
      <h2 id="mod-country-h">{t(SECTION_TITLE[id])}</h2>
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
        {id === "M7" ? null : (
          <Link className="small" href={`/baseline?module=${id}`}>
            {t("cov.allCountriesLink")}
          </Link>
        )}
      </form>
      {!countries.ok ? <ErrorState t={t} status={countries.status} message={countries.message} /> : null}
      <Suspense key={iso3} fallback={<LoadingState label={t("state.loading")} />}>
        <CountryModuleBody id={id} iso3={iso3} name={name} locale={locale} t={t} />
      </Suspense>
    </section>
  );
}

async function CountryModuleBody({ id, iso3, name, locale, t }: { id: CountryModule; iso3: string; name: string; locale: Locale; t: Translator }) {
  // M3, M6 and M7 read the same answer as Module 1, so a figure shown in two modules is computed once
  const [profile, sm] = await Promise.all([
    id === "M5" || id === "M6" ? apiGet<CountryProfile>(`/api/v1/countries/${iso3}/profile`) : null,
    id === "M5" ? null : apiGet<FoodSecuritySummary>(`/api/v1/food-security/${iso3}/summary`),
  ]);
  const failed = sm && !sm.ok ? <ErrorState t={t} status={sm.status} message={sm.message} /> : null;
  if (id === "M3")
    return (
      <>
        <h3 id="m3-diet">{t("m3.diet.title")}</h3>
        <p className="small muted">{t("m3.diet.intro")}</p>
        {sm?.ok ? <DietCosts series={sm.data.series} name={name} /> : failed}
      </>
    );
  if (id === "M7") return sm?.ok ? <Outlooks iso3={iso3} name={name} summary={sm.data} /> : failed;
  if (!profile) return null;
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
      <BaselineIndicators iso3={iso3} module="M6" profile={rows} locale={locale} t={t} headingLevel={3} />
      <h3 id="m6-conflict">{t("m6.conflict.title")}</h3>
      {sm?.ok ? <ConflictPanel cf={sm.data.conflict} name={name} heading="h4" /> : failed}
    </>
  );
}

/** M8: the countries of a group compared on the measures of Module 1. */
async function CompareSection({ sp, locale, t }: { sp: Record<string, string | string[] | undefined>; locale: Locale; t: Translator }) {
  const [ov, grp] = await Promise.all([apiGet<M1Overview>("/api/v1/food-security/overview"), apiGet<CountryGroups>("/api/v1/country-groups")]);
  const groups = grp.ok ? groupOptions(grp.data, locale) : null;
  const wanted = one(sp.group) ?? "africa";
  const asked = (one(sp.country) ?? "ETH").toUpperCase();
  const yr = Number(one(sp.year));
  return (
    <section aria-labelledby="m8-h">
      <h2 id="m8-h">{t("m8.section")}</h2>
      <p className="small muted">{t("m8.intro")}</p>
      {ov.ok ? (
        <CompareDashboard
          overview={ov.data}
          iso3={ov.data.countries.some((c) => c.iso3 === asked) ? asked : "ETH"}
          group={groups && findGroup(groups, wanted) ? wanted : "africa"}
          groups={groups}
          init={{
            measure: one(sp.measure) ?? DEFAULT_MEASURE,
            year: Number.isFinite(yr) && yr > 1900 ? yr : null,
            situation: one(sp.situation) === "projected" ? "projected" : "current",
            partial: one(sp.partial) === "1",
            months: readWindow(one(sp.win)),
          }}
        />
      ) : (
        <ErrorState t={t} status={ov.status} message={ov.message} />
      )}
    </section>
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
          <table className="data" aria-labelledby="m7-rules-h">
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
