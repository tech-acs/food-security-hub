import type { Metadata } from "next";
import Link from "next/link";
import { apiGet } from "@/lib/api";
import { fmtInt } from "@/lib/format";
import type { MessageKey } from "@/lib/i18n";
import { getI18n } from "@/lib/locale-server";
import type { CountrySummary, SourceFamily } from "@/lib/types";
import { HeroMap } from "@/components/site/HeroMap";
import { Icon, type IconName } from "@/components/shell/Icon";

export const metadata: Metadata = {
  title: { absolute: "ECA Food Security Hub" },
  description:
    "Prices, production, trade, climate, nutrition and vulnerability evidence for the 54 ECA member States, turned into reviewed, traceable policy briefs.",
};

const FEATURES: { n: number; icon: IconName; href: string }[] = [
  { n: 1, icon: "globe", href: "/countries" },
  { n: 2, icon: "search", href: "/evidence" },
  { n: 3, icon: "grain", href: "/modules/M3" },
  { n: 4, icon: "network", href: "/modules/M4" },
  { n: 5, icon: "alert", href: "/early-warning" },
  { n: 6, icon: "check", href: "/library" },
  { n: 7, icon: "register", href: "/decisions" },
  { n: 8, icon: "info", href: "/#faq" },
];
const MODULES = ["M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8", "M9"];
const STEPS = [1, 2, 3, 4, 5];
const FAQ = [1, 2, 3, 4, 5, 6, 7];

export default async function LandingPage() {
  const { locale, t } = await getI18n();
  const k = (key: string) => t(key as MessageKey);
  const [countries, sources] = await Promise.all([
    apiGet<CountrySummary[]>("/api/v1/countries"),
    apiGet<SourceFamily[]>("/api/v1/sources"),
  ]);
  const names = Object.fromEntries((countries.ok ? countries.data : []).map((c) => [c.iso3, locale === "fr" ? c.name_fr : c.name_en]));
  const families = sources.ok ? sources.data : [];
  const datasets = families.flatMap((f) => f.datasets);
  const collecting = (f: SourceFamily) => f.datasets.some((d) => d.adapter_status === "operational");
  const sortedFamilies = [...families].sort((a, b) => Number(collecting(b)) - Number(collecting(a)) || a.name.localeCompare(b.name));
  const stats = [
    { value: countries.ok ? countries.data.length : 54, label: t("land.stats.countries") },
    sources.ok ? { value: datasets.reduce((s, d) => s + (d.observations ?? 0), 0), label: t("land.stats.observations") } : null,
    sources.ok ? { value: datasets.filter((d) => d.adapter_status === "operational").length, label: t("land.stats.datasets") } : null,
    sources.ok ? { value: families.length, label: t("land.stats.sources") } : null,
  ].filter((x): x is { value: number; label: string } => !!x);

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
              <Link className="btn btn--hero-secondary" href="/#features">
                {t("land.nav.features")}
              </Link>
            </p>
          </div>
          <div className="hero__map">
            <HeroMap names={names} title={t("land.mapTitle")} description={t("land.mapDesc")} />
          </div>
        </div>
        <dl className="hero-stats" aria-label={t("land.stats.label")}>
          {stats.map((s) => (
            <div key={s.label} className="hero-stats__item">
              <dt>{s.label}</dt>
              <dd>{fmtInt(s.value, locale)}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section id="features" className="land-section" aria-labelledby="features-h">
        <div className="land-section__head">
          <h2 id="features-h">{t("land.features.title")}</h2>
          <p className="lede">{t("land.features.intro")}</p>
        </div>
        <ul className="feature-grid">
          {FEATURES.map((f) => (
            <li key={f.n} className="feature">
              <span className="feature__icon">
                <Icon name={f.icon} size={22} />
              </span>
              <h3>
                <Link href={f.href}>{k(`land.f${f.n}.t`)}</Link>
              </h3>
              <p>{k(`land.f${f.n}.b`)}</p>
            </li>
          ))}
        </ul>
      </section>

      <section id="modules" className="land-section land-section--alt" aria-labelledby="modules-h">
        <div className="land-section__head">
          <h2 id="modules-h">{t("land.modules.title")}</h2>
          <p className="lede">{t("land.modules.intro")}</p>
        </div>
        <ul className="module-grid">
          {MODULES.map((m, i) => (
            <li key={m} className={`module-card${i >= 6 ? " module-card--workspace" : ""}`}>
              <p className="module-card__kind">
                <span className="module-card__code">{m}</span> {i >= 6 ? t("land.modules.workspace") : t("land.modules.evidence")}
              </p>
              <h3>
                <Link href={`/modules/${m}`}>{k(`modname.${m}`)}</Link>
              </h3>
              <p>{k(`modq.${m}`)}</p>
            </li>
          ))}
        </ul>
      </section>

      <section id="how" className="land-section" aria-labelledby="how-h">
        <div className="land-section__head">
          <h2 id="how-h">{t("land.how.title")}</h2>
          <p className="lede">{t("land.how.intro")}</p>
        </div>
        <ol className="steps">
          {STEPS.map((n) => (
            <li key={n} className="step">
              <span className="step__n" aria-hidden="true">
                {n}
              </span>
              <h3>{k(`land.s${n}.t`)}</h3>
              <p>{k(`land.s${n}.b`)}</p>
            </li>
          ))}
        </ol>
      </section>

      <section id="data" className="land-section land-section--alt" aria-labelledby="data-h">
        <div className="land-section__head">
          <h2 id="data-h">{t("land.data.title")}</h2>
          <p className="lede">{t("land.data.intro")}</p>
        </div>
        {sources.ok ? (
          <ul className="source-list">
            {sortedFamilies.map((f) => (
              <li key={f.id} className="source-list__item">
                <span className="source-list__name">{f.name}</span>
                <span className={`source-pill${collecting(f) ? " source-pill--live" : ""}`}>
                  <span aria-hidden="true">{collecting(f) ? "●" : "○"} </span>
                  {collecting(f) ? t("land.data.live") : t("land.data.planned")}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted">{t("land.data.unavailable")}</p>
        )}
        <p>
          <Link className="link-arrow" href="/sources">
            {t("land.data.all")} <Icon name="arrowRight" size={16} />
          </Link>
        </p>
      </section>

      <section className="land-section" aria-labelledby="principles-h">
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

      <section className="land-section land-section--alt" aria-labelledby="roles-h">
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

      <section id="faq" className="land-section" aria-labelledby="faq-h">
        <div className="land-section__head">
          <h2 id="faq-h">{t("land.faq.title")}</h2>
        </div>
        <div className="faq">
          {FAQ.map((n) => (
            <details key={n} className="faq__item">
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
