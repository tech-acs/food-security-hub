import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { cache } from "react";
import { apiGet } from "@/lib/api";
import { getI18n } from "@/lib/locale-server";
import { fill } from "@/lib/m1";
import type { CountrySummary, RecProfile } from "@/lib/types";
import { AfricaMap, type MapCell } from "@/components/AfricaMap";
import { ErrorState } from "@/components/States";
import { StatusChip } from "@/components/StatusChip";
import { placeName } from "@/lib/i18n";

type SP = Promise<Record<string, string | string[] | undefined>>;

// One API call shared by the page title and the page.
const getRec = cache((code: string) => apiGet<RecProfile>(`/api/v1/recs/${encodeURIComponent(code)}/profile`));

export async function generateMetadata({ params }: { params: Promise<{ code: string }> }): Promise<Metadata> {
  const code = decodeURIComponent((await params).code).toUpperCase();
  const [{ locale }, res] = await Promise.all([getI18n(), getRec(code)]);
  return { title: res.ok ? `${code} · ${placeName(locale, res.data.rec.name_en, res.data.rec.name_fr)}` : code };
}

export default async function RecPage({ params }: { params: Promise<{ code: string }>; searchParams: SP }) {
  const { code: raw } = await params;
  const code = decodeURIComponent(raw).toUpperCase();
  const { locale, t } = await getI18n();
  const [res, countries] = await Promise.all([
    getRec(code),
    apiGet<CountrySummary[]>("/api/v1/countries"),
  ]);
  if (!res.ok) {
    if (res.status === 404) notFound();
    return (
      <>
        <h1>{code}</h1>
        <ErrorState t={t} status={res.status} message={res.message} />
      </>
    );
  }
  const { rec, coverage, note } = res.data;
  const names = new Map((countries.ok ? countries.data : []).map((c) => [c.iso3, placeName(locale, c.name_en, c.name_fr)]));
  const name = placeName(locale, rec.name_en, rec.name_fr);
  const caveat = locale === "fr" ? rec.note_fr ?? rec.verification_note : rec.verification_note;

  return (
    <>
      <p className="breadcrumb">
        <Link href="/recs">{t("nav.recs")}</Link> / {rec.code}
      </p>
      <div className="page-header">
        <p className="eyebrow">M8 · REC</p>
        <h1>
          {name} ({rec.code})
        </h1>
        <p className="lede">
          {t("rec.members")}: {rec.count ?? rec.members.length} · {t("rec.membershipShort")}
        </p>
      </div>

      <AfricaMap
        id="rec-map"
        title={fill(t("recs.mapMembers"), { rec: rec.code })}
        description={fill(t("recs.mapMembersDesc"), { rec: rec.code })}
        cells={Object.fromEntries(
          [...names].map(([iso3, n]): [string, MapCell] => {
            const member = rec.members.includes(iso3);
            return [iso3, { fill: member ? "s4" : "mid", title: `${n}: ${t(member ? "recs.mapMember" : "recs.mapNotMember")}`, href: `/countries/${iso3}` }];
          }),
        )}
        legend={[
          { fill: "s4", label: t("recs.mapMember") },
          { fill: "mid", label: t("recs.mapNotMember") },
        ]}
        missingLabel={t("map.noData")}
        otherLabel={t("map.other")}
        disclaimer={t("map.disclaimer")}
      />

      {caveat ? (
        <div className="callout callout--warning" role="note">
          <span className="callout__icon" aria-hidden="true">
            !
          </span>
          <div>
            <p className="callout__title">{t("rec.verification")}</p>
            <p>{caveat}</p>
          </div>
        </div>
      ) : null}
      <div className="callout callout--info">
        <span className="callout__icon" aria-hidden="true">
          ⓘ
        </span>
        <p>{note}</p>
      </div>

      <section>
        <h2 id="rec-cov">{t("rec.coverage")}</h2>
        <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="rec-cov">
          <table className="data" aria-labelledby="rec-cov">
            <thead>
              <tr>
                <th scope="col">{t("common.country")}</th>
                {coverage.map((c) => (
                  <th scope="col" key={c.indicator_id}>
                    {c.indicator_name}
                    <br />
                    <code className="muted" style={{ fontWeight: 400 }}>
                      {c.indicator_id}
                    </code>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rec.members.map((iso) => (
                <tr key={iso}>
                  <th scope="row" className="nowrap">
                    <Link href={`/countries/${iso}`}>{names.get(iso) ?? iso}</Link> <code className="muted">{iso}</code>
                  </th>
                  {coverage.map((c) => {
                    const has = c.countries_with_data.includes(iso);
                    return (
                      <td key={c.indicator_id}>
                        <StatusChip kind="availability" value={has ? "available" : "missing"} locale={locale} />
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr>
                <th scope="row">{t("overview.withData")}</th>
                {coverage.map((c) => (
                  <td key={c.indicator_id} className="num">
                    {c.countries_with_data.length} / {rec.members.length}
                  </td>
                ))}
              </tr>
            </tfoot>
          </table>
        </div>
      </section>
    </>
  );
}
