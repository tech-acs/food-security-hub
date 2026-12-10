import Link from "next/link";
import { Suspense } from "react";
import type { Locale, Translator } from "@/lib/i18n";
import { apiGet } from "@/lib/api";
import { getI18n } from "@/lib/locale-server";
import { fmtDate, fmtDateTime, fmtInt } from "@/lib/format";
import type { AvailabilityMatrix, CountrySummary, ModuleSummary, OverviewData, Publication, SourceFamily } from "@/lib/types";
import { getServerToken } from "@/lib/auth-server";
import { OverviewInsights } from "@/components/overview/Insights";
import { ErrorState, EmptyState, LoadingState } from "@/components/States";
import { StatusChip } from "@/components/StatusChip";
import { EvidencePanel } from "@/components/EvidencePanel";

export default async function OverviewPage() {
  const { locale, t } = await getI18n();
  const token = await getServerToken();
  const [countries, sources, modules, pubs, overview] = await Promise.all([
    apiGet<CountrySummary[]>("/api/v1/countries"),
    apiGet<SourceFamily[]>("/api/v1/sources"),
    apiGet<ModuleSummary[]>("/api/v1/modules"),
    apiGet<Publication[]>("/api/v1/publications"),
    apiGet<OverviewData>("/api/v1/overview", { locale }, token),
  ]);

  const datasets = sources.ok ? sources.data.flatMap((f) => f.datasets.map((d) => ({ ...d, family_id: f.id }))) : [];
  const operational = datasets.filter((d) => d.adapter_status === "operational");
  const totalObs = datasets.reduce((s, d) => s + (d.observations ?? 0), 0);
  const lastSuccess = datasets
    .map((d) => d.last_success_at)
    .filter((x): x is string => !!x)
    .sort()
    .at(-1);
  const runs = datasets
    .filter((d) => d.last_run)
    .sort((a, b) => (b.last_run!.started_at > a.last_run!.started_at ? 1 : -1));

  return (
    <>
      <div className="page-header">
        <p className="eyebrow">ECA · M1–M9</p>
        <h1>{t("overview.title")}</h1>
        <p className="lede">{t("app.tagline")}.</p>
      </div>

      <div className="with-panel">
        <section aria-labelledby="stats-h">
          <h2 id="stats-h" className="visually-hidden">
            {t("overview.title")}
          </h2>
          <div className="stat-grid">
            <div className="stat">
              {countries.ok ? (
                <p className="stat__value">{fmtInt(countries.data.length, locale)}</p>
              ) : (
                <ErrorState t={t} status={countries.status} message={countries.message} />
              )}
              <p className="stat__label">{t("overview.countries")}</p>
              <p className="stat__meta">
                {t("common.unit")}: {locale === "fr" ? "pays" : "countries"} · GET /api/v1/countries
              </p>
            </div>
            <div className="stat">
              {sources.ok ? (
                <p className="stat__value">{fmtInt(operational.length, locale)}</p>
              ) : (
                <ErrorState t={t} status={sources.status} message={sources.message} />
              )}
              <p className="stat__label">{t("overview.operational")}</p>
              <p className="stat__meta">
                {t("common.unit")}: {locale === "fr" ? "jeux de données" : "datasets"}
                {sources.ok ? ` (${operational.map((d) => d.id).join(", ") || t("common.none")})` : ""} ·{" "}
                {fmtInt(datasets.length, locale)} {locale === "fr" ? "catalogués" : "catalogued"}
              </p>
            </div>
            <div className="stat">
              {sources.ok ? (
                <p className="stat__value">{fmtInt(totalObs, locale)}</p>
              ) : (
                <ErrorState t={t} status={sources.status} message={sources.message} />
              )}
              <p className="stat__label">{t("overview.observations")}</p>
              <p className="stat__meta">
                {t("common.unit")}: {locale === "fr" ? "observations" : "observations"} · {t("common.referencePeriod")}:{" "}
                {locale === "fr" ? "au" : "as of"} {fmtDate(lastSuccess ?? null, locale)}
              </p>
            </div>
          </div>
        </section>
        <EvidencePanel
          t={t}
          unit={locale === "fr" ? "Décomptes (pays, jeux de données, observations)" : "Counts (countries, datasets, observations)"}
          period={`${locale === "fr" ? "Au dernier succès d'ingestion" : "As of last successful ingestion"}: ${fmtDateTime(lastSuccess ?? null, locale)}`}
          source={
            <>
              FSH API: <code>/api/v1/countries</code>, <code>/api/v1/sources</code>
            </>
          }
          method={locale === "fr" ? "Somme des observations acceptées par jeu de données" : "Sum of accepted observations per dataset"}
          status={operational.map((d) => (
            <StatusChip key={d.id} kind="adapter" value={d.adapter_status} locale={locale} label={`${d.id}: ${d.adapter_status}`} />
          ))}
        />
      </div>

      {overview.ok ? <OverviewInsights data={overview.data} t={t} locale={locale} /> : null}

      <section className="card" aria-labelledby="briefs-h">
        <h2 id="briefs-h">{t("overview.briefs")}</h2>
        {!pubs.ok ? (
          <ErrorState t={t} status={pubs.status} message={pubs.message} />
        ) : pubs.data.length === 0 ? (
          <div className="callout callout--info">
            <span className="callout__icon" aria-hidden="true">
              ○
            </span>
            <div>
              <p className="callout__title">{t("overview.briefsNone")}</p>
              <p>{t("overview.briefsBody")}</p>
            </div>
          </div>
        ) : (
          <>
            <ul className="checklist">
              {pubs.data.slice(0, 5).map((p) => (
                <li key={p.id}>
                  <StatusChip kind="publication" value={p.status} locale={locale} label={t(`pubkind.${p.kind}` as "pubkind.original")} />
                  <span>
                    <Link href={`/briefs/${p.brief_id}`}>{p.brief_title ?? p.brief_id}</Link>{" "}
                    <span className="small muted">
                      v{p.brief_version} · {fmtDate(p.published_at, locale)}
                    </span>
                  </span>
                </li>
              ))}
            </ul>
            <p className="small">
              <Link href="/library">{t("overview.libraryLink")}</Link>
            </p>
          </>
        )}
      </section>

      <div className="grid-2">
        <section className="card" aria-labelledby="gaps-h">
          <h2 id="gaps-h">{t("overview.gaps")}</h2>
          <p className="muted small">{t("overview.gapsIntro")}</p>
          <p className="small">
            <Link href="/baseline">{t("cov.title")} →</Link> · <Link href="/early-warning">{t("ew.title")} →</Link>
          </p>
          <Suspense fallback={<LoadingState label={t("state.loading")} />}>
            <CoverageGaps locale={locale} t={t} />
          </Suspense>
        </section>

        <section className="card" aria-labelledby="ingest-h">
          <h2 id="ingest-h">{t("overview.ingestion")}</h2>
          {!sources.ok ? (
            <ErrorState t={t} status={sources.status} message={sources.message} />
          ) : runs.length === 0 ? (
            <EmptyState>{locale === "fr" ? "Aucune ingestion n'a encore été exécutée." : "No ingestion has run yet."}</EmptyState>
          ) : (
            <ul className="checklist">
              {runs.map((d) => (
                <li key={d.id}>
                  <StatusChip kind="run" value={d.last_run!.status} locale={locale} />
                  <span>
                    <strong>{d.id}</strong> ({d.family_id}) · {t("admin.scope")}: {d.last_run!.scope}
                    <br />
                    <span className="small muted">
                      {t("overview.lastRun")}: {fmtDateTime(d.last_run!.started_at, locale)} · {t("overview.lastSuccess")}:{" "}
                      {fmtDateTime(d.last_success_at, locale)} · {fmtInt(d.observations, locale)} {t("common.observations").toLowerCase()}
                    </span>
                  </span>
                </li>
              ))}
            </ul>
          )}
          <p className="small">
            <Link href="/sources">{t("nav.sources")} →</Link>
          </p>
        </section>
      </div>

      <section aria-labelledby="mods-h">
        <h2 id="mods-h">{t("overview.modules")}</h2>
        {!modules.ok ? (
          <ErrorState t={t} status={modules.status} message={modules.message} />
        ) : (
          <ul className="module-cards">
            {modules.data.map((m) => (
              <li key={m.id}>
                <Link href={`/modules/${m.id}`}>
                  <span className="module-id">{m.id}</span>
                  <strong>{m.name}</strong>
                  <span className="module-kind">{m.kind}</span>
                  <span className="small muted">{m.question}</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}

/** Coverage gaps from the availability matrix (slow endpoint: streamed behind Suspense). */
async function CoverageGaps({ locale, t }: { locale: Locale; t: Translator }) {
  const matrix = await apiGet<AvailabilityMatrix>("/api/v1/availability-matrix");
  const gapRows = matrix.ok
    ? matrix.data.indicators.map((ind) => {
        const cells = matrix.data.cells.filter((c) => c.indicator_id === ind.id);
        const withData = cells.filter((c) => c.availability === "available");
        const latest = withData.map((c) => c.last).filter((x): x is string => !!x).sort().at(-1) ?? null;
        return { ...ind, withData: withData.length, missing: cells.length - withData.length, total: cells.length, latest };
      })
    : [];
  const countriesWithNothing = matrix.ok
    ? matrix.data.countries.filter((c) =>
        matrix.data.cells.every((cell) => cell.iso3 !== c.iso3 || cell.availability !== "available"),
      ).length
    : null;

  return (
    <>
          {!matrix.ok ? (
            <ErrorState t={t} status={matrix.status} message={matrix.message} />
          ) : gapRows.length === 0 ? (
            <EmptyState>{t("state.empty")}</EmptyState>
          ) : (
            <>
              <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="gaps-h">
                <table className="data">
                  <thead>
                    <tr>
                      <th scope="col">{t("common.indicator")}</th>
                      <th scope="col">{t("common.module")}</th>
                      <th scope="col" className="num">
                        {t("overview.withData")}
                      </th>
                      <th scope="col" className="num">
                        {t("overview.missing")}
                      </th>
                      <th scope="col">{t("countries.latest")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {gapRows
                      .slice()
                      .sort((a, b) => b.missing - a.missing || a.name.localeCompare(b.name))
                      .map((r) => (
                        <tr key={r.id}>
                          <th scope="row">
                            {r.name}
                            <br />
                            <code className="muted">{r.id}</code>
                          </th>
                          <td>
                            <Link href={`/modules/${r.module_id}`}>{r.module_id}</Link>
                          </td>
                          <td className="num">
                            {fmtInt(r.withData, locale)} / {fmtInt(r.total, locale)}
                          </td>
                          <td className="num">
                            <StatusChip
                              kind="availability"
                              value={r.missing === 0 ? "available" : "missing"}
                              locale={locale}
                              label={fmtInt(r.missing, locale)}
                              prefix={t("overview.missing")}
                            />
                          </td>
                          <td className="nowrap">{fmtDate(r.latest, locale)}</td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
              {countriesWithNothing !== null ? (
                <p className="small muted" style={{ marginTop: "0.6rem" }}>
                  {locale === "fr"
                    ? `${countriesWithNothing} des ${matrix.data.countries.length} pays n'ont encore aucun indicateur disponible.`
                    : `${countriesWithNothing} of ${matrix.data.countries.length} countries have no indicator available yet.`}{" "}
                  <Link href="/countries">{t("nav.countries")} →</Link>
                </p>
              ) : null}
            </>
          )}
    </>
  );
}
