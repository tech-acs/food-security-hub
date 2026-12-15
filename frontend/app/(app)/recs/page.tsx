import type { Metadata } from "next";
import Link from "next/link";
import { apiGet } from "@/lib/api";
import { getI18n } from "@/lib/locale-server";
import { na } from "@/lib/format";
import type { RecSummary } from "@/lib/types";
import { EmptyState, ErrorState } from "@/components/States";

export const metadata: Metadata = { title: "RECs" };

export default async function RecsPage() {
  const { locale, t } = await getI18n();
  const res = await apiGet<RecSummary[]>("/api/v1/recs");
  return (
    <>
      <div className="page-header">
        <p className="eyebrow">M8</p>
        <h1>{locale === "fr" ? "Communautés économiques régionales" : "Regional economic communities"}</h1>
      </div>
      {!res.ok ? (
        <ErrorState t={t} status={res.status} message={res.message} />
      ) : res.data.length === 0 ? (
        <EmptyState>{t("state.empty")}</EmptyState>
      ) : (
        <div className="table-wrap" tabIndex={0} role="region" aria-label={t("nav.recs")}>
          <table className="data">
            <thead>
              <tr>
                <th scope="col">{t("nav.recs")}</th>
                <th scope="col" className="num">
                  {locale === "fr" ? "Membres" : "Members"}
                </th>
                <th scope="col">{t("rec.verification")}</th>
              </tr>
            </thead>
            <tbody>
              {res.data.map((r) => (
                <tr key={r.code}>
                  <th scope="row">
                    <Link href={`/recs/${encodeURIComponent(r.code)}`}>
                      {r.code} · {locale === "fr" ? r.name_fr : r.name_en}
                    </Link>
                  </th>
                  <td className="num">{r.members.length}</td>
                  <td className="reason">
                    {r.verification_note ? (
                      <>
                        <span aria-hidden="true">! </span>
                        {r.verification_note}
                      </>
                    ) : (
                      na(locale)
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
