"use client";

import { useState } from "react";
import { apiRequest } from "@/lib/api";
import { fmtDate, fmtDateTime, na } from "@/lib/format";
import type { MessageKey } from "@/lib/i18n";
import { useI18n } from "../Providers";
import { ApiError, dash, errText, Loading, Notice, useApi } from "./common";
import { FulfilPanel } from "./FulfilPanel";
import { RequestBadge } from "./RequestsPanel";
import { PRIORITIES, REQUEST_STATUSES, RESOLUTIONS, type RequestDetail } from "./types";

/** One request: every field, triage, the two message boxes, fulfilment and the event history. */
export function RequestDetailView({ id, token, onChanged }: { id: string; token: string; onChanged: () => void }) {
  const q = useApi<RequestDetail>(`/api/v1/admin/data-requests/${encodeURIComponent(id)}`, token);
  const [saved, setSaved] = useState<RequestDetail | null>(null);
  if (!q.data) return <Loading />;
  if (!q.data.ok) return <ApiError r={q.data} />;
  const d = saved ?? q.data.data;
  const onSaved = (x: RequestDetail) => {
    setSaved(x);
    onChanged();
  };
  return (
    <RequestEditor
      key={d.events.length}
      d={d}
      token={token}
      onSaved={onSaved}
      onFulfilChanged={() => {
        setSaved(null);
        q.reload();
      }}
    />
  );
}

