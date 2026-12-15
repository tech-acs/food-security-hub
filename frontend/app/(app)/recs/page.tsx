import type { Metadata } from "next";
import Link from "next/link";
import { apiGet } from "@/lib/api";
import { getI18n } from "@/lib/locale-server";
import { fmtInt } from "@/lib/format";
import type { CountryGroups, RecSummary } from "@/lib/types";
import { EmptyState, ErrorState } from "@/components/States";

export const metadata: Metadata = { title: "RECs and groupings" };

/**
 * The eight RECs (each with a profile) and the other ECA groupings: the five subregional offices and the other
 * ECAStats classifications. One membership source for all of them (ECA country groupings, ECAStats snapshot); each
 * caveat is shown next to its group.
 */
export default async function RecsPage() {
  const { locale, t } = await getI18n();
  const fr = locale === "fr";
  const [res, grp] = await Promise.all([apiGet<RecSummary[]>("/api/v1/recs"), apiGet<CountryGroups>("/api/v1/country-groups")]);
  const names = new Map<string, string>();
  if (grp.ok) for (const c of grp.data.categories) for (const g of c.groups) for (const m of g.members) names.set(m.iso3, fr ? m.name_fr : m.name_en);
  return (
    <>
      <div className="page-header">
        <p className="eyebrow">M8</p>
        <h1>{t("recs.title")}</h1>
        <p className="lede">{t("rec.membership")}</p>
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
                <th scope="col">{t("recs.rec")}</th>
                <th scope="col" className="num">
                  {t("rec.members")}
                </th>
                <th scope="col">{t("rec.verification")}</th>
              </tr>
            </thead>
            <tbody>
              {res.data.map((r) => {
                const note = fr ? r.note_fr ?? r.verification_note : r.verification_note;
                return (
                  <tr key={r.code}>
                    <th scope="row">
                      <Link href={`/recs/${encodeURIComponent(r.code)}`}>
                        {r.code} · {fr ? r.name_fr : r.name_en}
                      </Link>
                    </th>
                    <td className="num">{r.count ?? r.members.length}</td>
                    <td className="reason">{note ? <span className="grp-note">{note}</span> : <span className="muted">{t("recs.noCaveat")}</span>}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <section aria-labelledby="grp-h" className="grp-section">
        <h2 id="grp-h">{t("grp.others")}</h2>
        <p className="muted">{t("grp.othersIntro")}</p>
        {!grp.ok ? (
          <ErrorState t={t} status={grp.status} message={grp.message} />
        ) : (
          grp.data.categories
            .filter((c) => c.id !== "rec")
            .map((c) => (
              <div key={c.id}>
                <h3>{fr ? c.name_fr : c.name}</h3>
                <div className="table-wrap" tabIndex={0} role="region" aria-label={fr ? c.name_fr : c.name}>
                  <table className="data">
                    <thead>
                      <tr>
                        <th scope="col">{t("recs.group")}</th>
                        <th scope="col" className="num">
                          {t("rec.members")}
                        </th>
                        <th scope="col">{t("recs.memberList")}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {c.groups.map((g) => {
                        const note = fr ? g.note_fr : g.note;
                        return (
                          <tr key={g.id}>
                            <th scope="row">{fr ? g.name_fr : g.name}</th>
                            <td className="num">{fmtInt(g.count, locale)}</td>
                            <td className="small">
                              {g.id === "africa"
                                ? t("recs.all54")
                                : g.members.map((m, i) => (
                                    <span key={m.iso3}>
                                      {i > 0 ? ", " : ""}
                                      <Link href={`/countries/${m.iso3}`}>{names.get(m.iso3) ?? m.iso3}</Link>
                                    </span>
                                  ))}
                              {note ? <span className="grp-note">{note}</span> : null}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            ))
        )}
        <p className="small muted">{t("grp.source")}</p>
      </section>
    </>
  );
}
