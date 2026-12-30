import Link from "next/link";
import { apiGet, qs } from "@/lib/api";
import { getI18n, pageTitle } from "@/lib/locale-server";
import { fmtInt, fmtMonth, fmtNumber, na } from "@/lib/format";
import {
  EVIDENCE_TYPES,
  type ModuleSummary,
  type Commodity,
  type CountrySummary,
  type Market,
  type ObservationPage,
  type Vocabularies,
} from "@/lib/types";
import { EmptyState, ErrorState } from "@/components/States";
import { StatusChip, Tag } from "@/components/StatusChip";
import { type Locale, placeName } from "@/lib/i18n";

export const generateMetadata = pageTitle("evidence.title");

type SP = Promise<Record<string, string | string[] | undefined>>;
const KEYS = ["iso3", "indicator", "commodity_id", "market_id", "price_type", "evidence_type", "dataset_id", "availability", "from", "to"] as const;
type FilterKey = (typeof KEYS)[number];
const PAGE_SIZE = 50;

export default async function EvidencePage({ searchParams }: { searchParams: SP }) {
  const sp = await searchParams;
  const f = Object.fromEntries(KEYS.map((k) => [k, typeof sp[k] === "string" ? (sp[k] as string).trim() : ""])) as Record<
    FilterKey,
    string
  >;
  const dateOk = (v: string) => /^\d{4}-\d{2}-\d{2}$/.test(v);
  if (f.from && !dateOk(f.from)) f.from = "";
  if (f.to && !dateOk(f.to)) f.to = "";
  if (f.availability && f.availability !== "available" && f.availability !== "missing") f.availability = "";
  // Paging uses keyset cursors (after/before), so deep pages are as fast as the first; `page` is only the
  // label shown, except for old bookmarked links without a cursor, which still page by offset.
  const cursorOk = (v: unknown): v is string => typeof v === "string" && /^[A-Za-z0-9_-]{1,200}$/.test(v);
  const after = cursorOk(sp.after) ? sp.after : undefined;
  const before = !after && cursorOk(sp.before) ? sp.before : undefined;
  const pageParam = Math.max(1, Number.parseInt(typeof sp.page === "string" ? sp.page : "1", 10) || 1);
  const { locale, t } = await getI18n();

  const [countries, modules, obs, markets, commodities, vocab] = await Promise.all([
    apiGet<CountrySummary[]>("/api/v1/countries"),
    apiGet<ModuleSummary[]>("/api/v1/modules"),
    apiGet<ObservationPage>("/api/v1/observations", {
      ...f,
      after,
      before,
      page: after || before ? undefined : pageParam,
      page_size: PAGE_SIZE,
    }),
    f.iso3 ? apiGet<Market[]>("/api/v1/markets", { iso3: f.iso3 }) : Promise.resolve(null),
    f.iso3 ? apiGet<Commodity[]>("/api/v1/commodities", { iso3: f.iso3 }) : Promise.resolve(null),
    apiGet<Vocabularies>("/api/v1/vocabularies"),
  ]);
  // Controlled vocabularies from the API; fall back to the evidence-type enum if the endpoint fails.
  const priceTypes = vocab.ok ? vocab.data.price_type : [];
  const evidenceTypes = vocab.ok ? vocab.data.evidence_type : EVIDENCE_TYPES;

  // Fallback name lookups for the filter lists (rows now carry market_name / commodity_name).
  const marketNames = new Map<string, string>();
  const commodityNames = new Map<string, string>();
  const addLookups = (m: Market[] | null, c: Commodity[] | null) => {
    m?.forEach((x) => marketNames.set(x.id, x.name));
    c?.forEach((x) => commodityNames.set(x.id, x.name));
  };
  addLookups(markets?.ok ? markets.data : null, commodities?.ok ? commodities.data : null);
  const countryNames = new Map((countries.ok ? countries.data : []).map((c) => [c.iso3, placeName(locale, c.name_en, c.name_fr)]));
  // /modules lists indicator IDs per module; the slower availability matrix is not needed for this list.
  const indicators = (modules.ok ? modules.data : []).flatMap((m) => m.indicators.map((id) => ({ id, module_id: m.id })));

  const nextCursor = obs.ok ? obs.data.next_cursor ?? null : null;
  const prevCursor = obs.ok ? obs.data.prev_cursor ?? null : null;
  // Stepping back onto the first rows resets the label to 1 whatever the link said.
  const page = obs.ok && !prevCursor ? 1 : pageParam;
  const current = qs({ ...f, after, before, page: page > 1 ? page : undefined });
  const prevHref = !prevCursor ? null
    : page <= 2 ? `/evidence${qs({ ...f })}`
    : `/evidence${qs({ ...f, before: prevCursor, page: page - 1 })}`;
  const nextHref = nextCursor ? `/evidence${qs({ ...f, after: nextCursor, page: page + 1 })}` : null;
  const capped = obs.ok && obs.data.total_capped === true;
  // A capped total is only a floor, so no page count is shown then.
  const totalPages = obs.ok && !capped ? Math.max(page, Math.ceil(obs.data.total / PAGE_SIZE)) : null;
  const hasFilters = KEYS.some((k) => f[k]);

  return (
    <>
      <div className="page-header">
        <p className="eyebrow">Data &amp; Methods</p>
        <h1>{t("evidence.title")}</h1>
        <p className="lede">{t("evidence.intro")}</p>
      </div>

      <form className="filters" method="get" action="/evidence" aria-labelledby="ev-filters">
        <h2 id="ev-filters" className="visually-hidden">
          {t("evidence.filters")}
        </h2>
        <div className="field">
          <label htmlFor="ev-iso3">{t("common.country")}</label>
          <select id="ev-iso3" name="iso3" defaultValue={f.iso3}>
            <option value="">{t("common.all")}</option>
            {(countries.ok ? countries.data : []).map((c) => (
              <option key={c.iso3} value={c.iso3}>
                {placeName(locale, c.name_en, c.name_fr)} ({c.iso3})
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="ev-ind">{t("common.indicator")}</label>
          <select id="ev-ind" name="indicator" defaultValue={f.indicator}>
            <option value="">{t("common.all")}</option>
            {indicators.map((i) => (
              <option key={i.id} value={i.id}>
                {i.id} ({i.module_id})
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="ev-com">{t("common.commodity")}</label>
          {commodities?.ok ? (
            <select id="ev-com" name="commodity_id" defaultValue={f.commodity_id}>
              <option value="">{t("common.all")}</option>
              {commodities.data.map((c) => (
                <option key={`${c.id}|${c.indicator_id}`} value={c.id}>
                  {c.name} · {c.indicator_id}
                </option>
              ))}
            </select>
          ) : (
            <input id="ev-com" type="text" name="commodity_id" defaultValue={f.commodity_id} placeholder="wfp:67" aria-describedby="ev-hint" />
          )}
        </div>
        <div className="field">
          <label htmlFor="ev-mkt">{t("common.market")}</label>
          {markets?.ok ? (
            <select id="ev-mkt" name="market_id" defaultValue={f.market_id}>
              <option value="">{t("common.all")}</option>
              {[...markets.data]
                .sort((a, b) => a.name.localeCompare(b.name))
                .map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name}
                    {m.admin1 ? ` (${m.admin1})` : ""}
                  </option>
                ))}
            </select>
          ) : (
            <input id="ev-mkt" type="text" name="market_id" defaultValue={f.market_id} placeholder="wfp:ETH:480" aria-describedby="ev-hint" />
          )}
        </div>
        <div className="field">
          <label htmlFor="ev-pt">{t("common.priceType")}</label>
          <select id="ev-pt" name="price_type" defaultValue={f.price_type}>
            <option value="">{t("common.all")}</option>
            {priceTypes.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="ev-et">{t("common.evidenceType")}</label>
          <select id="ev-et" name="evidence_type" defaultValue={f.evidence_type}>
            <option value="">{t("common.all")}</option>
            {evidenceTypes.map((e) => (
              <option key={e} value={e}>
                {e}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="ev-ds">{t("evidence.dataset")}</label>
          <input id="ev-ds" type="text" name="dataset_id" defaultValue={f.dataset_id} placeholder="wfp-hdx-food-prices" />
        </div>
        <div className="field">
          <label htmlFor="ev-av">{t("evidence.availability")}</label>
          <select id="ev-av" name="availability" defaultValue={f.availability}>
            <option value="">{t("evidence.availabilityAll")}</option>
            <option value="available">{t("evidence.availabilityAvailable")}</option>
            <option value="missing">{t("evidence.availabilityMissing")}</option>
          </select>
        </div>
        <div className="field">
          <label htmlFor="ev-from">{t("common.from")}</label>
          <input id="ev-from" type="date" name="from" defaultValue={f.from} />
        </div>
        <div className="field">
          <label htmlFor="ev-to">{t("common.to")}</label>
          <input id="ev-to" type="date" name="to" defaultValue={f.to} />
        </div>
        <button className="btn" type="submit">
          {t("common.apply")}
        </button>
        {hasFilters ? (
          <Link className="btn btn--secondary" href="/evidence">
            {t("common.reset")}
          </Link>
        ) : null}
        {!f.iso3 ? (
          <p id="ev-hint" className="small muted" style={{ margin: 0, flexBasis: "100%" }}>
            {t("evidence.chooseCountry")}
          </p>
        ) : null}
      </form>

      <section>
        <h2 id="ev-results">{t("evidence.results")}</h2>
        {!obs.ok ? (
          <ErrorState t={t} status={obs.status} message={obs.message} retryHref={`/evidence${current}`} />
        ) : obs.data.items.length === 0 ? (
          <EmptyState>{t("state.empty")}</EmptyState>
        ) : (
          <>
            <Pager label={t("common.page")} t={t} locale={locale} page={page} totalPages={totalPages} total={obs.data.total} capped={capped} prev={prevHref} next={nextHref} />
            <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="ev-results">
              <table className="data" aria-labelledby="ev-results">
                <thead>
                  <tr>
                    <th scope="col">{t("common.period")}</th>
                    <th scope="col">{t("common.country")}</th>
                    <th scope="col">{t("common.indicator")}</th>
                    <th scope="col">{t("common.market")}</th>
                    <th scope="col">{t("common.commodity")}</th>
                    <th scope="col">{t("common.priceType")}</th>
                    <th scope="col" className="num">
                      {t("common.value")}
                    </th>
                    <th scope="col" className="num">
                      {t("common.original")}
                    </th>
                    <th scope="col">{t("common.evidenceType")}</th>
                    <th scope="col">{t("common.validation")}</th>
                    <th scope="col">{t("common.flags")}</th>
                    <th scope="col">{t("evidence.dataset")}</th>
                  </tr>
                </thead>
                <tbody>
                  {obs.data.items.map((r) => (
                    <tr key={r.id} className={r.quality_flags.length ? "row--flagged" : undefined}>
                      <th scope="row" className="nowrap">
                        <Link href={`/evidence/${r.id}${qs({ back: current || undefined })}`} aria-label={`${t("evidence.panel")}: ${fmtMonth(r.period_start, locale)}, ${commodityNames.get(r.commodity_id ?? "") ?? r.commodity_id ?? r.indicator_id}, ${marketNames.get(r.market_id ?? "") ?? r.market_id ?? r.iso3}`}>
                          {fmtMonth(r.period_start, locale)}
                        </Link>
                      </th>
                      <td>{countryNames.get(r.iso3) ?? r.iso3}</td>
                      <td>
                        <code>{r.indicator_id}</code>
                      </td>
                      <td>{r.market_id ? r.market_name ?? marketNames.get(r.market_id) ?? <code>{r.market_id}</code> : na(locale)}</td>
                      <td>{r.commodity_id ? r.commodity_name ?? commodityNames.get(r.commodity_id) ?? <code>{r.commodity_id}</code> : na(locale)}</td>
                      <td>{r.price_type ?? na(locale)}</td>
                      <td className="num">
                        {fmtNumber(r.value, locale, 2)} {r.unit}
                      </td>
                      <td className="num">
                        {r.original_value !== null ? `${fmtNumber(r.original_value, locale, 2)} ${r.original_unit ?? ""}` : na(locale)}
                      </td>
                      <td>{r.evidence_type}</td>
                      <td>
                        <StatusChip kind="validation" value={r.validation_status} locale={locale} />
                      </td>
                      <td>
                        {r.quality_flags.length ? (
                          <span className="chip-row">
                            {r.quality_flags.map((q) => (
                              <Tag key={q} flag>
                                {q}
                              </Tag>
                            ))}
                          </span>
                        ) : (
                          <span className="muted">{na(locale)}</span>
                        )}
                      </td>
                      <td>
                        <code>{r.dataset_id}</code>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pager label={t("common.pageBottom")} t={t} locale={locale} page={page} totalPages={totalPages} total={obs.data.total} capped={capped} prev={prevHref} next={nextHref} />
          </>
        )}
      </section>
    </>
  );
}

function Pager({
  t,
  locale,
  page,
  totalPages,
  total,
  capped,
  prev,
  next,
  label,
}: {
  label: string;
  t: (k: "common.page" | "common.of" | "common.records" | "common.previous" | "common.next") => string;
  locale: Locale;
  page: number;
  totalPages: number | null;
  total: number;
  capped: boolean;
  prev: string | null;
  next: string | null;
}) {
  return (
    <nav className="pager" aria-label={label}>
      <span role="status">
        {t("common.page")} {fmtInt(page, locale)}
        {totalPages === null ? null : <> {t("common.of")} {fmtInt(totalPages, locale)}</>} · {fmtInt(total, locale)}
        {capped ? "+" : ""} {t("common.records")}
      </span>
      <span className="pager__links">
        {prev ? (
          <Link className="btn btn--secondary" href={prev} rel="prev">
            <span className="dir-arrow" aria-hidden="true">←</span> {t("common.previous")}
          </Link>
        ) : (
          <span className="pager__disabled" aria-disabled="true">
            <span className="dir-arrow" aria-hidden="true">←</span> {t("common.previous")}
          </span>
        )}
        {next ? (
          <Link className="btn btn--secondary" href={next} rel="next">
            {t("common.next")} <span className="dir-arrow" aria-hidden="true">→</span>
          </Link>
        ) : (
          <span className="pager__disabled" aria-disabled="true">
            {t("common.next")} <span className="dir-arrow" aria-hidden="true">→</span>
          </span>
        )}
      </span>
    </nav>
  );
}
