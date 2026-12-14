import type { Metadata } from "next";
import Link from "next/link";
import { apiGet, type ApiResult } from "@/lib/api";
import { fmtDate, fmtInt } from "@/lib/format";
import type { Locale, MessageKey, Translator } from "@/lib/i18n";
import { getI18n } from "@/lib/locale-server";
import type { CountrySummary, LandingBrief, MapLayers, ModuleSummary, PriceStrip as PriceStripData, ProductStage, Publication, RecSummary, SourceFamily, WatchRule } from "@/lib/types";
import { CountryExplorer, type ExplorerCountry } from "@/components/site/CountryExplorer";
import { CompareTable } from "@/components/site/CompareTable";
import { PriceStrip } from "@/components/site/PriceStrip";
import { BriefsCarousel, FeedPanel } from "@/components/site/BriefsCarousel";
import { CountUp, RevealOnScroll } from "@/components/site/Motion";
import { StepSelector, type StepItem } from "@/components/site/StepSelector";
import { AcquisitionLine, ConnectionChip } from "@/components/readiness/Readiness";
import { Icon, type IconName } from "@/components/shell/Icon";
import { StatusChip } from "@/components/StatusChip";

export const metadata: Metadata = {
  title: { absolute: "ECA Food Security Hub" },
  description:
    "Prices, production, trade, climate, nutrition and vulnerability evidence for the 54 ECA member States, with every figure traceable to its source and reviewed before publication.",
};

const MODULES = ["M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8", "M9"];
const TRADE_COMMODITIES = ["wheat", "maize", "sorghum", "rice"];
const FAQ = [1, 2, 3, 4, 5, 6, 8, 7];
const STAGE_ORDER: ProductStage[] = ["not_implemented", "method_implemented", "inputs_available", "eligible_result", "published"];

/** Workspace modules lead with their working tool (M7–M9). */
const WORKSPACE_LEAD: Record<string, { href: string; key: string }> = {
  M7: { href: "/early-warning#rules-h", key: "ws.m7.rules" },
  M8: { href: "/countries", key: "ws.m8.countries" },
  M9: { href: "/library", key: "ws.m9.library" },
};

