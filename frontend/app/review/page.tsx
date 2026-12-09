import type { Metadata } from "next";
import Link from "next/link";
import { apiGet } from "@/lib/api";
import { getServerToken } from "@/lib/auth-server";
import { getI18n } from "@/lib/locale-server";
import { fmtDateTime } from "@/lib/format";
import type { BriefSummary } from "@/lib/types";
import { WorkspaceShell } from "@/components/WorkspaceShell";
import { EmptyState, ErrorState } from "@/components/States";
import { StatusChip } from "@/components/StatusChip";

export const metadata: Metadata = { title: "Review" };

export default async function ReviewPage() {
  const { locale, t } = await getI18n();
  const token = await getServerToken();
  const res = token ? await apiGet<BriefSummary[]>("/api/v1/briefs", undefined, token) : null;
  const signIn = (
    <div className="callout callout--warning" role="status">
      <span className="callout__icon" aria-hidden="true">
        !
      </span>
      <div>
        <p className="callout__title">{t("auth.required")}</p>
        <p>{t("brief.signin")}</p>
        <p>
          <Link className="btn" href="/signin?next=/review">
            {t("auth.signIn")}
          </Link>
        </p>
      </div>
    </div>
  );

  return (
    <WorkspaceShell t={t} moduleId="M9" title={t("shell.review.title")} body={t("shell.review.body")}>
      <section aria-labelledby="rv-list">
        <h2 id="rv-list">{t("review.list")}</h2>
        {!res ? (
          signIn
        ) : !res.ok ? (
          res.status === 401 || res.status === 403 ? (
            signIn
          ) : (
            <ErrorState t={t} status={res.status} message={res.message} />
          )
        ) : res.data.length === 0 ? (
          <EmptyState>{t("review.none")}</EmptyState>
        ) : (
          <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="rv-list">
            <table className="data">
              <thead>
                <tr>
                  <th scope="col">{t("wb.briefTitle")}</th>
                  <th scope="col">{t("review.workflow")}</th>
                  <th scope="col">{t("brief.state")}</th>
                  <th scope="col">{t("review.created")}</th>
                </tr>
              </thead>
              <tbody>
                {res.data.map((b) => (
                  <tr key={b.id}>
                    <th scope="row">
                      <Link href={`/briefs/${b.id}`}>{b.title}</Link>
                      <div className="small muted">
                        <code>{b.id}</code>
                      </div>
                    </th>
                    <td>
                      <code>{b.workflow}</code>
                    </td>
                    <td>
                      <StatusChip kind="brief" value={b.state} locale={locale} />
                    </td>
                    <td className="nowrap">{fmtDateTime(b.created_at, locale)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </WorkspaceShell>
  );
}
