"use client";

import type { Locale } from "@/lib/i18n";
import { Fragment, useState } from "react";
import { apiRequest } from "@/lib/api";
import { fmtDateTime, fmtInt, na } from "@/lib/format";
import type { MessageKey } from "@/lib/i18n";
import { useI18n } from "../Providers";
import type { Tone } from "../StatusChip";
import { ApiError, errText, Loading, Notice, ToneChip, useApi } from "./common";
import { diagLine, LEVEL_TONE } from "./MonitorOverview";
import type { IssueDetail, SystemIssue } from "./types";

const SETTABLE = ["open", "investigating", "resolved", "ignored"] as const; // "regression" is set by the system only
const FILTERS = ["active", "open", "investigating", "regression", "resolved", "ignored"] as const;
export const ISSUE_TONE: Record<SystemIssue["status"], Tone> = {
  open: "critical",
  regression: "critical",
  investigating: "warning",
  resolved: "good",
  ignored: "neutral",
};
const SEVERITY_TONE: Record<SystemIssue["severity"], Tone> = { low: "neutral", medium: "warning", critical: "critical" };

function IssueEditor({ id, token, onSaved }: { id: string; token: string; onSaved: () => void }) {
  const { locale, t } = useI18n();
  const q = useApi<IssueDetail>(`/api/v1/admin/system/issues/${encodeURIComponent(id)}`, token);
  if (!q.data) return <Loading />;
  if (!q.data.ok) return <ApiError r={q.data} />;
  const d = q.data.data;
  return (
    <IssueForm
      key={`${d.status}|${d.assignee}|${d.resolution_note}`}
      d={d}
      token={token}
      locale={locale}
      t={t}
      onSaved={() => {
        q.reload();
        onSaved();
      }}
    />
  );
}

function IssueForm({
  d,
  token,
  locale,
  t,
  onSaved,
}: {
  d: IssueDetail;
  token: string;
  locale: Locale;
  t: (k: MessageKey) => string;
  onSaved: () => void;
}) {
  const [status, setStatus] = useState<string>(d.status === "regression" ? "open" : d.status);
  const [assignee, setAssignee] = useState(d.assignee ?? "");
  const [note, setNote] = useState(d.resolution_note ?? "");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const changed = status !== d.status || assignee !== (d.assignee ?? "") || note !== (d.resolution_note ?? "");

  async function save() {
    setBusy(true);
    setError(null);
    const r = await apiRequest<SystemIssue>(`/api/v1/admin/system/issues/${encodeURIComponent(d.id)}`, {
      method: "PATCH",
      token,
      body: { status, assignee, resolution_note: note },
    });
    setBusy(false);
    if (!r.ok) return setError(errText(r));
    onSaved();
  }

  return (
    <div>
      <Notice error={error} notice={null} />
      <div className="adm-form-grid">
        <div className="field">
          <label htmlFor={`is-${d.id}`}>{t("common.status")}</label>
          <select id={`is-${d.id}`} value={status} onChange={(e) => setStatus(e.target.value)}>
            {SETTABLE.map((s) => (
              <option key={s} value={s}>
                {t(`con.iss.s.${s}` as MessageKey)}
              </option>
            ))}
          </select>
          {d.status === "regression" ? <p className="small muted">{t("con.iss.regressionHint")}</p> : null}
        </div>
        <div className="field">
          <label htmlFor={`ia-${d.id}`}>{t("con.rq.assignee")}</label>
          <input id={`ia-${d.id}`} type="text" value={assignee} onChange={(e) => setAssignee(e.target.value)} />
        </div>
      </div>
      <div className="field">
        <label htmlFor={`in-${d.id}`}>{t("con.iss.note")}</label>
        <textarea id={`in-${d.id}`} rows={2} value={note} onChange={(e) => setNote(e.target.value)} />
      </div>
      <p>
        <button type="button" className="btn" disabled={busy || !changed} onClick={save}>
          {t("common.save")}
        </button>
      </p>
      {d.latest_stack ? (
        <>
          <h5>{t("con.iss.stack")}</h5>
          <pre className="adm-pre">{d.latest_stack}</pre>
        </>
      ) : null}
      <h5>{t("con.iss.events")}</h5>
      <ul className="adm-log">
        {d.events.map((e) => (
          <li key={e.id}>
            <ToneChip tone={LEVEL_TONE[e.level]} label={e.level} />
            <span className="adm-log__text">{diagLine(e)}</span>
          </li>
        ))}
      </ul>
      {d.reports.length ? (
        <>
          <h5>{t("con.iss.reports")}</h5>
          <ul className="adm-history">
            {d.reports.map((r) => (
              <li key={r.id}>
                {fmtDateTime(r.created_at, locale)} · {r.kind} · {r.message}
              </li>
            ))}
          </ul>
        </>
      ) : null}
    </div>
  );
}

