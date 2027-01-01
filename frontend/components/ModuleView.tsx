import Link from "next/link";
import type { ReactNode } from "react";
import type { Locale, Translator } from "@/lib/i18n";
import type { MessageKey } from "@/lib/i18n";
import type { ModuleDetail } from "@/lib/types";
import { fmtDate, fmtInt, na } from "@/lib/format";
import { moduleText } from "@/lib/modules-fr";
import { indicatorDefinition, indicatorName } from "@/lib/indicators-fr";
import { productText } from "@/lib/products-fr";
import { ReadinessSteps } from "./readiness/Readiness";
import { StatusChip } from "./StatusChip";

/** Shared workspaces (M7–M9): the working tools come first, then what they compose. */
const WORKSPACE_ACTIONS: Record<string, { href: string; key: string; signIn?: boolean }[]> = {
  M7: [
    { href: "/early-warning#rules-h", key: "ws.m7.rules" },
    { href: "/early-warning#ew-queue-h", key: "ws.m7.queue", signIn: true },
  ],
  M8: [
    { href: "/countries", key: "ws.m8.countries" },
    { href: "/recs", key: "ws.m8.recs" },
    { href: "/commodities", key: "ws.m8.commodities" },
    { href: "/baseline", key: "ws.m8.baseline" },
  ],
  M9: [
    { href: "/library", key: "ws.m9.library" },
    { href: "/workbench", key: "ws.m9.workbench", signIn: true },
    { href: "/decisions", key: "ws.m9.decisions", signIn: true },
  ],
};

