import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { apiGet } from "@/lib/api";
import { getI18n } from "@/lib/locale-server";
import { statusLabel, type Locale, type Translator } from "@/lib/i18n";
import type { AvailabilityMatrix, CountrySummary } from "@/lib/types";
import { EmptyState, ErrorState, LoadingState } from "@/components/States";
import { CoverageGrid, CoverageLegend, CoverageList } from "@/components/baseline/CoverageGrid";
import { AfricaMap, type MapCell } from "@/components/AfricaMap";

export const metadata: Metadata = { title: "Continental baseline" };

const MODULES = ["M1", "M2", "M3", "M4", "M5", "M6"] as const;

export default async function BaselinePage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const sp = await searchParams;
  const mod = typeof sp.module === "string" && (MODULES as readonly string[]).includes(sp.module.toUpperCase()) ? sp.module.toUpperCase() : "";
  const view = sp.view === "list" ? "list" : "grid";
  const ind = typeof sp.ind === "string" ? sp.ind : "";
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
      <Suspense key={`${mod}|${view}|${ind}`} fallback={<LoadingState label={t("state.loading")} />}>
        <Matrix mod={mod} view={view} ind={ind} locale={locale} t={t} />
      </Suspense>
    </>
  );
}

async function Matrix({ mod, view, ind, locale, t }: { mod: string; view: "grid" | "list"; ind: string; locale: Locale; t: Translator }) {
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
          <IndicatorMap m={res.data} ind={ind} mod={mod} view={view} names={names} locale={locale} t={t} />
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

const FRESH_FILL: Record<string, string> = { current: "current", stale: "stale", expired: "expired", unknown: "unknown" };

function IndicatorMap({
  m,
  ind,
  mod,
  view,
  names,
  locale,
  t,
}: {
  m: AvailabilityMatrix;
  ind: string;
  mod: string;
  view: string;
  names: Record<string, string>;
  locale: Locale;
  t: Translator;
}) {
  const indicator = m.indicators.find((i) => i.id === ind) ?? m.indicators.find((i) => i.id === "market_price") ?? m.indicators[0];
  const cells: Record<string, MapCell> = {};
  for (const c of m.cells) {
    if (c.indicator_id !== indicator.id) continue;
    const name = names[c.iso3] ?? c.iso3;
    const available = c.availability === "available";
    cells[c.iso3] = {
      fill: available ? FRESH_FILL[c.freshness] ?? "unknown" : "missing",
      title: available ? `${name}: ${statusLabel(locale, c.freshness)}${c.last ? ` · ${c.last.slice(0, 7)}` : ""}` : `${name}: ${t("map.noData")}`,
      href: `/countries/${c.iso3}`,
    };
  }
  const present = new Set(Object.values(cells).map((c) => c.fill));
  const legend = (["current", "stale", "expired", "unknown"] as const)
    .filter((f) => present.has(FRESH_FILL[f]))
    .map((f) => ({ fill: FRESH_FILL[f], label: statusLabel(locale, f) }));
  return (
    <section aria-labelledby="cov-map-h" className="card">
      <h3 id="cov-map-h" style={{ marginTop: 0 }}>
        {t("base.mapTitle")}: {indicator.name}
      </h3>
      <form className="filters" method="get" action="/baseline">
        {mod ? <input type="hidden" name="module" value={mod} /> : null}
        <input type="hidden" name="view" value={view} />
        <div className="field">
          <label htmlFor="cov-ind">{t("base.mapPick")}</label>
          <select id="cov-ind" name="ind" defaultValue={indicator.id}>
            {m.indicators.map((i) => (
              <option key={i.id} value={i.id}>
                {i.module_id} · {i.name}
              </option>
            ))}
          </select>
        </div>
        <button className="btn btn--secondary" type="submit">
          {t("common.apply")}
        </button>
      </form>
      <AfricaMap
        id="cov-map"
        title={`${t("base.mapTitle")}: ${indicator.name}`}
        description={`${t("base.mapDesc")} ${t("map.tableNote")}`}
        cells={cells}
        legend={legend}
        missingLabel={t("map.noData")}
        otherLabel={t("map.other")}
        disclaimer={t("map.disclaimer")}
      />
    </section>
  );
}