function RequestEditor({
  d,
  token,
  onSaved,
  onFulfilChanged,
}: {
  d: RequestDetail;
  token: string;
  onSaved: (d: RequestDetail) => void;
  onFulfilChanged: () => void;
}) {
  const { locale, t } = useI18n();
  const [status, setStatus] = useState<string>(d.status);
  const [resolution, setResolution] = useState<string>(d.resolution ?? "");
  const [assignee, setAssignee] = useState(d.assigned_to ?? "");
  const [priority, setPriority] = useState(d.priority);
  const [target, setTarget] = useState(d.target_date ?? "");
  const [note, setNote] = useState(d.admin_note ?? "");
  const [message, setMessage] = useState(d.message_to_requester ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function patch(body: Record<string, unknown>) {
    setBusy(true);
    setError(null);
    const r = await apiRequest<RequestDetail>(`/api/v1/admin/data-requests/${encodeURIComponent(d.id)}`, { method: "PATCH", token, body });
    setBusy(false);
    if (!r.ok) return setError(errText(r));
    setNotice(t("users.saved"));
    onSaved(r.data);
  }

  const handlingChanged = assignee !== (d.assigned_to ?? "") || priority !== d.priority || target !== (d.target_date ?? "");
  const statusChanged = status !== d.status || (status === "closed" && resolution !== (d.resolution ?? ""));
  const textsChanged = note !== (d.admin_note ?? "") || message !== (d.message_to_requester ?? "");
  const fields: [MessageKey, string][] = [
    ["con.rq.f.requester", `${d.name} <${d.email}>`],
    ["con.rq.f.organization", dash(d.organization, locale)],
    ["con.rq.f.roleTitle", dash(d.role_title, locale)],
    ["con.rq.f.basedIn", dash(d.country, locale)],
    ["con.rq.f.contact", d.contact_ok ? t("common.yes") : t("con.rq.noContact")],
    ["con.rq.f.language", d.language.toUpperCase()],
    ["con.rq.f.topic", dash(d.topic, locale)],
    ["common.indicators", d.indicator_ids.length ? d.indicator_ids.map((x, i) => `${d.indicator_names[i] ?? x} (${x})`).join("; ") : na(locale)],
    ["common.countries", d.country_codes.length ? d.country_codes.join(", ") : t("con.rq.notSaid")],
    ["con.rq.f.scope", dash(d.spatial_scope, locale)],
    ["common.period", [d.time_period, d.period_start || d.period_end ? `${d.period_start ?? "…"} – ${d.period_end ?? "…"}` : null].filter(Boolean).join(" · ") || na(locale)],
    ["con.rq.f.format", dash(d.format_preferred, locale)],
    ["con.rq.f.seen", `${dash(d.seen_on_platform, locale)}${d.seen_link ? ` · ${d.seen_link}` : ""}`],
    ["con.rq.f.reason", dash(d.reason, locale)],
    ["con.rq.f.neededBy", d.needed_by === "no_deadline" ? t("con.rq.noDeadline") : dash(d.needed_by, locale)],
    ["con.rq.received", fmtDateTime(d.created_at, locale)],
  ];

  return (
    <div className="adm-request">
      <p className="chip-row">
        <code>{d.reference}</code> <RequestBadge r={d} />
      </p>
      <Notice error={error} notice={notice} />
      <dl className="kv kv--compact">
        {fields.map(([k, v]) => (
          <div key={k}>
            <dt>{t(k)}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>
      <h4>{t("con.rq.f.description")}</h4>
      <p className="adm-pre">{d.description}</p>
      {d.already_available.length ? (
        <p className="callout callout--info">
          {t("con.rq.available")}{" "}
          {d.already_available
            .map((a) => `${a.indicator_id}: ${a.countries_with_data} ${t("common.countries").toLowerCase()} (${fmtDate(a.first_period, locale)} – ${fmtDate(a.last_period, locale)})`)
            .join("; ")}
        </p>
      ) : null}

      <div className="adm-boxes">
        <div className="adm-box">
          <h4>{t("con.rq.statusBox")}</h4>
          <div className="field">
            <label htmlFor={`st-${d.id}`}>{t("common.status")}</label>
            <select id={`st-${d.id}`} value={status} onChange={(e) => setStatus(e.target.value)}>
              {REQUEST_STATUSES.map((s) => (
                <option key={s} value={s}>
                  {t(`con.rq.status.${s}` as MessageKey)}
                </option>
              ))}
            </select>
          </div>
          {status === "closed" ? (
            <div className="field">
              <label htmlFor={`res-${d.id}`}>{t("con.rq.resolution")}</label>
              <select id={`res-${d.id}`} value={resolution} required onChange={(e) => setResolution(e.target.value)}>
                <option value="">{t("con.rq.chooseResolution")}</option>
                {RESOLUTIONS.map((s) => (
                  <option key={s} value={s}>
                    {t(`con.rq.res.${s}` as MessageKey)}
                  </option>
                ))}
              </select>
              {d.contact_ok && resolution && resolution !== "spam" && d.status !== "closed" ? (
                <p className="small muted">{t("con.rq.closeEmails")}</p>
              ) : null}
            </div>
          ) : null}
          <button
            type="button"
            className="btn"
            disabled={busy || !statusChanged || (status === "closed" && !resolution)}
            onClick={() => patch(status === "closed" ? { status, resolution } : { status })}
          >
            {t("con.rq.saveStatus")}
          </button>
        </div>

        <div className="adm-box">
          <h4>{t("con.rq.handling")}</h4>
          <div className="field">
            <label htmlFor={`as-${d.id}`}>{t("con.rq.assignee")}</label>
            <input id={`as-${d.id}`} type="text" value={assignee} onChange={(e) => setAssignee(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor={`pr-${d.id}`}>{t("con.rq.priority")}</label>
            <select id={`pr-${d.id}`} value={priority} onChange={(e) => setPriority(e.target.value)}>
              {PRIORITIES.map((p) => (
                <option key={p} value={p}>
                  {t(`con.rq.prio.${p}` as MessageKey)}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor={`td-${d.id}`}>{t("con.rq.targetDate")}</label>
            <input id={`td-${d.id}`} type="date" value={target} onChange={(e) => setTarget(e.target.value)} />
            <p className="small muted">{t("con.rq.targetHint")}</p>
          </div>
          <button
            type="button"
            className="btn"
            disabled={busy || !handlingChanged}
            onClick={() =>
              patch({ assigned_to: assignee, priority, ...(target ? { target_date: target } : { clear_target_date: true }) })
            }
          >
            {t("common.save")}
          </button>
        </div>
      </div>

      <div className="adm-boxes" style={{ marginTop: "1rem" }}>
        <div className="adm-box adm-box--internal">
          <h4>
            <label htmlFor={`note-${d.id}`}>{t("con.rq.internalNote")}</label>
          </h4>
          <p className="small muted">{t("con.rq.internalHint")}</p>
          <textarea id={`note-${d.id}`} rows={4} value={note} onChange={(e) => setNote(e.target.value)} />
        </div>
        <div className="adm-box adm-box--outbound">
          <h4>
            <label htmlFor={`msg-${d.id}`}>{t("con.rq.toRequester")}</label>
          </h4>
          <p className="small muted">{t("con.rq.toRequesterHint")}</p>
          <textarea id={`msg-${d.id}`} rows={4} value={message} onChange={(e) => setMessage(e.target.value)} />
        </div>
      </div>
      <p>
        <button type="button" className="btn" disabled={busy || !textsChanged} onClick={() => patch({ admin_note: note, message_to_requester: message })}>
          {t("con.rq.saveTexts")}
        </button>
      </p>

      <FulfilPanel d={d} token={token} onChanged={onFulfilChanged} />

      <h4>{t("con.rq.history")}</h4>
      <ol className="adm-history">
        {d.events.map((e, i) => (
          <li key={i}>
            <span className="nowrap">{fmtDateTime(e.at, locale)}</span> · <strong>{e.type}</strong> · {e.actor}
            {e.old || e.new ? (
              <span>
                {" "}
                · {dash(e.old, locale)} → {dash(e.new, locale)}
              </span>
            ) : null}
            {e.note ? <div className="small muted">{e.note}</div> : null}
          </li>
        ))}
      </ol>
    </div>
  );
}
