import { Fragment } from "react";
import type { Metadata } from "next";
import Link from "next/link";
import { apiGet, type ApiResult } from "@/lib/api";
import { fmtDate, fmtInt } from "@/lib/format";
import { LOCALES, LOCALE_NAMES, placeName, type Locale, type MessageKey, type Translator } from "@/lib/i18n";
import { getI18n } from "@/lib/locale-server";
import { groupOptions } from "@/lib/country-groups";
import type { CountryGroups, CountrySummary, MapLayers, ModuleSummary, PriceStrip as PriceStripData, ProductStage, Publication, RecSummary, SourceFamily, WatchRule } from "@/lib/types";
import { CountryExplorer, type ExplorerCountry } from "@/components/site/CountryExplorer";
import { PriceStrip } from "@/components/site/PriceStrip";
import { CountUp, RevealOnScroll } from "@/components/site/Motion";
import { OpenOnHash } from "@/components/site/OpenOnHash";
import { StepSelector, type StepItem } from "@/components/site/StepSelector";
import { Icon, type IconName } from "@/components/shell/Icon";

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getI18n();
  return { title: { absolute: t("app.title") }, description: t("land.lede") };
}

const MODULES = ["M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8", "M9"];
const TRADE_COMMODITIES = ["wheat", "maize", "sorghum", "rice"];
const FAQ = [1, 2, 3, 4, 5, 6, 8, 7];
const STAGE_ORDER: ProductStage[] = ["not_implemented", "method_implemented", "inputs_available", "eligible_result", "published"];

/** Where each principle can be seen in the platform, and where each role starts. */
const PRINCIPLE_LINKS = ["/evidence?availability=available", "/overview", "/#how", "/#faq-ai"];
const ROLE_LINKS = ["/overview", "/signin?next=%2Fworkbench", "/signin?next=%2Freview", "/signin?next=%2Freview", "/signin?next=%2Fadmin"];

/** Workspace modules lead with their working tool (M7–M9). */
const WORKSPACE_LEAD: Record<string, { href: string; key: string }> = {
  M7: { href: "/early-warning#rules-h", key: "ws.m7.rules" },
  M8: { href: "/countries", key: "ws.m8.countries" },
  M9: { href: "/library", key: "ws.m9.library" },
};

