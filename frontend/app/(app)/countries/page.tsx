import type { Metadata } from "next";
import Link from "next/link";
import { apiGet } from "@/lib/api";
import { getI18n } from "@/lib/locale-server";
import { subregionLabel } from "@/lib/i18n";
import { fmtMonth, na } from "@/lib/format";
import type { CountrySummary } from "@/lib/types";
import { EmptyState, ErrorState } from "@/components/States";
import { StatusChip } from "@/components/StatusChip";
import { AfricaMap, shareFill, type MapCell } from "@/components/AfricaMap";

export const metadata: Metadata = { title: "Countries" };

type SP = Promise<Record<string, string | string[] | undefined>>;

export default async function CountriesPage({ searchParams }: { searchParams: SP }) {
  const sp = await searchParams;
  const subregion = typeof sp.subregion === "string" ? sp.subregion : "";
  const { locale, t } = await getI18n();
  const res = await apiGet<CountrySummary[]>("/api/v1/countries");

  const header = (
    <div className="page-header">
      <p className="eyebrow">M8</p>
      <h1>{t("countries.title")}</h1>
      <p className="lede">{t("countries.intro")}</p>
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

  const all = res.data;
  const subregions = Array.from(new Set(all.map((c) => c.eca_subregion))).sort();
  const rows = all
    .filter((c) => !subregion || c.eca_subregion === subregion)
    .sort((a, b) => (locale === "fr" ? a.name_fr : a.name_en).localeCompare(locale === "fr" ? b.name_fr : b.name_en, locale));

  return (
    <>
      {header}
      <form className="filters" method="get" action="/countries" aria-label={t("evidence.filters")}>
        <div className="field">
          <label htmlFor="subregion">{t("countries.subregion")}</label>
          <select id="subregion" name="subregion" defaultValue={subregion}>
            <option value="">{t("common.all")}</option>
            {subregions.map((s) => (
              <option key={s} value={s}>
                {subregionLabel(locale, s)}
              </option>
            ))}
          </select>
        </div>
        <button className="btn" type="submit">
          {t("common.apply")}
        </button>
        {subregion ? (
          <Link className="btn btn--secondary" href="/countries">
            {t("common.reset")}
          </Link>
        ) : null}
        <p className="muted small" style={{ margin: 0 }} role="status">
          {rows.length} / {all.length} {t("countries.count")}
        </p>
      </form>

      <section aria-labelledby="cmap-h">
        <h2 id="cmap-h" className="visually-hidden">
          {t("countries.mapTitle")}
        </h2>
        <AfricaMap
          id="countries-map"
          title={t("countries.mapTitle")}
          description={`${t("countries.mapDesc")} ${t("map.tableNote")}`}
          cells={Object.fromEntries(
            all.map((c): [string, MapCell] => {
              const name = locale === "fr" ? c.name_fr : c.name_en;
              const share = c.indicators_total ? c.indicators_available / c.indicators_total : 0;
              return [
                c.iso3,
                {
                  fill: c.indicators_available > 0 ? shareFill(share) : "missing",
                  title: c.indicators_available > 0 ? `${name}: ${c.indicators_available} / ${c.indicators_total} ${t("countries.mapShare")}` : `${name}: ${t("map.noData")}`,
                  href: `/countries/${c.iso3}`,
                },
              ];
            }),
          )}
          legend={[
            { fill: "s1", label: `< 20% ${t("countries.mapShare")}` },
            { fill: "s2", label: "20–39%" },
            { fill: "s3", label: "40–59%" },
            { fill: "s4", label: "60–79%" },
            { fill: "s5", label: "≥ 80%" },
          ]}
          missingLabel={t("map.noData")}
          otherLabel={t("map.other")}
          disclaimer={t("map.disclaimer")}
        />
      </section>

      {rows.length === 0 ? (
        <EmptyState>{t("state.empty")}</EmptyState>
      ) : (
        <div className="table-wrap" tabIndex={0} role="region" aria-label={t("countries.title")}>
          <table className="data">
            <thead>
              <tr>
                <th scope="col">{t("common.country")}</th>
                <th scope="col">ISO3</th>
                <th scope="col">{t("countries.subregion")}</th>
                <th scope="col">{t("countries.recs")}</th>
                <th scope="col">{t("countries.available")}</th>
                <th scope="col">{t("countries.latest")}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((c) => (
                <tr key={c.iso3}>
                  <th scope="row">
                    <Link href={`/countries/${c.iso3}`}>{locale === "fr" ? c.name_fr : c.name_en}</Link>
                  </th>
                  <td>
                    <code>{c.iso3}</code>
                  </td>
                  <td className="nowrap">{subregionLabel(locale, c.eca_subregion)}</td>
                  <td>
                    {c.recs.length === 0
                      ? na(locale)
                      : c.recs.map((r, i) => (
                          <span key={r}>
                            {i > 0 ? ", " : ""}
                            <Link href={`/recs/${r}`}>{r}</Link>
                          </span>
                        ))}
                  </td>
                  <td>
                    <StatusChip
                      kind="availability"
                      value={c.indicators_available > 0 ? "available" : "missing"}
                      locale={locale}
                      label={`${c.indicators_available} / ${c.indicators_total}`}
                    />
                  </td>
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
