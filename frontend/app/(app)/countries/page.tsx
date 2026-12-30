import Link from "next/link";
import { apiGet } from "@/lib/api";
import { getI18n, pageTitle } from "@/lib/locale-server";
import { placeName, subregionLabel } from "@/lib/i18n";
import { fmtMonth, na } from "@/lib/format";
import { findGroup, groupOptions } from "@/lib/country-groups";
import type { CountryGroups, CountrySummary } from "@/lib/types";
import { CountryGroupOptions } from "@/components/CountryGroupOptions";
import { EmptyState, ErrorState } from "@/components/States";
import { StatusChip } from "@/components/StatusChip";
import { AfricaMap, shareFill, type MapCell } from "@/components/AfricaMap";

export const generateMetadata = pageTitle("countries.title");

type SP = Promise<Record<string, string | string[] | undefined>>;

export default async function CountriesPage({ searchParams }: { searchParams: SP }) {
  const sp = await searchParams;
  const { locale, t } = await getI18n();
  const [res, grp] = await Promise.all([apiGet<CountrySummary[]>("/api/v1/countries"), apiGet<CountryGroups>("/api/v1/country-groups")]);
  const groups = grp.ok ? groupOptions(grp.data, locale) : null;
  // ?group=<id> (any ECA grouping); older ?subregion=<name> links map onto the matching subregional office.
  const legacy: Record<string, string> = {
    "Central Africa": "sro_central", "East Africa": "sro_eastern", "North Africa": "sro_north",
    "Southern Africa": "sro_southern", "West Africa": "sro_west",
  };
  const groupId = typeof sp.group === "string" ? sp.group : typeof sp.subregion === "string" ? legacy[sp.subregion] ?? "" : "";
  const group = groupId ? findGroup(groups, groupId) : null;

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
  const inGroup = group ? new Set(group.members) : null;
  const rows = all
    .filter((c) => !inGroup || inGroup.has(c.iso3))
    .sort((a, b) => placeName(locale, a.name_en, a.name_fr).localeCompare(placeName(locale, b.name_en, b.name_fr), locale));

  return (
    <>
      {header}
      <form className="filters" method="get" action="/countries" aria-label={t("evidence.filters")}>
        <div className="field">
          <label htmlFor="group">{t("lx.region")}</label>
          <select id="group" name="group" defaultValue={group?.id ?? ""} disabled={!groups} aria-describedby={group ? "group-note" : undefined}>
            <option value="">{groups ? t("lx.allRegions") : t("grp.unavailable")}</option>
            {groups ? <CountryGroupOptions cats={groups} /> : null}
          </select>
        </div>
        <button className="btn" type="submit">
          {t("common.apply")}
        </button>
        {group ? (
          <Link className="btn btn--secondary" href="/countries">
            {t("common.reset")}
          </Link>
        ) : null}
        <p className="muted small" style={{ margin: 0 }} role="status">
          {rows.length} / {all.length} {t("countries.count")}
        </p>
      </form>
      {group ? (
        <p id="group-note" className="small">
          <strong>{group.name}</strong> · {group.count} {t("grp.countries")} · {t("grp.source")}
          {group.note ? <span className="grp-note">{group.note}</span> : null}
        </p>
      ) : null}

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
              const name = placeName(locale, c.name_en, c.name_fr);
              const share = c.indicators_total ? c.indicators_available / c.indicators_total : 0;
              if (inGroup && !inGroup.has(c.iso3)) {
                return [c.iso3, { fill: "mid", title: `${name}: ${t("grp.outside")}`, href: `/countries/${c.iso3}` }];
              }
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
            ...(group ? [{ fill: "mid", label: `${t("grp.outside")} (${group.name})` }] : []),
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
          <table className="data" aria-label={t("countries.title")}>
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
                    <Link href={`/countries/${c.iso3}`}>{placeName(locale, c.name_en, c.name_fr)}</Link>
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
