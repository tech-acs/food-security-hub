import Link from "next/link";
import { Suspense } from "react";
import { baseLocale, placeName, type Locale, type MessageKey, type Translator } from "@/lib/i18n";
import { apiGet, type ApiResult } from "@/lib/api";
import { getI18n, pageTitle } from "@/lib/locale-server";
import { fmtDate, fmtDateTime, fmtInt, na } from "@/lib/format";
import { indicatorName } from "@/lib/indicators-fr";
import {
  GEO_AFRICA,
  isGroupGeo,
  overviewQuery,
  parseFilter,
  sliceCoverage,
  sortRows,
  type CoverageFilter,
  type CoverageRow,
  type SortKey,
} from "@/lib/coverage";
import { findGroup, groupOptions, memberIndex } from "@/lib/country-groups";
import type { AvailabilityMatrix, CountryGroups, CountryProfile, CountrySummary, ModuleSummary, OverviewData, Publication, RecSummary, SourceFamily } from "@/lib/types";
import { getServerToken } from "@/lib/auth-server";
import { OverviewInsights } from "@/components/overview/Insights";
import { CopyLinkButton } from "@/components/overview/CopyLinkButton";
import { ErrorState, LoadingState } from "@/components/States";
import { StatusChip, Tag } from "@/components/StatusChip";
import { AfricaMap, type MapCell } from "@/components/AfricaMap";
import { CountryGroupOptions } from "@/components/CountryGroupOptions";

type SP = Record<string, string | string[] | undefined>;
const EVIDENCE_MODULES = ["M1", "M2", "M3", "M4", "M5", "M6"];
const SORTS: SortKey[] = ["missing", "with", "latest", "name"];

export const generateMetadata = pageTitle("nav.overview");

