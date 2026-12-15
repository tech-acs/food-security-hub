"use client";

import { fmtDateTime, na } from "@/lib/format";
import { useI18n } from "../Providers";
import { ApiError, Loading, useApi } from "./common";
import { InvitationsPanel } from "./InvitationsPanel";
import type { AuditRow } from "./types";
import { UserAnalyticsPanel } from "./UserAnalytics";
import { UsersPanel } from "./UsersPanel";

function detailText(d: Record<string, unknown>): string {
  return Object.entries(d)
    .map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : String(v)}`)
    .join(" · ");
}

/** Audit log, newest first (the order is part of the record). */
function AuditLog({ token }: { token: string }) {
  const { locale, t } = useI18n();
  const q = useApi<AuditRow[]>("/api/v1/admin/audit", token, { limit: 200 });
  return (
    <section aria-labelledby="audit-title" className="adm-section">
      <h2 id="audit-title">{t("con.audit.title")}</h2>
      <p className="muted small">{t("con.audit.intro")}</p>
      {!q.data ? (
        <Loading />
      ) : !q.data.ok ? (
        <ApiError r={q.data} />
      ) : q.data.data.length === 0 ? (
        <p className="state state--empty">{t("state.empty")}</p>
      ) : (
        <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="audit-title">
          <table className="data data--compact">
            <thead>
              <tr>
                <th scope="col">{t("con.audit.when")}</th>
                <th scope="col">{t("con.audit.action")}</th>
                <th scope="col">{t("con.audit.actor")}</th>
                <th scope="col">{t("con.audit.target")}</th>
                <th scope="col">{t("common.details")}</th>
              </tr>
            </thead>
            <tbody>
              {q.data.data.map((a) => (
                <tr key={a.id}>
                  <td className="nowrap small">{fmtDateTime(a.at, locale)}</td>
                  <td className="nowrap">
                    <code>{a.action}</code>
                  </td>
                  <td className="small">{a.actor}</td>
                  <td className="small">{a.target ?? (a.entity_id ? `${a.entity_type}:${a.entity_id.slice(0, 8)}` : na(locale))}</td>
                  <td className="small reason">{detailText(a.detail) || na(locale)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

/** Users tab: analytics, accounts, invitations, audit log. */
export function UsersTab({ token, selfId }: { token: string; selfId: string }) {
  return (
    <>
      <UserAnalyticsPanel token={token} />
      <UsersPanel token={token} selfId={selfId} />
      <InvitationsPanel token={token} />
      <AuditLog token={token} />
    </>
  );
}
