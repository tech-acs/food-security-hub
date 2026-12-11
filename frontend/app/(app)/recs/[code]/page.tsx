import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { apiGet } from "@/lib/api";
import { getI18n } from "@/lib/locale-server";
import { fmtDate } from "@/lib/format";
import type { CountrySummary, RecProfile } from "@/lib/types";
import { ErrorState } from "@/components/States";
import { StatusChip } from "@/components/StatusChip";

type SP = Promise<Record<string, string | string[] | undefined>>;

export async function generateMetadata({ params }: { params: Promise<{ code: string }> }): Promise<Metadata> {
  const { code } = await params;
  return { title: decodeURIComponent(code).toUpperCase() };
}

export default async function RecPage({ params, searchParams }: { params: Promise<{ code: string }>; searchParams: SP }) {
  const { code: raw } = await params;
  const sp = await searchParams;
  const code = decodeURIComponent(raw).toUpperCase();
  const on = typeof sp.on === "string" && /^\d{4}-\d{2}-\d{2}$/.test(sp.on) ? sp.on : "";
  const { locale, t } = await getI18n();
  const [res, countries] = await Promise.all([
    apiGet<RecProfile>(`/api/v1/recs/${encodeURIComponent(code)}/profile`, { on }),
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
  const names = new Map((countries.ok ? countries.data : []).map((c) => [c.iso3, locale === "fr" ? c.name_fr : c.name_en]));
  const name = locale === "fr" ? rec.name_fr : rec.name_en;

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
          {t("rec.members")} {fmtDate(rec.as_of, locale)}: {rec.members.length}
        </p>
      </div>

      {rec.verification_note ? (
        <div className="callout callout--warning" role="note">
          <span className="callout__icon" aria-hidden="true">
            !
          </span>
          <div>
            <p className="callout__title">{t("rec.verification")}</p>
            <p>{rec.verification_note}</p>
          </div>
        </div>
      ) : null}
      <div className="callout callout--info">
        <span className="callout__icon" aria-hidden="true">
          ⓘ
        </span>
        <p>{note}</p>
      </div>

      <form className="filters" method="get" action={`/recs/${encodeURIComponent(rec.code)}`}>
        <div className="field">
          <label htmlFor="rec-on">{t("rec.asOf")}</label>
          <input id="rec-on" type="date" name="on" defaultValue={on || rec.as_of} />
        </div>
        <button className="btn" type="submit">
          {t("common.apply")}
        </button>
      </form>

      <section aria-labelledby="rec-cov">
        <h2 id="rec-cov">{t("rec.coverage")}</h2>
        <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="rec-cov">
          <table className="data">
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