export default async function OverviewPage({ searchParams }: { searchParams: Promise<SP> }) {
  const sp = await searchParams;
  const { locale, t } = await getI18n();
  const k = (key: string) => t(key as MessageKey);
  const token = await getServerToken();
  const [countries, sources, modules, pubs, overview, recs, matrix, grp] = await Promise.all([
    apiGet<CountrySummary[]>("/api/v1/countries"),
    apiGet<SourceFamily[]>("/api/v1/sources"),
    apiGet<ModuleSummary[]>("/api/v1/modules"),
    apiGet<Publication[]>("/api/v1/publications"),
    apiGet<OverviewData>("/api/v1/overview", { locale: baseLocale(locale) }, token),
    apiGet<RecSummary[]>("/api/v1/recs"),
    // Also the source of indicator names for the filter; the coverage section reuses it (one call per request).
    apiGet<AvailabilityMatrix>("/api/v1/availability-matrix"),
    apiGet<CountryGroups>("/api/v1/country-groups"),
  ]);
  const indName = (id: string) =>
    indicatorName(locale, id, (matrix.ok ? matrix.data.indicators.find((i) => i.id === id)?.name : undefined) ?? id);

  const countryList = countries.ok ? countries.data : [];
  const recList = recs.ok ? recs.data : [];
  // Geography filter: any ECA grouping (ECAStats snapshot); older rec:<CODE> links resolve to the same lists.
  const groups = grp.ok ? groupOptions(grp.data, locale) : null;
  const groupMembers = { ...memberIndex(groups), ...Object.fromEntries(recList.map((r) => [r.code, r.members])) };
  const mods = modules.ok ? modules.data : [];
  const indicatorIds = mods.flatMap((m) => m.indicators);
  const filter = parseFilter(sp, {
    iso3: new Set(countryList.map((c) => c.iso3)),
    recs: new Set(recList.map((r) => r.code)),
    modules: new Set(EVIDENCE_MODULES),
    indicators: new Set(indicatorIds),
    groups: new Set(Object.keys(memberIndex(groups))),
  });
  const geoGroup = filter.geo.startsWith("grp:") ? findGroup(groups, filter.geo.slice(4)) : null;
  // An indicator outside the chosen module cannot be combined with it: the module wins and the reason is shown.
  const indModule = mods.find((m) => filter.indicator && m.indicators.includes(filter.indicator))?.id ?? null;
  const conflict = !!(filter.module && filter.indicator && indModule !== filter.module);
  if (conflict) filter.indicator = null;
  const sort: SortKey = SORTS.includes(sp.sort as SortKey) ? (sp.sort as SortKey) : "missing";
  const view = sp.view === "map" ? "map" : "table";
  const name = (c: { name_en: string; name_fr: string }) => placeName(locale, c.name_en, c.name_fr);
  const geoLabel =
    filter.geo === GEO_AFRICA
      ? t("ov.africa")
      : geoGroup
        ? geoGroup.name
        : filter.geo.startsWith("rec:")
          ? filter.geo.slice(4)
          : name(countryList.find((c) => c.iso3 === filter.geo) ?? { name_en: filter.geo, name_fr: filter.geo });

  const datasets = sources.ok ? sources.data.flatMap((f) => f.datasets.map((d) => ({ ...d, family_id: f.id, family_name: f.name }))) : [];
  const operational = datasets.filter((d) => d.adapter_status === "operational");
  const totalObs = datasets.reduce((s, d) => s + (d.observations ?? 0), 0);
  const lastSuccess = datasets.map((d) => d.last_success_at).filter((x): x is string => !!x).sort().at(-1);
  const runs = datasets.filter((d) => d.last_run).sort((a, b) => (b.last_run!.started_at > a.last_run!.started_at ? 1 : -1));
  const thisYear = new Date().getUTCFullYear();
  const years = Array.from({ length: 12 }, (_, i) => thisYear - i);
  const moduleIndicators = filter.module ? mods.find((m) => m.id === filter.module)?.indicators ?? [] : indicatorIds;
  const stateQuery = overviewQuery({ ...filter, sort, view });

  return (
    <>
      <div className="page-header">
        <p className="eyebrow">ECA · M1–M9</p>
        <h1>{t("overview.title")}</h1>
        <p className="lede">{t("ov.lede")}</p>
      </div>

      <form className="filters ov-filters" method="get" action="/overview" aria-labelledby="ov-filter-h">
        <h2 id="ov-filter-h" className="visually-hidden">
          {t("ov.filters")}
        </h2>
        <div className="field">
          <label htmlFor="ov-geo">{t("ov.geo")}</label>
          <select id="ov-geo" name="geo" defaultValue={filter.geo}>
            <option value={GEO_AFRICA}>{t("ov.africa")}</option>
            {groups ? <CountryGroupOptions cats={groups} prefix="grp:" /> : null}
            <optgroup label={t("nav.countries")}>
              {[...countryList]
                .sort((a, b) => name(a).localeCompare(name(b), locale))
                .map((c) => (
                  <option key={c.iso3} value={c.iso3}>
                    {name(c)}
                  </option>
                ))}
            </optgroup>
          </select>
        </div>
        <div className="field">
          <label htmlFor="ov-mod">{t("common.module")}</label>
          <select id="ov-mod" name="module" defaultValue={filter.module ?? ""}>
            <option value="">{t("ov.allModules")}</option>
            {EVIDENCE_MODULES.map((m) => (
              <option key={m} value={m}>
                {m} · {k(`modname.${m}`)}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="ov-ind">{t("common.indicator")}</label>
          <select id="ov-ind" name="indicator" defaultValue={filter.indicator ?? ""}>
            <option value="">{t("ov.allIndicators")}</option>
            {moduleIndicators.map((id) => (
              <option key={id} value={id}>
                {indName(id)}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="ov-since">{t("ov.since")}</label>
          <select id="ov-since" name="since" defaultValue={filter.since ? String(filter.since) : ""} aria-describedby="ov-since-help">
            <option value="">{t("ov.anyPeriod")}</option>
            {years.map((y) => (
              <option key={y} value={y}>
                {y}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="ov-com">{t("common.commodity")}</label>
          <select id="ov-com" disabled aria-describedby="ov-com-why">
            <option>{t("ov.commodityNA")}</option>
          </select>
        </div>
        {view === "map" ? <input type="hidden" name="view" value="map" /> : null}
        {sort !== "missing" ? <input type="hidden" name="sort" value={sort} /> : null}
        <button className="btn" type="submit">
          {t("common.apply")}
        </button>
        <Link className="btn btn--secondary" href="/overview">
          {t("common.reset")}
        </Link>
        <CopyLinkButton label={t("ov.copyLink")} done={t("ov.copied")} />
        <p id="ov-since-help" className="small muted ov-filters__help">
          {t("ov.sinceHelp")}
        </p>
        <p id="ov-com-why" className="small muted ov-filters__help">
          {t("ov.commodityWhy")} <Link href="/commodities">{t("ov.commodityLink")}</Link> · <Link href="/evidence">{t("nav.evidence")}</Link>
        </p>
        {conflict ? (
          <p className="small ov-filters__help" role="status">
            {t("ov.conflict")}
          </p>
        ) : null}
      </form>

      <section aria-labelledby="stats-h">
        <h2 id="stats-h">{t("ov.global")}</h2>
        <p className="small muted">{t("ov.globalNote")}</p>
        <div className="stat-grid">
          <Stat
            ok={countries.ok}
            value={countryList.length}
            label={t("kpi.countries")}
            def={t("kpi.countriesDef")}
            href="/countries"
            err={!countries.ok ? countries : null}
            t={t}
            locale={locale}
          />
          <Stat
            ok={sources.ok}
            value={operational.length}
            label={t("kpi.datasets")}
            def={`${t("kpi.datasetsDef")} ${fmtInt(datasets.length, locale)} ${t("kpi.datasetsRegistered")}`}
            href="/sources?status=operational"
            asOf={lastSuccess}
            err={!sources.ok ? sources : null}
            t={t}
            locale={locale}
          />
          <Stat
            ok={sources.ok}
            value={totalObs}
            label={t("kpi.observations")}
            def={t("kpi.observationsDef")}
            href="/evidence?availability=available"
            asOf={lastSuccess}
            err={!sources.ok ? sources : null}
            t={t}
            locale={locale}
          />
        </div>
      </section>

      {geoGroup ? (
        <p className="small ov-group-note">
          <strong>{geoGroup.name}</strong> · {geoGroup.count} {t("grp.countries")} · {t("grp.source")}
          {geoGroup.note ? <span className="grp-note">{geoGroup.note}</span> : null}
        </p>
      ) : null}

      {filter.geo !== GEO_AFRICA && !isGroupGeo(filter.geo) ? (
        <Suspense fallback={<LoadingState label={t("state.loading")} />}>
          <CountryDetail iso3={filter.geo} countryName={geoLabel} filter={filter} locale={locale} t={t} />
        </Suspense>
      ) : null}

      <section className="card">
        <h2 id="coverage-h">
          {t("overview.gaps")}: {geoLabel}
          {filter.module ? ` · ${filter.module}` : ""}
          {filter.indicator ? ` · ${indName(filter.indicator)}` : ""}
          {filter.since ? ` · ${t("ov.sinceShort")} ${filter.since}` : ""}
        </h2>
        <p className="muted small">{t("ov.coverageIntro")}</p>
        <p className="seg-links small" aria-label={t("ov.viewAs")}>
          {t("ov.viewAs")}:{" "}
          <Link href={`/overview${overviewQuery({ ...filter, sort, view: "table" })}#coverage-h`} aria-current={view === "table" ? "page" : undefined}>
            {t("ov.table")}
          </Link>{" "}
          ·{" "}
          <Link href={`/overview${overviewQuery({ ...filter, sort, view: "map" })}#coverage-h`} aria-current={view === "map" ? "page" : undefined}>
            {t("ov.map")}
          </Link>{" "}
          ·{" "}
          <a href={`/overview/coverage.csv${overviewQuery(filter)}`} download>
            {t("ov.csv")}
          </a>
        </p>
        <Suspense fallback={<LoadingState label={t("state.loading")} />}>
          <CoverageSection matrix={matrix} filter={filter} sort={sort} view={view} members={groupMembers} locale={locale} t={t} />
        </Suspense>
      </section>

      {overview.ok ? (
        <OverviewInsights data={overview.data} t={t} locale={locale} />
      ) : (
        <ErrorState t={t} status={overview.status} message={overview.message} retryHref={`/overview${stateQuery}`} />
      )}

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
              <p className="small">
                <Link href="/workbench?workflow=price">{t("prio.price.t")}</Link> · <Link href="/workbench?workflow=supply">{t("prio.supply.t")}</Link>{" "}
                <span className="muted">({t("ws.signInNote")})</span>
              </p>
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

      <section className="card" aria-labelledby="ingest-h">
        <h2 id="ingest-h">{t("overview.ingestion")}</h2>
        <p className="small muted">{t("ov.ingestIntro")}</p>
        {!sources.ok ? (
          <ErrorState t={t} status={sources.status} message={sources.message} retryHref={`/overview${stateQuery}`} />
        ) : runs.length === 0 ? (
          <p className="muted">{t("ov.noRuns")}</p>
        ) : (
          <ul className="checklist">
            {runs.map((d) => (
              <li key={d.id}>
                <StatusChip kind="run" value={d.last_run!.status} locale={locale} />
                <span>
                  <Link href={`/sources#ds-${d.id}`}>{d.name}</Link>
                  <br />
                  <span className="small">
                    {d.last_success_at ? `${t("overview.lastSuccess")}: ${fmtDate(d.last_success_at, locale)}` : t("conn.neverSucceeded")} ·{" "}
                    {fmtInt(d.observations, locale)} {t("sources.acceptedValues").toLowerCase()}
                  </span>
                  <details className="small">
                    <summary>{t("ov.technical")}</summary>
                    <dl className="kv">
                      <dt>{t("evidence.dataset")}</dt>
                      <dd>
                        <code>{d.id}</code> ({d.family_id})
                      </dd>
                      <dt>{t("overview.lastRun")}</dt>
                      <dd>
                        {fmtDateTime(d.last_run!.started_at, locale)} · {t("admin.scope")}: <code>{d.last_run!.scope}</code> · <code>{d.last_run!.id}</code>
                      </dd>
                      <dt>API</dt>
                      <dd>
                        <code>/api/v1/sources/datasets/{d.id}/releases</code>
                      </dd>
                    </dl>
                  </details>
                </span>
              </li>
            ))}
          </ul>
        )}
        <p className="small">
          <Link href="/sources">{t("nav.sources")} <span className="dir-arrow" aria-hidden="true">→</span></Link>
        </p>
      </section>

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
                  <strong>{k(`modname.${m.id}`)}</strong>
                  <span className="small muted">{k(`modq.${m.id}`)}</span>
                  {m.coverage && m.coverage.indicators_total ? (
                    <span className="small">
                      {fmtInt(m.coverage.indicators_with_data, locale)}/{fmtInt(m.coverage.indicators_total, locale)} {t("modcard.indicators")}
                    </span>
                  ) : null}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}

function Stat({
  ok,
  value,
  label,
  def,
  href,
  asOf,
  err,
  t,
  locale,
}: {
  ok: boolean;
  value: number;
  label: string;
  def: string;
  href: string;
  asOf?: string;
  err: { status: number | null; message: string } | null;
  t: Translator;
  locale: Locale;
}) {
  return (
    <div className="stat">
      {ok ? (
        <p className="stat__value">
          <Link href={href}>{fmtInt(value, locale)}</Link>
        </p>
      ) : (
        <ErrorState t={t} status={err?.status} message={err?.message ?? ""} title={t("kpi.unavailable")} />
      )}
      <p className="stat__label">{label}</p>
      <p className="stat__meta">
        {def}
        {asOf ? ` ${t("kpi.asOfStart")} ${fmtDate(asOf, locale)}.` : ""} <span className="tag">{t("ov.globalTag")}</span>
      </p>
    </div>
  );
}

/** Coverage table / map for the selected slice. */
async function CoverageSection({ matrix, filter, sort, view, members, locale, t }: { matrix: ApiResult<AvailabilityMatrix>; filter: CoverageFilter; sort: SortKey; view: string; members: Record<string, string[]>; locale: Locale; t: Translator }) {
  if (!matrix.ok) return <ErrorState t={t} status={matrix.status} message={matrix.message} retryHref={`/overview${overviewQuery({ ...filter, sort, view })}#coverage-h`} />;
  const names = Object.fromEntries(matrix.data.countries.map((c) => [c.iso3, placeName(locale, c.name_en, c.name_fr)]));
  const rows = sortRows(
    sliceCoverage(matrix.data, filter, members, names).map((r) => ({ ...r, name: indicatorName(locale, r.id, r.name) })),
    sort,
    locale,
  );
  if (rows.length === 0) return <p className="muted">{t("ov.noRows")}</p>;
  const sortLink = (key: SortKey, label: string) => (
    <Link href={`/overview${overviewQuery({ ...filter, sort: key, view })}#coverage-h`} aria-current={sort === key ? "true" : undefined}>
      {label}
      {sort === key ? <span aria-hidden="true"> ▾</span> : null}
    </Link>
  );

  return (
    <>
      {view === "map" ? <CoverageMap rows={rows} filter={filter} t={t} /> : null}
      <p className="small muted">
        {t("ov.sortBy")}: {sortLink("missing", t("overview.missing"))} · {sortLink("with", t("overview.withData"))} · {sortLink("latest", t("countries.latest"))} ·{" "}
        {sortLink("name", t("common.indicator"))}
      </p>
      <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="coverage-h">
        <table className="data ov-cov" aria-labelledby="coverage-h">
          <thead>
            <tr>
              <th scope="col">{t("common.indicator")}</th>
              <th scope="col">{t("common.module")}</th>
              <th scope="col">{t("overview.withData")}</th>
              <th scope="col">{t("overview.missing")}</th>
              <th scope="col">{t("countries.latest")}</th>
              <th scope="col">{t("ov.freshness")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <CoverageRowView key={r.id} r={r} filter={filter} locale={locale} t={t} />
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">{t("ov.reasonsHelp")}</p>
    </>
  );
}

function CoverageRowView({ r, filter, locale, t }: { r: CoverageRow; filter: CoverageFilter; locale: Locale; t: Translator }) {
  const k = (key: string) => t(key as MessageKey);
  const geoParam = filter.geo !== GEO_AFRICA && !isGroupGeo(filter.geo) ? `&iso3=${filter.geo}` : "";
  return (
    <tr>
      <th scope="row">
        <Link href={`/overview${overviewQuery({ ...filter, module: r.module_id, indicator: r.id })}#coverage-h`}>{r.name}</Link>
        <br />
        <Link className="small" href={`/evidence?indicator=${encodeURIComponent(r.id)}&availability=available${geoParam}`}>
          {t("ov.openEvidence")}
        </Link>
      </th>
      <td>
        <Link href={`/modules/${r.module_id}`}>{r.module_id}</Link>
      </td>
      <td>
        {r.withData.length ? (
          <details>
            <summary>
              {fmtInt(r.withData.length, locale)} / {fmtInt(r.total, locale)}
            </summary>
            <ul className="ov-list small">
              {r.withData.map((w) => (
                <li key={w.iso3}>
                  <Link href={`/countries/${w.iso3}`}>{w.name}</Link> · {fmtDate(w.last, locale)} <StatusChip kind="freshness" value={w.freshness} locale={locale} />
                  {w.flags.map((f) => (
                    <Tag key={f} flag>
                      {k(`flag.${f}`) === `flag.${f}` ? f : k(`flag.${f}`)}
                    </Tag>
                  ))}
                </li>
              ))}
            </ul>
          </details>
        ) : (
          `0 / ${fmtInt(r.total, locale)}`
        )}
      </td>
      <td>
        {r.missing.length ? (
          <details>
            <summary>
              <StatusChip kind="availability" value="missing" locale={locale} label={fmtInt(r.missing.length, locale)} prefix={t("overview.missing")} />
            </summary>
            <ul className="ov-list small">
              {r.missing.map((m) => (
                <li key={m.iso3}>
                  <Link href={`/countries/${m.iso3}`}>{m.name}</Link> · {k(`miss.${m.reason}`)}
                  {m.last ? ` (${fmtDate(m.last, locale)})` : ""}
                </li>
              ))}
            </ul>
          </details>
        ) : (
          <StatusChip kind="availability" value="available" locale={locale} label="0" prefix={t("overview.missing")} />
        )}
      </td>
      <td className="nowrap">{fmtDate(r.latest, locale)}</td>
      <td className="small">
        {(["current", "stale", "expired", "projection", "future_dated"] as const)
          .filter((f) => r.freshness[f])
          .map((f) => `${fmtInt(r.freshness[f], locale)} ${k(`fresh.${f}`)}`)
          .join(" · ") || na(locale)}
      </td>
    </tr>
  );
}

function CoverageMap({ rows, filter, t }: { rows: CoverageRow[]; filter: CoverageFilter; t: Translator }) {
  if (!filter.indicator || rows.length !== 1) {
    return <p className="callout callout--info small">{t("ov.mapPick")}</p>;
  }
  const r = rows[0];
  const k = (key: string) => t(key as MessageKey);
  const FILL: Record<string, string> = { current: "s5", stale: "s3", projection: "s4", future_dated: "s2", expired: "s1", unknown: "s1" };
  const cells: Record<string, MapCell> = {};
  for (const w of r.withData) cells[w.iso3] = { fill: FILL[w.freshness] ?? "s1", title: `${w.name}: ${k(`fresh.${w.freshness}`)}, ${w.last ?? ""}`, href: `/countries/${w.iso3}` };
  for (const m of r.missing) cells[m.iso3] = { fill: "missing", title: `${m.name}: ${k(`miss.${m.reason}`)}`, href: `/countries/${m.iso3}` };
  return (
    <AfricaMap
      id="ov-map"
      title={`${r.name}: ${t("ov.mapTitle")}`}
      description={t("ov.mapDesc")}
      cells={cells}
      legend={[
        { fill: "s5", label: k("fresh.current") },
        { fill: "s3", label: k("fresh.stale") },
        { fill: "s4", label: k("fresh.projection") },
        { fill: "s2", label: k("fresh.future_dated") },
        { fill: "s1", label: k("fresh.expired") },
      ]}
      missingLabel={t("ov.mapMissing")}
      otherLabel={t("map.other")}
      disclaimer={`${t("ov.mapMeasures")} ${t("map.disclaimer")}`}
    />
  );
}

/** Selected country: its evidence rows (module-filtered), with dates, freshness, flags and drill-down links. */
async function CountryDetail({ iso3, countryName, filter, locale, t }: { iso3: string; countryName: string; filter: CoverageFilter; locale: Locale; t: Translator }) {
  const k = (key: string) => t(key as MessageKey);
  const profile = await apiGet<CountryProfile>(`/api/v1/countries/${iso3}/profile`);
  if (!profile.ok) return <ErrorState t={t} status={profile.status} message={profile.message} retryHref={`/overview${overviewQuery(filter)}`} />;
  const rows = profile.data.indicators.filter(
    (i) => (!filter.module || i.module_id === filter.module) && (!filter.indicator || i.indicator_id === filter.indicator),
  );
  const available = rows.filter((r) => r.availability === "available");
  const missing = rows.filter((r) => r.availability !== "available");
  return (
    <section className="card" aria-labelledby="ov-country-h">
      <h2 id="ov-country-h">
        {countryName}: {t("ov.countryEvidence")}
      </h2>
      <p className="small">
        <Link href={`/countries/${iso3}`}>{t("module.fullProfile")} <span className="dir-arrow" aria-hidden="true">→</span></Link> · <Link href={`/evidence?iso3=${iso3}&availability=available`}>{t("ov.openEvidence")} →</Link>
      </p>
      {available.length === 0 ? (
        <p className="muted">{t("ov.countryNone")}</p>
      ) : (
        <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="ov-country-h">
          <table className="data" aria-labelledby="ov-country-h">
            <thead>
              <tr>
                <th scope="col">{t("common.indicator")}</th>
                <th scope="col">{t("common.referencePeriod")}</th>
                <th scope="col">{t("ov.freshness")}</th>
                <th scope="col">{t("ov.limitations")}</th>
              </tr>
            </thead>
            <tbody>
              {available.map((r) => (
                <tr key={r.indicator_id}>
                  <th scope="row">
                    <Link href={`/evidence?iso3=${iso3}&indicator=${encodeURIComponent(r.indicator_id)}&availability=available`}>
                      {indicatorName(locale, r.indicator_id, r.indicator_name)}
                    </Link>
                    <span className="small muted"> · {r.module_id}</span>
                  </th>
                  <td className="nowrap small">{r.reference_period ? `${fmtDate(r.reference_period.start, locale)} – ${fmtDate(r.reference_period.end, locale)}` : na(locale)}</td>
                  <td>
                    <StatusChip kind="freshness" value={r.freshness} locale={locale} />
                  </td>
                  <td className="small">
                    {(r.quality_flags ?? []).map((f) => (
                      <Tag key={f} flag>
                        {k(`flag.${f}`) === `flag.${f}` ? f : k(`flag.${f}`)}
                      </Tag>
                    ))}
                    {r.freshness === "future_dated" ? <span> {t("ov.futureNote")}</span> : null}
                    {!r.quality_flags?.length && r.freshness !== "future_dated" ? na(locale) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {missing.length ? (
        <details className="small">
          <summary>
            {fmtInt(missing.length, locale)} {t("ov.countryMissing")}
          </summary>
          <ul className="ov-list">
            {missing.map((r) => (
              <li key={r.indicator_id}>
                {indicatorName(locale, r.indicator_id, r.indicator_name)} · {k(`miss.${r.missing_category ?? "no_source"}`)}
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </section>
  );
}
