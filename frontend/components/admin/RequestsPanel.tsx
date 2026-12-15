"use client";

import { Fragment, useEffect, useState } from "react";
import { fmtDate, na } from "@/lib/format";
import type { MessageKey } from "@/lib/i18n";
import { useI18n } from "../Providers";
import { ApiError, Loading, useApi } from "./common";
import { RequestDetailView } from "./RequestDetail";
import { REQUEST_STATUSES, type RequestList, type RequestRow } from "./types";

/** Badge for a request: overdue first; a closed request says how it ended. */
export function RequestBadge({ r }: { r: Pick<RequestRow, "status" | "resolution" | "overdue"> }) {
  const { t } = useI18n();
  if (r.overdue) return <span className="rq-badge rq-badge--overdue">{t("con.rq.overdue")}</span>;
  if (r.status === "closed") {
    const good = r.resolution === "fulfilled" || r.resolution === "already_available";
    return (
      <span className={`rq-badge ${good ? "rq-badge--closed-good" : "rq-badge--closed"}`}>
        {t("con.rq.status.closed")}
        {r.resolution ? ` · ${t(`con.rq.res.${r.resolution}` as MessageKey)}` : ""}
      </span>
    );
  }
  return <span className={`rq-badge rq-badge--${r.status}`}>{t(`con.rq.status.${r.status}` as MessageKey)}</span>;
}

/** Triage queue for public data requests. */
export function RequestsPanel({ token }: { token: string }) {
  const { locale, t } = useI18n();
  const [filter, setFilter] = useState<string>("all");
  const [q, setQ] = useState("");
  const [dq, setDq] = useState("");
  const [open, setOpen] = useState<string | null>(null);

  useEffect(() => {
    const id = setTimeout(() => setDq(q.trim()), 300);
    return () => clearTimeout(id);
  }, [q]);

  const query = {
    status: filter !== "all" && filter !== "overdue" ? filter : undefined,
    overdue: filter === "overdue" ? "true" : undefined,
    q: dq || undefined,
  };
  const list = useApi<RequestList>("/api/v1/admin/data-requests", token, query);

  if (!list.data) return <Loading />;
  if (!list.data.ok) return <ApiError r={list.data} />;
  const { requests, counts, mail_configured } = list.data.data;
  const pills: { id: string; label: string; n: number }[] = [
    { id: "all", label: t("common.all"), n: counts.all },
    ...REQUEST_STATUSES.map((s) => ({ id: s, label: t(`con.rq.status.${s}` as MessageKey), n: counts[s] })),
    { id: "overdue", label: t("con.rq.overdue"), n: counts.overdue },
  ];

  return (
    <section aria-labelledby="rq-title" className="adm-section">
      <h2 id="rq-title">{t("con.rq.title")}</h2>
      <p className="muted">{t("con.rq.intro")}</p>
      {!mail_configured ? (
        <p className="callout callout--info" role="status">
          {t("con.mailOff")}
        </p>
      ) : null}
      <div className="seg" role="group" aria-label={t("con.rq.filter")}>
        {pills.map((p) => (
          <button key={p.id} type="button" className="seg__btn" aria-pressed={filter === p.id} onClick={() => setFilter(p.id)}>
            {p.label}
            <span className="seg__count">{p.n}</span>
          </button>
        ))}
      </div>
      <div className="adm-toolbar">
        <div className="field">
          <label htmlFor="rq-q">{t("con.rq.search")}</label>
          <input id="rq-q" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("con.rq.searchHint")} />
        </div>
        {list.loading ? <span className="small muted">{t("state.loading")}</span> : null}
      </div>
      {requests.length === 0 ? (
        <p className="state state--empty">{t("con.rq.none")}</p>
      ) : (
        <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="rq-title">
          <table className="data">
            <thead>
              <tr>
                <th scope="col">{t("con.rq.reference")}</th>
                <th scope="col">{t("common.status")}</th>
                <th scope="col">{t("common.indicators")}</th>
                <th scope="col">{t("con.rq.requester")}</th>
                <th scope="col">{t("con.rq.assignee")}</th>
                <th scope="col">{t("con.rq.received")}</th>
                <th scope="col">
                  <span className="visually-hidden">{t("users.actions")}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {requests.map((r) => (
                <Fragment key={r.id}>
                  <tr>
                    <td className="nowrap">
                      <code>{r.reference}</code>
                    </td>
                    <td>
                      <span className="chip-row">
                        <RequestBadge r={r} />
                        {r.priority !== "normal" ? <span className="tag">{t(`con.rq.prio.${r.priority}` as MessageKey)}</span> : null}
                      </span>
                    </td>
                    <td className="small">
                      {r.indicator_ids.length ? r.indicator_ids.join(", ") : na(locale)}
                      {r.topic ? <div className="muted">{r.topic}</div> : null}
                    </td>
                    <td>
                      {r.name}
                      <div className="small muted">
                        {r.email}
                        {r.organization ? ` · ${r.organization}` : ""}
                      </div>
                    </td>
                    <td className="small">{r.assigned_to ?? na(locale)}</td>
                    <td className="nowrap small">
                      {fmtDate(r.created_at, locale)}
                      {r.target_date ? (
                        <div className={r.overdue ? "" : "muted"}>
                          {t("con.rq.target")}: {fmtDate(r.target_date, locale)}
                        </div>
                      ) : null}
                    </td>
                    <td>
                      <button
                        type="button"
                        className="btn btn--secondary btn--small"
                        aria-expanded={open === r.id}
                        aria-controls={`rq-detail-${r.id}`}
                        onClick={() => setOpen(open === r.id ? null : r.id)}
                      >
                        {open === r.id ? t("con.hide") : t("common.details")}
                      </button>
                    </td>
                  </tr>
                  {open === r.id ? (
                    <tr className="adm-detail" id={`rq-detail-${r.id}`}>
                      <td colSpan={7}>
                        <RequestDetailView id={r.id} token={token} onChanged={list.reload} />
                      </td>
                    </tr>
                  ) : null}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