/** Reusable page body for every module / workspace (M1–M9). */
export function ModuleView({ module: m, locale, t, hideHeader = false, children }: { module: ModuleDetail; locale: Locale; t: Translator; /** The page draws its own title (M1 dashboard). */ hideHeader?: boolean; /** The module's data, shown before its documentation. */ children?: ReactNode }) {
  const txt = moduleText(locale, m);
  const k = (key: string) => t(key as MessageKey);
  const actions = WORKSPACE_ACTIONS[m.id];
  return (
    <>
      {hideHeader ? null : (
        <div className="page-header">
          <p className="eyebrow">
            {m.id} · {txt.kind}
          </p>
          <h1>{txt.name}</h1>
          <p className="lede">
            <strong>{t("module.question")}:</strong> {txt.question}
          </p>
        </div>
      )}

      {actions ? (
        <section className="card" aria-labelledby="mod-ws">
          <h2 id="mod-ws">{t("ws.title")}</h2>
          <ul className="action-list">
            {actions.map((a) => (
              <li key={a.href}>
                <Link className="btn btn--secondary" href={a.href}>
                  {k(a.key)}
                </Link>
                {a.signIn ? <span className="small muted"> {t("ws.signInNote")}</span> : null}
              </li>
            ))}
          </ul>
          <p className="small">{k(`ws.${m.id.toLowerCase()}.composes`)}</p>
        </section>
      ) : null}

      {children}

      <section className="card" aria-labelledby="mod-about">
        <h2 id="mod-about" className="visually-hidden">
          {t("module.analysis")}
        </h2>
        <dl className="kv">
          <dt>{t("module.analysis")}</dt>
          <dd>{txt.analysis}</dd>
          <dt>{t("module.productsPlanned")}</dt>
          <dd>{txt.products}</dd>
          <dt>{t("module.cadence")}</dt>
          <dd>{txt.cadence}</dd>
          <dt>{t("module.pilot")}</dt>
          <dd>{txt.pilot}</dd>
        </dl>
      </section>

      <div className="callout callout--warning">
        <span className="callout__icon" aria-hidden="true">
          !
        </span>
        <div>
          <p className="callout__title">{t("module.minimum")}</p>
          <p>{txt.minimum}</p>
        </div>
      </div>

      <section>
        <h2 id="mod-ind">{t("module.indicators")}</h2>
        {m.indicators.length === 0 ? (
          <p className="muted">{k(`ws.${m.id.toLowerCase()}.noOwnIndicators`)}</p>
        ) : (
          <>
          <p className="small muted">{t("module.coverageDefinition")}</p>
          <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="mod-ind">
            <table className="data" aria-labelledby="mod-ind">
              <thead>
                <tr>
                  <th scope="col">{t("common.indicator")}</th>
                  <th scope="col">{t("evidence.definition")}</th>
                  <th scope="col">{t("common.unit")}</th>
                  <th scope="col" className="num">
                    {t("module.countriesWithData")}
                  </th>
                  <th scope="col">{t("common.referencePeriod")}</th>
                </tr>
              </thead>
              <tbody>
                {m.indicators.map((i) => (
                  <tr key={i.id}>
                    <th scope="row">
                      {indicatorName(locale, i.id, i.name)}
                      <br />
                      <code className="muted">{i.id}</code>
                    </th>
                    <td className="reason">{indicatorDefinition(locale, i.id, i.definition)}</td>
                    <td className="nowrap">{i.unit}</td>
                    <td className="num">
                      <StatusChip
                        kind="availability"
                        value={i.countries_with_data > 0 ? "available" : "missing"}
                        locale={locale}
                        label={`${fmtInt(i.countries_with_data, locale)} / ${fmtInt(i.countries_total ?? 54, locale)}`}
                      />
                      {i.countries_with_data > 0 ? (
                        <>
                          <br />
                          <Link className="small" href={`/evidence?indicator=${encodeURIComponent(i.id)}&availability=available`}>
                            {t("nav.evidence")}
                          </Link>{" "}
                          ·{" "}
                          <Link className="small" href={`/overview?module=${m.id}&indicator=${encodeURIComponent(i.id)}#coverage-h`}>
                            {t("module.whichCountries")}
                          </Link>
                        </>
                      ) : null}
                    </td>
                    <td className="nowrap small">
                      {i.first_period && i.last_period ? `${fmtDate(i.first_period, locale)} – ${fmtDate(i.last_period, locale)}` : na(locale)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          </>
        )}
      </section>

      <section aria-labelledby="mod-prod">
        <h2 id="mod-prod">{t("module.products")}</h2>
        {m.products.length === 0 ? (
          <p className="muted">{t("module.productsNone")}</p>
        ) : (
          <div className="grid-2">
            {m.products.map((prod) => productText(locale, prod)).map((p) => (
              <article key={p.id} className="card">
                <h3>
                  <code>{p.id}</code>{" "}
                  <StatusChip
                    kind="implemented"
                    value={p.implemented ? "implemented" : "not_implemented"}
                    locale={locale}
                    label={p.implemented ? t("module.implemented") : t("module.notImplemented")}
                  />
                </h3>
                <p>{p.question}</p>
                {p.readiness ? <ReadinessSteps r={p.readiness} locale={locale} t={t} /> : null}
                <dl className="kv small">
                  <dt>{t("common.method")}</dt>
                  <dd>{p.method}</dd>
                  <dt>{t("common.unit")}</dt>
                  <dd>{p.units}</dd>
                  <dt>{t("module.version")}</dt>
                  <dd>{p.version}</dd>
                  <dt>{t("module.failure")}</dt>
                  <dd>{p.failure_behaviour}</dd>
                </dl>
              </article>
            ))}
          </div>
        )}
      </section>

      <section>
        <h2 id="mod-ds">{t("module.datasets")}</h2>
        {m.datasets.length === 0 ? (
          <p className="muted">{t("module.datasetsNone")}</p>
        ) : (
          <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="mod-ds">
            <table className="data" aria-labelledby="mod-ds">
              <thead>
                <tr>
                  <th scope="col">{t("evidence.dataset")}</th>
                  <th scope="col">{t("module.family")}</th>
                  <th scope="col">{t("sources.adapter")}</th>
                </tr>
              </thead>
              <tbody>
                {m.datasets.map((d) => (
                  <tr key={d.id}>
                    <th scope="row">
                      {d.name}
                      <br />
                      <code className="muted">{d.id}</code>
                    </th>
                    <td>
                      <Link href={`/sources#${d.family_id}`}>{d.family_id}</Link>
                    </td>
                    <td>
                      <StatusChip kind="adapter" value={d.adapter_status} locale={locale} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