/** Issues: events grouped by fingerprint, with filter chips, detail and triage. */
export function MonitorIssues({ token }: { token: string }) {
  const { locale, t } = useI18n();
  const [filter, setFilter] = useState<string>("active");
  const [open, setOpen] = useState<string | null>(null);
  const q = useApi<{ issues: SystemIssue[]; counts: Record<string, number> }>("/api/v1/admin/system/issues", token, { status: filter });
  if (!q.data) return <Loading />;
  if (!q.data.ok) return <ApiError r={q.data} />;
  const { issues, counts } = q.data.data;
  const count = (f: string) => (f === "active" ? (counts.open ?? 0) + (counts.investigating ?? 0) + (counts.regression ?? 0) : (counts[f] ?? 0));
  return (
    <>
      <div className="seg" role="group" aria-label={t("con.iss.filter")}>
        {FILTERS.map((f) => (
          <button key={f} type="button" className="seg__btn" aria-pressed={filter === f} onClick={() => setFilter(f)}>
            {t(`con.iss.s.${f}` as MessageKey)}
            <span className="seg__count">{count(f)}</span>
          </button>
        ))}
      </div>
      {issues.length === 0 ? (
        <p className="state state--empty">{t("con.iss.none")}</p>
      ) : (
        <div className="table-wrap" tabIndex={0} role="region" aria-label={t("con.mon.v.issues")}>
          <table className="data" aria-label={t("con.mon.v.issues")}>
            <thead>
              <tr>
                <th scope="col">{t("con.iss.issue")}</th>
                <th scope="col">{t("common.status")}</th>
                <th scope="col">{t("admin.severity")}</th>
                <th scope="col">{t("admin.count")}</th>
                <th scope="col">{t("con.iss.lastSeen")}</th>
                <th scope="col">
                  <span className="visually-hidden">{t("users.actions")}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {issues.map((i) => (
                <Fragment key={i.id}>
                  <tr>
                    <td>
                      {i.title}
                      <div className="small muted">
                        {i.source} · {i.route ?? na(locale)}
                        {i.assignee ? ` · ${i.assignee}` : ""}
                      </div>
                    </td>
                    <td>
                      <ToneChip tone={ISSUE_TONE[i.status]} label={t(`con.iss.s.${i.status}` as MessageKey)} />
                    </td>
                    <td>
                      <ToneChip tone={SEVERITY_TONE[i.severity]} label={t(`con.iss.sev.${i.severity}` as MessageKey)} />
                    </td>
                    <td>{fmtInt(i.count, locale)}</td>
                    <td className="small nowrap">
                      {fmtDateTime(i.last_seen, locale)}
                      <div className="muted">
                        {t("con.iss.firstSeen")} {fmtDateTime(i.first_seen, locale)}
                      </div>
                    </td>
                    <td>
                      <button type="button" className="btn btn--secondary btn--small" aria-expanded={open === i.id} onClick={() => setOpen(open === i.id ? null : i.id)}>
                        {open === i.id ? t("con.hide") : t("common.details")}
                      </button>
                    </td>
                  </tr>
                  {open === i.id ? (
                    <tr className="adm-detail">
                      <td colSpan={6}>
                        <IssueEditor id={i.id} token={token} onSaved={q.reload} />
                      </td>
                    </tr>
                  ) : null}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
