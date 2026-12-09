import Link from "next/link";
import type { Locale, Translator } from "@/lib/i18n";
import type { ModuleDetail } from "@/lib/types";
import { fmtInt } from "@/lib/format";
import { EmptyState } from "./States";
import { StatusChip } from "./StatusChip";

const TOTAL_COUNTRIES = 54;

/** Reusable page body for every module / workspace (M1–M9). */
export function ModuleView({ module: m, locale, t }: { module: ModuleDetail; locale: Locale; t: Translator }) {
  return (
    <>
      <div className="page-header">
        <p className="eyebrow">
          {m.id} · {m.kind}
        </p>
        <h1>{m.name}</h1>
        <p className="lede">
          <strong>{t("module.question")}:</strong> {m.question}
        </p>
      </div>

      <section className="card" aria-labelledby="mod-about">
        <h2 id="mod-about" className="visually-hidden">
          {t("module.analysis")}
        </h2>
        <dl className="kv">
          <dt>{t("module.analysis")}</dt>
          <dd>{m.analysis}</dd>
          <dt>{t("module.productsPlanned")}</dt>
          <dd>{m.products_text}</dd>
          <dt>{t("module.cadence")}</dt>
          <dd>{m.cadence}</dd>
          <dt>{t("module.pilot")}</dt>
          <dd>{m.pilot}</dd>
        </dl>
      </section>

      <div className="callout callout--warning">
        <span className="callout__icon" aria-hidden="true">
          !
        </span>
        <div>
          <p className="callout__title">{t("module.minimum")}</p>
          <p>{m.minimum}</p>
        </div>
      </div>

      <section aria-labelledby="mod-ind">
        <h2 id="mod-ind">{t("module.indicators")}</h2>
        {m.indicators.length === 0 ? (
          <EmptyState>{t("module.indicatorsNone")}</EmptyState>
        ) : (
          <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="mod-ind">
            <table className="data">
              <thead>
                <tr>
                  <th scope="col">{t("common.indicator")}</th>
                  <th scope="col">{t("evidence.definition")}</th>
                  <th scope="col">{t("common.unit")}</th>
                  <th scope="col" className="num">
                    {t("module.countriesWithData")}
                  </th>
                </tr>
              </thead>
              <tbody>
                {m.indicators.map((i) => (
                  <tr key={i.id}>
                    <th scope="row">
                      {i.name}
                      <br />
                      <code className="muted">{i.id}</code>
                    </th>
                    <td className="reason">{i.definition}</td>
                    <td className="nowrap">{i.unit}</td>
                    <td className="num">
                      <StatusChip
                        kind="availability"
                        value={i.countries_with_data > 0 ? "available" : "missing"}
                        locale={locale}
                        label={`${fmtInt(i.countries_with_data, locale)} / ${TOTAL_COUNTRIES}`}
                      />
                      {i.countries_with_data > 0 ? (
                        <>
                          <br />
                          <Link className="small" href={`/evidence?indicator=${encodeURIComponent(i.id)}`}>
                            {t("nav.evidence")}
                          </Link>
                        </>
                      ) : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section aria-labelledby="mod-prod">
        <h2 id="mod-prod">{t("module.products")}</h2>
        {m.products.length === 0 ? (
          <EmptyState>{t("module.productsNone")}</EmptyState>
        ) : (
          <div className="grid-2">
            {m.products.map((p) => (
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

      <section aria-labelledby="mod-ds">
        <h2 id="mod-ds">{t("module.datasets")}</h2>
        {m.datasets.length === 0 ? (
          <EmptyState>{t("module.datasetsNone")}</EmptyState>
        ) : (
          <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="mod-ds">
            <table className="data">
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
