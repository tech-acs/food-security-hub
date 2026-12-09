import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { apiGet } from "@/lib/api";
import { getI18n } from "@/lib/locale-server";
import type { Locale, Translator } from "@/lib/i18n";
import type { AvailabilityMatrix, CountrySummary } from "@/lib/types";
import { EmptyState, ErrorState, LoadingState } from "@/components/States";
import { CoverageGrid, CoverageLegend, CoverageList } from "@/components/baseline/CoverageGrid";

export const metadata: Metadata = { title: "Continental baseline" };

const MODULES = ["M1", "M2", "M3", "M4", "M5", "M6"] as const;

export default async function BaselinePage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const sp = await searchParams;
  const mod = typeof sp.module === "string" && (MODULES as readonly string[]).includes(sp.module.toUpperCase()) ? sp.module.toUpperCase() : "";
  const view = sp.view === "list" ? "list" : "grid";
  const { locale, t } = await getI18n();
  return (
    <>
      <div className="page-header">
        <p className="eyebrow">ECA · M1–M6</p>
        <h1>{t("cov.title")}</h1>
        <p className="lede">{t("cov.intro")}</p>
      </div>
      <form className="filters" method="get" action="/baseline">
        <div className="field">
          <label htmlFor="cov-module">{t("common.module")}</label>
          <select id="cov-module" name="module" defaultValue={mod}>
            <option value="">{t("common.all")}</option>
            {MODULES.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="cov-view">{t("cov.view")}</label>
          <select id="cov-view" name="view" defaultValue={view}>
            <option value="grid">{t("cov.viewGrid")}</option>
            <option value="list">{t("cov.viewList")}</option>
          </select>
        </div>
        <button className="btn" type="submit">
          {t("common.apply")}
        </button>
      </form>
      <Suspense key={`${mod}|${view}`} fallback={<LoadingState label={t("state.loading")} />}>
        <Matrix mod={mod} view={view} locale={locale} t={t} />
      </Suspense>
    </>
  );
}

async function Matrix({ mod, view, locale, t }: { mod: string; view: "grid" | "list"; locale: Locale; t: Translator }) {
  const [res, countries] = await Promise.all([
    apiGet<AvailabilityMatrix>("/api/v1/availability-matrix", { module: mod || undefined }),
    apiGet<CountrySummary[]>("/api/v1/countries"),
  ]);
  const names: Record<string, string> = countries.ok ? Object.fromEntries(countries.data.map((c) => [c.iso3, locale === "fr" ? c.name_fr : c.name_en])) : {};
  const other = view === "grid" ? "list" : "grid";
  const otherHref = `/baseline?${mod ? `module=${mod}&` : ""}view=${other}`;
  return (
    <section aria-labelledby="cov-h">
      <h2 id="cov-h">
        {view === "grid" ? t("cov.gridTitle") : t("cov.listTitle")}
        {res.ok ? ` · ${res.data.countries.length} × ${res.data.indicators.length}` : ""}
      </h2>
      {!res.ok ? (
        <ErrorState t={t} status={res.status} message={res.message} />
      ) : res.data.indicators.length === 0 ? (
        <EmptyState>{t("cov.noIndicators")}</EmptyState>
      ) : (
        <>
          <CoverageLegend t={t} />
          <p className="small">
            <Link href={otherHref}>{other === "list" ? t("cov.toList") : t("cov.toGrid")}</Link> · <span className="muted">{t("cov.missingHint")}</span>
          </p>
          {view === "grid" ? <CoverageGrid m={res.data} names={names} locale={locale} t={t} labelledBy="cov-h" /> : <CoverageList m={res.data} names={names} locale={locale} t={t} labelledBy="cov-h" />}
        </>
      )}
    </section>
  );
}
