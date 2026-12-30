"use client";

import { useEffect, useState } from "react";
import { apiRequest } from "@/lib/api";
import { fmtDate, fmtDateTime, fmtNumber, na } from "@/lib/format";
import type { MessageKey } from "@/lib/i18n";
import { useI18n } from "../Providers";
import type { Tone } from "../StatusChip";
import { ApiError, CopyButton, errText, HEALTH_TONE, Loading, Notice, shortSha, ToneChip, useApi } from "./common";
import { CommitLink, diagLine, LEVEL_TONE } from "./MonitorOverview";
import type { Check, Deployments, FreshnessRow, SystemEvent, UserReport } from "./types";

const FRESH_TONE: Record<FreshnessRow["freshness"], Tone> = { fresh: "good", lagging: "warning", stale: "critical", unknown: "neutral" };

/** Events: level, source and free-text search over message, route and request id. */
export function MonitorEvents({ token }: { token: string }) {
  const { locale, t } = useI18n();
  const [level, setLevel] = useState("");
  const [source, setSource] = useState("");
  const [text, setText] = useState("");
  const [dq, setDq] = useState("");
  useEffect(() => {
    const id = setTimeout(() => setDq(text.trim()), 300);
    return () => clearTimeout(id);
  }, [text]);
  const q = useApi<SystemEvent[]>("/api/v1/admin/system/events", token, { level: level || undefined, source: source || undefined, q: dq || undefined, limit: 200 });
  return (
    <>
      <div className="adm-toolbar">
        <div className="field">
          <label htmlFor="ev-level">{t("con.ev.level")}</label>
          <select id="ev-level" value={level} onChange={(e) => setLevel(e.target.value)}>
            <option value="">{t("common.all")}</option>
            {["critical", "error", "warning", "info"].map((l) => (
              <option key={l} value={l}>
                {l}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="ev-source">{t("con.ev.source")}</label>
          <select id="ev-source" value={source} onChange={(e) => setSource(e.target.value)}>
            <option value="">{t("common.all")}</option>
            {["backend", "frontend", "job"].map((l) => (
              <option key={l} value={l}>
                {l}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="ev-q">{t("con.ev.search")}</label>
          <input id="ev-q" type="search" value={text} onChange={(e) => setText(e.target.value)} />
        </div>
      </div>
      {!q.data ? (
        <Loading />
      ) : !q.data.ok ? (
        <ApiError r={q.data} />
      ) : q.data.data.length === 0 ? (
        <p className="state state--empty">{t("con.mon.noEvents")}</p>
      ) : (
        <>
          <p>
            <CopyButton text={q.data.data.map(diagLine).join("\n")} label={t("con.mon.copyLog")} />
          </p>
          <ul className="adm-log">
            {q.data.data.map((e) => (
              <li key={e.id}>
                <ToneChip tone={LEVEL_TONE[e.level]} label={e.level} />
                <span className="adm-log__text">
                  {fmtDateTime(e.at, locale)} · {e.source} · {e.route ?? na(locale)} · {e.message}
                  {e.request_id ? ` · ${e.request_id}` : ""}
                  {e.stack ? (
                    <details>
                      <summary>{t("con.iss.stack")}</summary>
                      <pre className="adm-pre">{e.stack}</pre>
                    </details>
                  ) : null}
                </span>
                <CopyButton text={diagLine(e)} />
              </li>
            ))}
          </ul>
        </>
      )}
    </>
  );
}

/** Health: dependency checks and data freshness per dataset (stale first; unknown rows carry their reason). */
export function MonitorHealth({ token }: { token: string }) {
  const { locale, t } = useI18n();
  const q = useApi<{ checks: Check[]; freshness: FreshnessRow[] }>("/api/v1/admin/system/health", token);
  if (!q.data) return <Loading />;
  if (!q.data.ok) return <ApiError r={q.data} />;
  const { checks, freshness } = q.data.data;
  return (
    <>
      <h3>{t("con.mon.checks")}</h3>
      <div className="table-wrap" tabIndex={0} role="region" aria-label={t("con.mon.checks")}>
        <table className="data" aria-label={t("con.mon.checks")}>
          <tbody>
            {checks.map((c) => (
              <tr key={c.name}>
                <th scope="row">{c.name}</th>
                <td>
                  <ToneChip tone={HEALTH_TONE[c.status]} label={t(`con.mon.h.${c.status}` as MessageKey)} />
                </td>
                <td className="small">{c.detail}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <h3>{t("con.mon.freshness")}</h3>
      <p className="small muted">{t("con.mon.freshnessIntro")}</p>
      <div className="table-wrap" tabIndex={0} role="region" aria-label={t("con.mon.freshness")}>
        <table className="data" aria-label={t("con.mon.freshness")}>
          <thead>
            <tr>
              <th scope="col">{t("evidence.dataset")}</th>
              <th scope="col">{t("common.freshness")}</th>
              <th scope="col">{t("ops.lastSuccess")}</th>
              <th scope="col">{t("ops.expected")}</th>
              <th scope="col">{t("con.mon.coveredUntil")}</th>
            </tr>
          </thead>
          <tbody>
            {freshness.map((f) => (
              <tr key={f.dataset_id}>
                <td>
                  <code>{f.dataset_id}</code>
                  <div className="small muted">{f.name}</div>
                </td>
                <td>
                  <ToneChip tone={FRESH_TONE[f.freshness]} label={t(`con.mon.f.${f.freshness}` as MessageKey)} />
                  {f.reason ? <div className="small muted">{f.reason}</div> : null}
                </td>
                <td className="small nowrap">
                  {fmtDateTime(f.last_success_at, locale)}
                  {f.days_since_success !== null ? ` (${fmtNumber(f.days_since_success, locale, 0)} ${t("ops.days")})` : ""}
                </td>
                <td className="small">{f.expected_cadence_days ? `${f.expected_cadence_days} ${t("ops.days")}` : na(locale)}</td>
                <td className="small nowrap">{fmtDate(f.latest_period_end, locale)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

export function MonitorDeployments({ token }: { token: string }) {
  const { locale, t } = useI18n();
  const q = useApi<Deployments>("/api/v1/admin/system/deployments", token);
  if (!q.data) return <Loading />;
  if (!q.data.ok) return <ApiError r={q.data} />;
  const d = q.data.data;
  return d.deployments.length === 0 ? (
    <p className="state state--empty">{t("con.dep.none")}</p>
  ) : (
    <div className="table-wrap" tabIndex={0} role="region" aria-label={t("con.mon.v.deployments")}>
      <table className="data" aria-label={t("con.mon.v.deployments")}>
        <thead>
          <tr>
            <th scope="col">{t("con.dep.commit")}</th>
            <th scope="col">{t("con.dep.version")}</th>
            <th scope="col">{t("con.dep.env")}</th>
            <th scope="col">{t("con.dep.booted")}</th>
          </tr>
        </thead>
        <tbody>
          {d.deployments.map((x) => (
            <tr key={x.sha}>
              <td>
                <CommitLink sha={x.sha} base={d.commit_url_base} />
                {x.sha === d.running_sha ? ` · ${t("con.dep.running")}` : ""}
              </td>
              <td>{x.version ?? na(locale)}</td>
              <td>{x.environment}</td>
              <td className="small nowrap">{fmtDateTime(x.booted_at, locale)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="small muted">
        {t("con.dep.note")} {shortSha(d.running_sha, locale)}
      </p>
    </div>
  );
}

const REPORT_TONE: Record<UserReport["status"], Tone> = { new: "warning", reviewing: "warning", resolved: "good" };

/** User reports. Feedback is not a defect and never counts as an open problem. */
export function MonitorReports({ token }: { token: string }) {
  const { locale, t } = useI18n();
  const [kind, setKind] = useState("");
  const [error, setError] = useState<string | null>(null);
  const q = useApi<{ reports: UserReport[]; counts: Record<string, number> }>("/api/v1/admin/system/reports", token, { kind: kind || undefined });

  async function setStatus(r: UserReport, status: string) {
    setError(null);
    const res = await apiRequest<UserReport>(`/api/v1/admin/system/reports/${encodeURIComponent(r.id)}`, { method: "PATCH", token, body: { status } });
    if (!res.ok) return setError(errText(res));
    q.reload();
  }

  const counts = q.data?.ok ? q.data.data.counts : {};
  const total = (k: string) => Object.entries(counts).reduce((s, [key, n]) => (key.startsWith(`${k}:`) ? s + n : s), 0);
  return (
    <>
      <div className="seg" role="group" aria-label={t("con.rep.filter")}>
        {[
          ["", t("common.all"), total("defect") + total("feedback")],
          ["defect", t("con.rep.defect"), total("defect")],
          ["feedback", t("con.rep.feedback"), total("feedback")],
        ].map(([k, label, n]) => (
          <button key={String(k)} type="button" className="seg__btn" aria-pressed={kind === k} onClick={() => setKind(String(k))}>
            {label}
            <span className="seg__count">{n}</span>
          </button>
        ))}
      </div>
      <Notice error={error} notice={null} />
      {!q.data ? (
        <Loading />
      ) : !q.data.ok ? (
        <ApiError r={q.data} />
      ) : q.data.data.reports.length === 0 ? (
        <p className="state state--empty">{t("con.rep.none")}</p>
      ) : (
        <div className="table-wrap" tabIndex={0} role="region" aria-label={t("con.mon.v.reports")}>
          <table className="data" aria-label={t("con.mon.v.reports")}>
            <thead>
              <tr>
                <th scope="col">{t("con.rep.received")}</th>
                <th scope="col">{t("con.rep.kind")}</th>
                <th scope="col">{t("admin.message")}</th>
                <th scope="col">{t("common.status")}</th>
              </tr>
            </thead>
            <tbody>
              {q.data.data.reports.map((r) => (
                <tr key={r.id}>
                  <td className="small nowrap">{fmtDateTime(r.created_at, locale)}</td>
                  <td>
                    {r.kind === "defect" ? t("con.rep.defect") : t("con.rep.feedback")}
                    {r.category ? <div className="small muted">{r.category}</div> : null}
                  </td>
                  <td className="reason">
                    {r.message}
                    <div className="small muted">
                      {r.page ?? na(locale)}
                      {r.email ? ` · ${r.email}` : ""}
                      {r.issue_id ? ` · ${t("con.rep.linked")}` : ""}
                    </div>
                  </td>
                  <td>
                    <ToneChip tone={REPORT_TONE[r.status]} label={t(`con.rep.s.${r.status}` as MessageKey)} />
                    <label className="visually-hidden" htmlFor={`rp-${r.id}`}>
                      {t("common.status")}
                    </label>
                    <select id={`rp-${r.id}`} value={r.status} onChange={(e) => setStatus(r, e.target.value)}>
                      {(["new", "reviewing", "resolved"] as const).map((s) => (
                        <option key={s} value={s}>
                          {t(`con.rep.s.${s}` as MessageKey)}
                        </option>
                      ))}
                    </select>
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
