import type { Metadata } from "next";
import Link from "next/link";
import { apiGet } from "@/lib/api";
import { getI18n } from "@/lib/locale-server";
import { fmtDateTime, na } from "@/lib/format";
import type { Publication } from "@/lib/types";
import { EmptyState, ErrorState } from "@/components/States";
import { StatusChip } from "@/components/StatusChip";
import { PublicationDownloads } from "@/components/PublicationDownloads";
import { OffsetPager } from "@/components/OffsetPager";

const PAGE = 50;

export const metadata: Metadata = { title: "Approved product library" };

export default async function LibraryPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const sp = await searchParams;
  const history = sp.history === "1";
  const oRaw = typeof sp.offset === "string" ? Number.parseInt(sp.offset, 10) : 0;
  const offset = Number.isFinite(oRaw) && oRaw > 0 ? oRaw : 0;
  const { locale, t } = await getI18n();
  const res = await apiGet<Publication[]>("/api/v1/publications", { include_history: history ? "true" : undefined, offset, limit: PAGE });
  const hrefFor = (o: number) => `/library?${history ? "history=1&" : ""}offset=${o}`;

  return (
    <>
      <div className="page-header">
        <p className="eyebrow">
          <Link href="/modules/M9">M9</Link> · M5
        </p>
        <h1>{t("lib.title")}</h1>
        <p className="lede">{t("lib.intro")}</p>
      </div>
      <form className="filters" method="get" action="/library">
        <div className="field field--check">
          <input id="lib-history" type="checkbox" name="history" value="1" defaultChecked={history} />
          <label htmlFor="lib-history">
            {t("lib.includeHistory")}
            <span className="small muted" style={{ display: "block", fontWeight: 400 }}>
              {t("lib.includeHistoryHint")}
            </span>
          </label>
        </div>
        <button className="btn" type="submit">
          {t("common.apply")}
        </button>
      </form>
      <section aria-labelledby="lib-h">
        <h2 id="lib-h">
          {history ? t("lib.allReleases") : t("lib.current")}
          {res.ok && offset === 0 && res.data.length < PAGE ? ` (${res.data.length})` : ""}
        </h2>
        {!res.ok ? (
          <ErrorState t={t} status={res.status} message={res.message} />
        ) : res.data.length === 0 ? (
          <EmptyState>{t("lib.none")}</EmptyState>
        ) : (
          <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="lib-h">
            <table className="data">
              <thead>
                <tr>
                  <th scope="col">{t("wb.briefTitle")}</th>
                  <th scope="col">{t("review.workflow")}</th>
                  <th scope="col">{t("brief.version")}</th>
                  <th scope="col">{t("lib.kind")}</th>
                  <th scope="col">{t("pub.status")}</th>
                  <th scope="col">{t("lib.date")}</th>
                  <th scope="col">{t("lib.downloads")}</th>
                </tr>
              </thead>
              <tbody>
                {res.data.map((p) => (
                  <tr key={p.id}>
                    <th scope="row">
                      <Link href={`/briefs/${p.brief_id}?version=${p.brief_version}`}>{p.brief_title ?? p.brief_id}</Link>
                      {p.note ? (
                        <div className="small">
                          <strong>{p.kind === "correction" ? t("pub.correctionNote") : t("pub.note")}:</strong> {p.note}
                        </div>
                      ) : null}
                    </th>
                    <td>
                      <code>{p.workflow ?? na(locale)}</code>
                    </td>
                    <td className="nowrap">v{p.brief_version}</td>
                    <td>{t(`pubkind.${p.kind}` as "pubkind.original")}</td>
                    <td>
                      <StatusChip kind="publication" value={p.status} locale={locale} label={t(`pubst.${p.status}` as "pubst.current")} />
                    </td>
                    <td className="nowrap">{fmtDateTime(p.published_at, locale)}</td>
                    <td>
                      <PublicationDownloads pub={p} t={t} locale={locale} compact />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {res.ok ? <OffsetPager t={t} locale={locale} offset={offset} limit={PAGE} count={res.data.length} hrefFor={hrefFor} /> : null}
        <p className="small muted">{t("lib.checksumHint")}</p>
      </section>
    </>
  );
}