export default async function LandingPage() {
  const { locale, t } = await getI18n();
  const k = (key: string) => t(key as MessageKey);
  const [countries, sources, modules, pubs, recs, rules, mapLayers, priceStrip, latestBriefs] = await Promise.all([
    apiGet<CountrySummary[]>("/api/v1/countries"),
    apiGet<SourceFamily[]>("/api/v1/sources"),
    apiGet<ModuleSummary[]>("/api/v1/modules"),
    apiGet<Publication[]>("/api/v1/publications"),
    apiGet<RecSummary[]>("/api/v1/recs"),
    apiGet<WatchRule[]>("/api/v1/watch/rules"),
    apiGet<MapLayers>("/api/v1/landing/map"),
    apiGet<PriceStripData>("/api/v1/landing/prices"),
    apiGet<LandingBrief[]>("/api/v1/landing/briefs", { limit: 8 }),
  ]);
  const name = (c: { name_en: string; name_fr: string }) => (locale === "fr" ? c.name_fr : c.name_en);
  const countryList = countries.ok ? [...countries.data].sort((a, b) => name(a).localeCompare(name(b), locale)) : [];
  const families = sources.ok ? sources.data : [];
  const datasets = families.flatMap((f) => f.datasets);
  const operational = datasets.filter((d) => d.adapter_status === "operational");
  const accepted = datasets.reduce((s, d) => s + (d.observations ?? 0), 0);
  const asOf = operational.map((d) => d.last_success_at).filter((x): x is string => !!x).sort().at(-1) ?? null;
  const connectedFamilies = families.filter((f) => f.connection && ["connected", "partial"].includes(f.connection.status)).length;
  const mods = modules.ok ? modules.data : [];
  const modById = new Map(mods.map((m) => [m.id, m]));
  const stageOf = (pid: string): ProductStage | null => {
    for (const m of mods) if (m.product_stages && pid in m.product_stages) return m.product_stages[pid];
    return null;
  };
  const reached = (pid: string, stage: ProductStage) => {
    const s = stageOf(pid);
    return s !== null && STAGE_ORDER.indexOf(s) >= STAGE_ORDER.indexOf(stage);
  };
  // Affordability needs household resources; a market wage alone gives only wage terms of trade
  const affordBasis = modById.get("M3")?.product_input_basis?.purchasing_power ?? {};
  const affordText = (affordBasis.household_resource ?? 0) > 0
    ? t("prio.price.affordOk")
    : (affordBasis.wage_rate ?? 0) > 0
      ? `${t("prio.price.affordWage")} (${fmtInt(affordBasis.wage_rate ?? 0, locale)} ${t("prio.countries")})`
      : t("prio.price.affordNo");
  const recList = recs.ok ? recs.data : [];
  const regions = recList
    .map((r) => ({ code: r.code, name: locale === "fr" ? r.name_fr : r.name_en, members: r.members }))
    .sort((a, b) => a.code.localeCompare(b.code));
  const explorerCountries: ExplorerCountry[] = countryList.map((c) => ({
    iso3: c.iso3,
    name: name(c),
    is_island: c.is_island,
    available: c.indicators_available,
    total: c.indicators_total,
    current: c.indicators_current ?? 0,
    stale: c.indicators_stale ?? 0,
    unconfirmed: c.indicators_unconfirmed ?? 0,
    latest: c.latest_period_end,
    modulesWithout: c.modules_without_data ?? [],
  }));
  const layers = mapLayers.ok ? mapLayers.data.layers : null;
  const countryNames = Object.fromEntries(countryList.map((c) => [c.iso3, name(c)]));
  const published = pubs.ok ? pubs.data.filter((p) => p.status === "current") : [];

  // Countries with any available value per indicator, from the country directory's module gaps is not enough
  // here, so the M3/M4 previews read the operational datasets' own coverage.
  const ds = (id: string) => datasets.find((d) => d.id === id);
  const prices = ds("wfp-hdx-food-prices");
  const trade = ds("comtrade-annual-bilateral");
  const tradeYears = trade?.first_period && trade?.last_period
    ? range(Number(trade.first_period.slice(0, 4)), Number(trade.last_period.slice(0, 4))).reverse()
    : [];

  const kpis: Kpi[] = [
    {
      key: "countries",
      result: countries,
      value: countries.ok ? countries.data.length : null,
      label: t("kpi.countries"),
      def: t("kpi.countriesDef"),
      href: "/countries",
      asOf: null,
    },
    {
      key: "datasets",
      result: sources,
      value: sources.ok ? operational.length : null,
      label: t("kpi.datasets"),
      def: sources.ok ? `${t("kpi.datasetsDef")} ${fmtInt(datasets.length, locale)} ${t("kpi.datasetsRegistered")}` : t("kpi.datasetsDef"),
      href: "/sources?status=operational",
      asOf,
    },
    {
      key: "observations",
      result: sources,
      value: sources.ok ? accepted : null,
      label: t("kpi.observations"),
      def: t("kpi.observationsDef"),
      href: "/evidence?availability=available",
      asOf,
    },
    {
      key: "families",
      result: sources,
      value: sources.ok ? families.length : null,
      label: t("kpi.families"),
      def: sources.ok ? `${fmtInt(connectedFamilies, locale)} ${t("kpi.familiesDef")}` : t("kpi.familiesDefShort"),
      href: "/sources",
      asOf: null,
    },
  ];

  const activeRules = rules.ok ? rules.data.filter((r) => r.active).length : null;
  const steps: StepItem[] = [
    {
      key: "collect",
      title: t("land.s1.t"),
      body: t("land.s1.b"),
      artefact: t("how.s1.artefact"),
      state: sources.ok
        ? `${fmtInt(operational.length, locale)} ${t("how.s1.state")}${asOf ? ` · ${t("kpi.asOf")} ${fmtDate(asOf, locale)}` : ""}`
        : t("how.unavailable"),
      action: { label: t("how.s1.action"), href: "/sources" },
    },
    {
      key: "validate",
      title: t("land.s2.t"),
      body: t("land.s2.b"),
      artefact: t("how.s2.artefact"),
      state: sources.ok ? `${fmtInt(accepted, locale)} ${t("how.s2.state")}` : t("how.unavailable"),
      action: { label: t("how.s2.action"), href: "/evidence?availability=available" },
    },
    {
      key: "analyse",
      title: t("land.s3.t"),
      body: t("land.s3.b"),
      artefact: t("how.s3.artefact"),
      state: modules.ok ? productSummary(mods, locale, t) : t("how.unavailable"),
      action: { label: t("how.s3.action"), href: "/modules/M3", note: t("how.s3.note") },
    },
    {
      key: "review",
      title: t("land.s4.t"),
      body: t("land.s4.b"),
      artefact: t("how.s4.artefact"),
      state: t("how.s4.state"),
      action: { label: t("how.s4.action"), href: "/signin?next=%2Freview", note: t("how.signInNote") },
    },
    {
      key: "publish",
      title: t("land.s5.t"),
      body: t("land.s5.b"),
      artefact: t("how.s5.artefact"),
      state: pubs.ok ? (published.length ? `${fmtInt(published.length, locale)} ${t("how.s5.state")}` : t("how.s5.none")) : t("how.unavailable"),
      action: { label: t("how.s5.action"), href: "/library" },
    },
  ];

  return (
    <>
      <section className="hero" aria-labelledby="hero-h">
        <div className="hero__inner">
          <div className="hero__text">
            <p className="hero__eyebrow">{t("land.eyebrow")}</p>
            <h1 id="hero-h">{t("land.title")}</h1>
            <p className="hero__lede">{t("land.lede")}</p>
            <p className="hero__cta">
              <Link className="btn btn--hero" href="/overview">
                {t("land.open")} <Icon name="arrowRight" size={18} />
              </Link>
              <Link className="btn btn--hero-secondary" href="/#products">
                {t("prio.jump")}
              </Link>
            </p>
          </div>
          <div className="hero__map" id="explore">
            {countries.ok ? (
              <CountryExplorer
                countries={explorerCountries}
                layers={layers}
                regions={regions}
                title={t("land.mapTitle")}
                description={t("land.mapDesc")}
                disclaimer={t("map.disclaimer")}
              />
            ) : (
              <p className="hero__unavailable">
                {t("cx.unavailable")} <Link href="/countries">{t("nav.countries")}</Link>
              </p>
            )}
          </div>
        </div>
        <ul className="hero-stats" aria-label={t("land.stats.label")}>
          {kpis.map((s) => (
            <li key={s.key} className="hero-stats__item">
              <Link href={s.href} className="hero-stats__link">
                <span className="hero-stats__value">
                  {s.value === null ? t("kpi.unavailable") : <CountUp value={s.value}>{fmtInt(s.value, locale)}</CountUp>}
                </span>
                <span className="hero-stats__label">{s.label}</span>
              </Link>
              <span className="hero-stats__def">
                {s.value === null && !s.result.ok ? `${t("kpi.unavailableDef")} (${s.result.status ?? t("kpi.noResponse")})` : s.def}
                {s.asOf ? ` ${t("kpi.asOfStart")} ${fmtDate(s.asOf, locale)}.` : ""}
              </span>
            </li>
          ))}
        </ul>
        {priceStrip.ok ? (
          <div className="hero__strip">
            <PriceStrip data={priceStrip.data} />
          </div>
        ) : null}
      </section>
      <RevealOnScroll />

      <section id="compare" className="land-section" aria-labelledby="compare-h" tabIndex={-1}>
        <div className="land-section__head">
          <h2 id="compare-h">{t("cmp.title")}</h2>
          <p className="lede">{t("cmp.intro")}</p>
        </div>
        {layers && countries.ok ? (
          <CompareTable countries={explorerCountries} layers={layers} regions={regions} />
        ) : (
          <p className="state state--empty">{t("cmp.unavailable")}</p>
        )}
      </section>

      <section id="briefs" className="land-section land-section--alt" aria-labelledby="briefs-h" tabIndex={-1}>
        <div className="land-section__head">
          <h2 id="briefs-h">{t("br.title")}</h2>
          <p className="lede">{t("br.intro")}</p>
        </div>
        <div className="briefs-layout">
          <BriefsCarousel briefs={latestBriefs.ok ? latestBriefs.data : []} countryNames={countryNames} />
          <FeedPanel countries={countryList.map((c) => ({ iso3: c.iso3, name: name(c) }))} />
        </div>
      </section>

      <section id="products" className="land-section" aria-labelledby="prio-h">
        <div className="land-section__head">
          <h2 id="prio-h">{t("prio.title")}</h2>
          <p className="lede">{t("prio.intro")}</p>
        </div>
        <div className="prio-grid">
          <article className="prio card" aria-labelledby="prio-price-h">
            <h3 id="prio-price-h">{t("prio.price.t")}</h3>
            <p>{t("prio.price.b")}</p>
            <ul className="prio__facts small">
              <li>
                {prices?.countries_with_data ? `${t("prio.price.prices")}: ${fmtInt(prices.countries_with_data, locale)} ${t("prio.countries")}` : t("prio.price.noPrices")}
                {prices?.last_period ? ` · ${t("prio.latest")} ${fmtDate(prices.last_period, locale)}` : ""}
              </li>
              <li>
                <StatusChip
                  kind="stage"
                  value={reached("purchasing_power", "inputs_available") ? "inputs_available" : "method_implemented"}
                  locale={locale}
                  label={affordText}
                />
              </li>
              <li>{reached("price_change", "published") ? t("prio.published") : t("prio.notPublished")}</li>
            </ul>
            <form className="prio__form" method="get" action="/workbench">
              <input type="hidden" name="workflow" value="price" />
              <div className="field">
                <label htmlFor="prio-price-c">{t("common.country")}</label>
                <select id="prio-price-c" name="iso3" defaultValue="ETH">
                  {countryList.map((c) => (
                    <option key={c.iso3} value={c.iso3}>
                      {name(c)}
                    </option>
                  ))}
                </select>
              </div>
              <button className="btn" type="submit">
                {t("prio.price.start")}
              </button>
            </form>
            <p className="small muted">{t("prio.signInNote")}</p>
            <p className="small">
              <Link href="/modules/M3">{t("prio.price.explore")} →</Link>
            </p>
          </article>

          <article className="prio card" aria-labelledby="prio-supply-h">
            <h3 id="prio-supply-h">{t("prio.supply.t")}</h3>
            <p>{t("prio.supply.b")}</p>
            <ul className="prio__facts small">
              <li>
                {trade?.countries_with_data
                  ? `${t("prio.supply.trade")}: ${fmtInt(trade.countries_with_data, locale)} ${t("prio.countries")} · ${trade.first_period?.slice(0, 4)}–${trade.last_period?.slice(0, 4)}`
                  : t("prio.supply.noTrade")}
              </li>
              <li>{t("prio.supply.checks")}</li>
              <li>{reached("import_dependence", "published") ? t("prio.published") : t("prio.notPublished")}</li>
            </ul>
            <form className="prio__form" method="get" action="/workbench">
              <input type="hidden" name="workflow" value="supply" />
              <div className="field">
                <label htmlFor="prio-sup-r">{t("prio.rec")}</label>
                <select id="prio-sup-r" name="rec" defaultValue={recList.some((r) => r.code === "ECCAS") ? "ECCAS" : recList[0]?.code}>
                  {recList.map((r) => (
                    <option key={r.code} value={r.code}>
                      {r.code} · {name(r)}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="prio-sup-c">{t("common.commodity")}</label>
                <select id="prio-sup-c" name="commodity" defaultValue="wheat">
                  {TRADE_COMMODITIES.map((c) => (
                    <option key={c} value={c}>
                      {k(`crop.${c}`)}
                    </option>
                  ))}
                </select>
              </div>
              {tradeYears.length ? (
                <div className="field">
                  <label htmlFor="prio-sup-y">{t("common.year")}</label>
                  <select id="prio-sup-y" name="year" defaultValue={String(tradeYears[0])}>
                    {tradeYears.map((y) => (
                      <option key={y} value={y}>
                        {y}
                      </option>
                    ))}
                  </select>
                </div>
              ) : null}
              <button className="btn" type="submit">
                {t("prio.supply.start")}
              </button>
            </form>
            <p className="small muted">{t("prio.signInNote")}</p>
            <p className="small">
              <Link href="/modules/M4#trade-cov-section">{t("prio.supply.explore")} →</Link>
            </p>
          </article>
        </div>
      </section>

      <section id="features" className="land-section land-section--alt" aria-labelledby="features-h">
        <div className="land-section__head">
          <h2 id="features-h">{t("land.features.title")}</h2>
          <p className="lede">{t("land.features.intro")}</p>
        </div>
        <ul className="feature-grid">
          <Feature n={1} icon="globe" href="/countries" t={t}>
            <p className="feature__live">
              {countries.ok ? `${fmtInt(countries.data.length, locale)} ${t("feat.f1.live")} ${fmtInt(recList.length, locale)} ${t("feat.f1.recs")}` : t("kpi.unavailable")}
            </p>
            <p className="feature__action">
              <a href="#explore">{t("feat.f1.pick")}</a>
              {recList.length ? (
                <>
                  {" · "}
                  {recList.map((r, i) => (
                    <span key={r.code}>
                      {i > 0 ? ", " : ""}
                      <Link href={`/recs/${r.code}`}>{r.code}</Link>
                    </span>
                  ))}
                </>
              ) : null}
            </p>
          </Feature>
          <Feature n={2} icon="search" href="/evidence" t={t}>
            <p className="feature__live">
              {sources.ok ? `${fmtInt(accepted, locale)} ${t("feat.f2.live")} ${fmtInt(operational.length, locale)} ${t("feat.f2.datasets")}` : t("kpi.unavailable")}
            </p>
            <form className="feature__form" method="get" action="/evidence">
              <input type="hidden" name="availability" value="available" />
              <label className="visually-hidden" htmlFor="f2-country">
                {t("common.country")}
              </label>
              <select id="f2-country" name="iso3" defaultValue="">
                <option value="">{t("feat.allCountries")}</option>
                {countryList.map((c) => (
                  <option key={c.iso3} value={c.iso3}>
                    {name(c)}
                  </option>
                ))}
              </select>
              <button className="btn btn--secondary" type="submit">
                {t("feat.f2.go")}
              </button>
            </form>
          </Feature>
          <Feature n={3} icon="grain" href="/modules/M3" t={t}>
            <p className="feature__live">
              {prices?.countries_with_data ? `${t("prio.price.prices")}: ${fmtInt(prices.countries_with_data, locale)} ${t("prio.countries")}.` : t("prio.price.noPrices")}{" "}
              {affordText}
            </p>
            <form className="feature__form" method="get" action="/countries/go">
              <input type="hidden" name="section" value="mpp-h" />
              <label className="visually-hidden" htmlFor="f3-country">
                {t("common.country")}
              </label>
              <select id="f3-country" name="iso3" defaultValue="ETH">
                {countryList.map((c) => (
                  <option key={c.iso3} value={c.iso3}>
                    {name(c)}
                  </option>
                ))}
              </select>
              <button className="btn btn--secondary" type="submit">
                {t("feat.f3.go")}
              </button>
            </form>
          </Feature>
          <Feature n={4} icon="network" href="/modules/M4" t={t}>
            <p className="feature__live">
              {trade?.countries_with_data
                ? `${t("prio.supply.trade")}: ${fmtInt(trade.countries_with_data, locale)} ${t("prio.countries")} · ${t("prio.latest")} ${trade.last_period?.slice(0, 4)}`
                : t("prio.supply.noTrade")}
            </p>
            <form className="feature__form" method="get" action="/modules/M4">
              <label className="visually-hidden" htmlFor="f4-com">
                {t("common.commodity")}
              </label>
              <select id="f4-com" name="commodity" defaultValue="wheat">
                {TRADE_COMMODITIES.map((c) => (
                  <option key={c} value={c}>
                    {k(`crop.${c}`)}
                  </option>
                ))}
              </select>
              <button className="btn btn--secondary" type="submit">
                {t("feat.f4.go")}
              </button>
            </form>
          </Feature>
          <Feature n={5} icon="alert" href="/early-warning" t={t}>
            <p className="feature__live">
              {rules.ok ? `${fmtInt(rules.data.length, locale)} ${t("feat.f5.rules")} (${fmtInt(activeRules ?? 0, locale)} ${t("feat.f5.active")}). ${t("feat.f5.experimental")}` : t("kpi.unavailable")}
            </p>
            <p className="feature__action">
              <Link href="/early-warning#rules-h">{t("feat.f5.docs")}</Link> · <span className="muted">{t("feat.f5.queue")}</span>
            </p>
          </Feature>
          <Feature n={6} icon="check" href="/library" t={t}>
            <p className="feature__live">
              {!pubs.ok ? t("kpi.unavailable") : published.length ? `${fmtInt(published.length, locale)} ${t("feat.f6.live")}` : t("feat.f6.none")}
            </p>
            <p className="feature__action">
              <Link href="/library">{t("feat.f6.go")}</Link>
            </p>
          </Feature>
          <Feature n={7} icon="register" href="/decisions" t={t}>
            <p className="feature__live">{t("feat.f7.live")}</p>
            <p className="feature__action">
              <Link href="/signin?next=%2Fdecisions">{t("feat.f7.go")}</Link>
            </p>
          </Feature>
          <Feature n={8} icon="info" href="/#accessibility" t={t}>
            <p className="feature__live">{t("feat.f8.live")}</p>
            <p className="feature__action">
              <a href={`/?lang=${locale === "en" ? "fr" : "en"}`} hrefLang={locale === "en" ? "fr" : "en"} lang={locale === "en" ? "fr" : "en"}>
                {locale === "en" ? "Lire en français" : "Read in English"}
              </a>{" "}
              · <a href="#accessibility">{t("feat.f8.help")}</a>
            </p>
          </Feature>
        </ul>
      </section>

      <section id="modules" className="land-section" aria-labelledby="modules-h">
        <div className="land-section__head">
          <h2 id="modules-h">{t("land.modules.title")}</h2>
          <p className="lede">{t("land.modules.intro")}</p>
        </div>
        <ul className="module-grid">
          {MODULES.map((m, i) => {
            const s = modById.get(m);
            const lead = WORKSPACE_LEAD[m];
            return (
              <li key={m} className={`module-card${i >= 6 ? " module-card--workspace" : ""}`}>
                <p className="module-card__kind">
                  <span className="module-card__code">{m}</span> {i >= 6 ? t("land.modules.workspace") : t("land.modules.evidence")}
                </p>
                <h3>
                  <Link href={`/modules/${m}`}>{k(`modname.${m}`)}</Link>
                </h3>
                {lead ? (
                  <p className="module-card__action">
                    <Link className="link-arrow" href={lead.href}>
                      {k(lead.key)} →
                    </Link>
                  </p>
                ) : null}
                <p>{k(`modq.${m}`)}</p>
                <p className="module-card__live small">{s ? moduleLive(s, locale, t) : modules.ok ? "" : t("kpi.unavailable")}</p>
              </li>
            );
          })}
        </ul>
      </section>

      <section id="how" className="land-section land-section--alt" aria-labelledby="how-h">
        <div className="land-section__head">
          <h2 id="how-h">{t("land.how.title")}</h2>
          <p className="lede">{t("land.how.intro")}</p>
        </div>
        <StepSelector steps={steps} label={t("land.how.title")} stateLabel={t("how.stateLabel")} artefactLabel={t("how.artefactLabel")} />
      </section>

      <section id="data" className="land-section" aria-labelledby="data-h">
        <div className="land-section__head">
          <h2 id="data-h">{t("land.data.title")}</h2>
          <p className="lede">{t("land.data.intro")}</p>
        </div>
        {sources.ok ? (
          <ul className="source-list source-list--detail">
            {sortFamilies(families).map((f) => (
              <li key={f.id} className="source-list__item">
                <details className="source-detail">
                  <summary>
                    <span className="source-list__name">{f.name}</span>
                    {f.connection ? <ConnectionChip c={f.connection} locale={locale} t={t} /> : null}
                  </summary>
                  <SourceDetail f={f} locale={locale} t={t} />
                </details>
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted">
            {t("land.data.unavailable")} ({sources.status ?? t("kpi.noResponse")})
          </p>
        )}
        <p>
          <Link className="link-arrow" href="/sources">
            {t("land.data.all")} <Icon name="arrowRight" size={16} />
          </Link>
        </p>
      </section>

      <section className="land-section land-section--alt" aria-labelledby="principles-h">
        <div className="land-section__head">
          <h2 id="principles-h">{t("land.principles.title")}</h2>
        </div>
        <ul className="principles">
          {[1, 2, 3, 4].map((n) => (
            <li key={n} className="principle">
              <h3>{k(`land.p${n}.t`)}</h3>
              <p>{k(`land.p${n}.b`)}</p>
            </li>
          ))}
        </ul>
      </section>

      <section className="land-section" aria-labelledby="roles-h">
        <div className="land-section__head">
          <h2 id="roles-h">{t("land.roles.title")}</h2>
        </div>
        <ul className="roles">
          {[1, 2, 3, 4, 5].map((n) => (
            <li key={n} className="role-card">
              <h3>{k(`land.r${n}.t`)}</h3>
              <p>{k(`land.r${n}.b`)}</p>
            </li>
          ))}
        </ul>
      </section>

      <section id="faq" className="land-section land-section--alt" aria-labelledby="faq-h">
        <div className="land-section__head">
          <h2 id="faq-h">{t("land.faq.title")}</h2>
        </div>
        <div className="faq">
          {FAQ.map((n) => (
            <details key={n} className="faq__item" id={n === 8 ? "accessibility" : undefined}>
              <summary>{k(`land.q${n}`)}</summary>
              <p>{k(`land.a${n}`)}</p>
            </details>
          ))}
        </div>
      </section>

      <section className="cta-band" aria-labelledby="cta-h">
        <h2 id="cta-h">{t("land.cta.title")}</h2>
        <p>{t("land.cta.body")}</p>
        <p className="hero__cta">
          <Link className="btn btn--hero" href="/overview">
            {t("land.open")} <Icon name="arrowRight" size={18} />
          </Link>
          <Link className="btn btn--hero-secondary" href="/countries">
            {t("nav.countries")}
          </Link>
          <Link className="btn btn--hero-secondary" href="/evidence">
            {t("nav.evidence")}
          </Link>
        </p>
      </section>
    </>
  );
}

interface Kpi {
  key: string;
  result: ApiResult<unknown>;
  value: number | null;
  label: string;
  def: string;
  href: string;
  asOf: string | null;
}

function range(a: number, b: number): number[] {
  if (!Number.isFinite(a) || !Number.isFinite(b) || b < a) return [];
  return Array.from({ length: b - a + 1 }, (_, i) => a + i);
}

function Feature({ n, icon, href, t, children }: { n: number; icon: IconName; href: string; t: Translator; children: React.ReactNode }) {
  return (
    <li className="feature">
      <span className="feature__icon">
        <Icon name={icon} size={22} />
      </span>
      <h3>
        <Link href={href}>{t(`land.f${n}.t` as MessageKey)}</Link>
      </h3>
      <p>{t(`land.f${n}.b` as MessageKey)}</p>
      {children}
    </li>
  );
}

const CONNECTION_ORDER = ["connected", "partial", "sample-verified", "blocked", "planned"];
function sortFamilies(fams: SourceFamily[]): SourceFamily[] {
  return [...fams].sort(
    (a, b) =>
      CONNECTION_ORDER.indexOf(a.connection?.status ?? "planned") - CONNECTION_ORDER.indexOf(b.connection?.status ?? "planned") ||
      a.name.localeCompare(b.name),
  );
}

function SourceDetail({ f, locale, t }: { f: SourceFamily; locale: Locale; t: Translator }) {
  const concrete = f.datasets.filter((d) => !d.id.endsWith("-planned"));
  return (
    <div className="source-detail__body small">
      <p>
        <AcquisitionLine f={f} locale={locale} t={t} />
      </p>
      {f.connection ? (
        <ul className="family__components">
          {f.connection.components.map((c) => (
            <li key={c.key}>
              <StatusChip kind="adapter" value={c.status} locale={locale} label={t(`sources.status.${c.status === "sample-verified" ? "sample" : c.status}` as MessageKey)} />{" "}
              {locale === "fr" ? c.name_fr : c.name_en}
            </li>
          ))}
        </ul>
      ) : null}
      {concrete.length ? (
        <dl className="kv">
          {concrete.map((d) => (
            <div key={d.id} className="source-detail__ds">
              <dt>
                <Link href={`/sources#ds-${d.id}`}>{d.name}</Link>
              </dt>
              <dd>
                {d.original_provider ?? "—"}
                {d.distributing_platform && d.distributing_platform !== d.original_provider ? ` · ${t("sources.distributedBy")} ${d.distributing_platform}` : ""}
                <br />
                {d.countries_with_data
                  ? `${fmtInt(d.countries_with_data, locale)} ${t("sources.countries")} · ${fmtDate(d.first_period ?? null, locale)} – ${fmtDate(d.last_period ?? null, locale)}`
                  : t("sources.noCoverage")}
                <br />
                {t("common.licence")}: {d.license ?? "—"} · {t("sources.redistribution")}: {d.redistribution ?? "—"}
                {d.blocked_reason ? (
                  <>
                    <br />
                    {t("sources.blocked")}: {d.blocked_reason}
                  </>
                ) : null}
                {d.observations > 0 ? (
                  <>
                    <br />
                    <Link href={`/evidence?dataset_id=${encodeURIComponent(d.id)}&availability=available`}>
                      {fmtInt(d.observations, locale)} {t("sources.acceptedValues").toLowerCase()} →
                    </Link>
                  </>
                ) : null}
              </dd>
            </div>
          ))}
        </dl>
      ) : (
        <p className="muted">{t("conn.noDataset")}</p>
      )}
      <p>
        <Link href={`/sources#${f.id}`}>{t("sources.openFamily")} →</Link>
      </p>
    </div>
  );
}

function moduleLive(m: ModuleSummary, locale: Locale, t: Translator): string {
  const parts: string[] = [];
  if (m.coverage && m.coverage.indicators_total > 0) {
    parts.push(
      `${fmtInt(m.coverage.indicators_with_data, locale)}/${fmtInt(m.coverage.indicators_total, locale)} ${t("modcard.indicators")}` +
        (m.coverage.latest_period_end
          ? ` · ${t("prio.latest")} ${fmtDate(m.coverage.latest_period_end, locale)}` +
            (m.coverage.latest_period_end > new Date().toISOString().slice(0, 10) ? ` (${t("fresh.future_dated")})` : "")
          : ""),
    );
  } else {
    parts.push(t("modcard.composes"));
  }
  const stages = Object.values(m.product_stages ?? {});
  if (stages.length) {
    const withInputs = stages.filter((s) => STAGE_ORDER.indexOf(s) >= STAGE_ORDER.indexOf("inputs_available")).length;
    const pub = stages.filter((s) => s === "published").length;
    parts.push(`${fmtInt(stages.length, locale)} ${t("modcard.methods")} · ${fmtInt(withInputs, locale)} ${t("modcard.withInputs")} · ${fmtInt(pub, locale)} ${t("modcard.published")}`);
  }
  return parts.join(". ");
}

function productSummary(mods: ModuleSummary[], locale: Locale, t: Translator): string {
  const stages = mods.flatMap((m) => Object.values(m.product_stages ?? {}));
  const withInputs = stages.filter((s) => STAGE_ORDER.indexOf(s) >= STAGE_ORDER.indexOf("inputs_available")).length;
  const results = stages.filter((s) => STAGE_ORDER.indexOf(s) >= STAGE_ORDER.indexOf("eligible_result")).length;
  return `${fmtInt(stages.length, locale)} ${t("modcard.methods")} · ${fmtInt(withInputs, locale)} ${t("modcard.withInputs")} · ${fmtInt(results, locale)} ${t("how.s3.state")}`;
}