export default async function LandingPage() {
  const { locale, t } = await getI18n();
  const k = (key: string) => t(key as MessageKey);
  const [countries, sources, modules, pubs, recs, rules, mapLayers, priceStrip, groupData] = await Promise.all([
    apiGet<CountrySummary[]>("/api/v1/countries"),
    apiGet<SourceFamily[]>("/api/v1/sources"),
    apiGet<ModuleSummary[]>("/api/v1/modules"),
    apiGet<Publication[]>("/api/v1/publications"),
    apiGet<RecSummary[]>("/api/v1/recs"),
    apiGet<WatchRule[]>("/api/v1/watch/rules"),
    apiGet<MapLayers>("/api/v1/landing/map"),
    apiGet<PriceStripData>("/api/v1/landing/prices"),
    apiGet<CountryGroups>("/api/v1/country-groups"),
  ]);
  const name = (c: { name_en: string; name_fr: string }) => placeName(locale, c.name_en, c.name_fr);
  const countryList = countries.ok ? [...countries.data].sort((a, b) => name(a).localeCompare(name(b), locale)) : [];
  const families = sources.ok ? sources.data : [];
  const datasets = families.flatMap((f) => f.datasets);
  const operational = datasets.filter((d) => d.adapter_status === "operational");
  const accepted = datasets.reduce((s, d) => s + (d.observations ?? 0), 0);
  const asOf = operational.map((d) => d.last_success_at).filter((x): x is string => !!x).sort().at(-1) ?? null;
  const connectedFamilies = families.filter((f) => f.connection && ["connected", "partial"].includes(f.connection.status)).length;
  const mods = modules.ok ? modules.data : [];
  const modById = new Map(mods.map((m) => [m.id, m]));
  // Affordability needs household resources; a market wage alone gives only wage terms of trade
  const affordBasis = modById.get("M3")?.product_input_basis?.purchasing_power ?? {};
  const affordText = (affordBasis.household_resource ?? 0) > 0
    ? t("prio.price.affordOk")
    : (affordBasis.wage_rate ?? 0) > 0
      ? `${t("prio.price.affordWage")} (${fmtInt(affordBasis.wage_rate ?? 0, locale)} ${t("prio.countries")})`
      : t("prio.price.affordNo");
  // The M3/M4 feature cards read the operational datasets' own coverage.
  const ds = (id: string) => datasets.find((d) => d.id === id);
  const prices = ds("wfp-hdx-food-prices");
  const trade = ds("comtrade-annual-bilateral");
  const recList = recs.ok ? recs.data : [];
  // Region filter: the ECA groupings (SROs, RECs, other ECAStats classifications), not the REC pages' dated lists.
  const groups = groupData.ok ? groupOptions(groupData.data, locale) : null;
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
  const published = pubs.ok ? pubs.data.filter((p) => p.status === "current") : [];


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
            </p>
            <ul className="hero-stats hero-stats--side" aria-label={t("land.stats.label")}>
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
          </div>
          <div className="hero__map" id="explore">
            {countries.ok ? (
              <CountryExplorer
                countries={explorerCountries}
                layers={layers}
                groups={groups}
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
        {priceStrip.ok ? (
          <div className="hero__strip">
            <PriceStrip data={priceStrip.data} />
          </div>
        ) : null}
      </section>
      <RevealOnScroll />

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
              {LOCALES.filter((l) => l !== locale).map((l) => (
                <Fragment key={l}>
                  <a href={`/?lang=${l}`} hrefLang={l} lang={l}>
                    {LOCALE_NAMES[l]}
                  </a>{" "}
                  ·{" "}
                </Fragment>
              ))}
              <a href="#accessibility">{t("feat.f8.help")}</a>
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
              <li key={m} className={`module-card linkcard${i >= 6 ? " module-card--workspace" : ""}`}>
                <p className="module-card__kind">
                  <span className="module-card__code">{m}</span> {i >= 6 ? t("land.modules.workspace") : t("land.modules.evidence")}
                </p>
                <h3>
                  <Link className="linkcard__link" href={`/modules/${m}`}>
                    {k(`modname.${m}`)}
                    {"\u00a0"}
                  <span className="linkcard__arrow" aria-hidden="true">→</span>
                  </Link>
                </h3>
                {lead ? (
                  <p className="module-card__action">
                    <Link className="link-arrow" href={lead.href}>
                      {k(lead.key)} <span className="dir-arrow" aria-hidden="true">→</span>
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

      <section className="land-section land-section--alt" aria-labelledby="principles-h">
        <div className="land-section__head">
          <h2 id="principles-h">{t("land.principles.title")}</h2>
        </div>
        <ul className="principles">
          {PRINCIPLE_LINKS.map((href, i) => (
            <li key={href} className="principle linkcard">
              <h3>{k(`land.p${i + 1}.t`)}</h3>
              <p>{k(`land.p${i + 1}.b`)}</p>
              <p className="linkcard__go">
                <Link className="linkcard__link" href={href}>
                  {k(`land.p${i + 1}.go`)}
                  {"\u00a0"}
                  <span className="linkcard__arrow" aria-hidden="true">→</span>
                </Link>
              </p>
            </li>
          ))}
        </ul>
      </section>

      <section className="land-section" aria-labelledby="roles-h">
        <div className="land-section__head">
          <h2 id="roles-h">{t("land.roles.title")}</h2>
        </div>
        <ul className="roles">
          {ROLE_LINKS.map((href, i) => (
            <li key={i} className="role-card linkcard">
              <h3>{k(`land.r${i + 1}.t`)}</h3>
              <p>{k(`land.r${i + 1}.b`)}</p>
              <p className="linkcard__go">
                <Link className="linkcard__link" href={href}>
                  {k(`land.r${i + 1}.go`)}
                  {"\u00a0"}
                  <span className="linkcard__arrow" aria-hidden="true">→</span>
                </Link>
              </p>
            </li>
          ))}
        </ul>
      </section>

      <section id="faq" className="land-section land-section--alt" aria-labelledby="faq-h">
        {/* One closed block keeps the page short; OpenOnHash opens it for #faq, #faq-ai and #accessibility. */}
        <details className="faq-block">
          <summary>
            <h2 id="faq-h">
              {t("land.faq.title")} <span className="faq-block__count">({FAQ.length})</span>
            </h2>
          </summary>
          <div className="faq">
            {FAQ.map((n) => (
              <details key={n} className="faq__item" id={n === 8 ? "accessibility" : n === 4 ? "faq-ai" : undefined}>
                <summary>{k(`land.q${n}`)}</summary>
                <p>{k(`land.a${n}`)}</p>
              </details>
            ))}
          </div>
        </details>
        <OpenOnHash />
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

function Feature({ n, icon, href, t, children }: { n: number; icon: IconName; href: string; t: Translator; children: React.ReactNode }) {
  return (
    <li className="feature linkcard">
      <span className="feature__icon">
        <Icon name={icon} size={22} />
      </span>
      <h3>
        <Link className="linkcard__link" href={href}>
          {t(`land.f${n}.t` as MessageKey)}
          {"\u00a0"}
                  <span className="linkcard__arrow" aria-hidden="true">→</span>
        </Link>
      </h3>
      <p>{t(`land.f${n}.b` as MessageKey)}</p>
      {children}
    </li>
  );
}

/** The words beside a latest period that runs past today: only a real projection is called one. */
const aheadLabel = (kind?: string | null): MessageKey =>
  kind === "projection" ? "fresh.projection" : kind === "forecast" ? "fresh.forecast" : kind === "consensus_classification" ? "fresh.running" : "fresh.future_dated";

function moduleLive(m: ModuleSummary, locale: Locale, t: Translator): string {
  const parts: string[] = [];
  if (m.coverage && m.coverage.indicators_total > 0) {
    parts.push(
      `${fmtInt(m.coverage.indicators_with_data, locale)}/${fmtInt(m.coverage.indicators_total, locale)} ${t("modcard.indicators")}` +
        (m.coverage.latest_period_end
          ? ` · ${t("prio.latest")} ${fmtDate(m.coverage.latest_period_end, locale)}` +
            (m.coverage.latest_period_end > new Date().toISOString().slice(0, 10) ? ` (${t(aheadLabel(m.coverage.latest_period_type))})` : "")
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
