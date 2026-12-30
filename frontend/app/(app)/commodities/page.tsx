import Link from "next/link";
import { apiGet } from "@/lib/api";
import { getI18n, pageTitle } from "@/lib/locale-server";
import { fmtInt, fmtMonth, na } from "@/lib/format";
import type { CommodityIndexRow } from "@/lib/types";
import { EmptyState, ErrorState } from "@/components/States";

export const generateMetadata = pageTitle("commodities.title");

export default async function CommoditiesPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const sp = await searchParams;
  const q = typeof sp.q === "string" ? sp.q.trim() : "";
  const { locale, t } = await getI18n();
  const res = await apiGet<CommodityIndexRow[]>("/api/v1/commodity-overview");
  const header = (
    <div className="page-header">
      <p className="eyebrow">M8</p>
      <h1>{t("commodities.title")}</h1>
      <p className="lede">{t("commodities.intro")}</p>
    </div>
  );
  if (!res.ok) {
    return (
      <>
        {header}
        <ErrorState t={t} status={res.status} message={res.message} />
      </>
    );
  }
  const rows = res.data.filter((c) => !q || `${c.name} ${c.category ?? ""}`.toLowerCase().includes(q.toLowerCase()));
  return (
    <>
      {header}
      <form className="filters" method="get" action="/commodities">
        <div className="field">
          <label htmlFor="cq">{t("commodities.search")}</label>
          <input id="cq" name="q" defaultValue={q} />
        </div>
        <button className="btn" type="submit">
          {t("common.apply")}
        </button>
        <p className="muted small" style={{ margin: 0 }} role="status">
          {rows.length} / {res.data.length}
        </p>
      </form>
      {rows.length === 0 ? (
        <EmptyState>{t("state.empty")}</EmptyState>
      ) : (
        <div className="table-wrap" tabIndex={0} role="region" aria-label={t("commodities.title")}>
          <table className="data" aria-label={t("commodities.title")}>
            <thead>
              <tr>
                <th scope="col">{t("commodities.title")}</th>
                <th scope="col">{t("commodities.category")}</th>
                <th scope="col" className="num">
                  {t("commodities.countries")}
                </th>
                <th scope="col" className="num">
                  {t("commodities.markets")}
                </th>
                <th scope="col" className="num">
                  {t("commodities.observations")}
                </th>
                <th scope="col">{t("commodities.latest")}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((c) => (
                <tr key={c.id}>
                  <th scope="row">
                    <Link href={`/commodities/${encodeURIComponent(c.id)}`}>{c.name}</Link>
                  </th>
                  <td>{c.category ?? na(locale)}</td>
                  <td className="num">{fmtInt(c.countries, locale)}</td>
                  <td className="num">{fmtInt(c.markets, locale)}</td>
                  <td className="num">{fmtInt(c.observations, locale)}</td>
                  <td className="nowrap">{c.latest_period_end ? fmtMonth(c.latest_period_end, locale) : na(locale)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
