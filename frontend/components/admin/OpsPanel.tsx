"use client";

import type { Locale } from "@/lib/i18n";
import { useEffect, useState } from "react";
import { apiGet, apiRequest, type ApiResult } from "@/lib/api";
import type { JobRunRow, OpsStatus } from "@/lib/types";
import { fmtDate, fmtDateTime, fmtInt, fmtNumber, na } from "@/lib/format";
import { useI18n } from "../Providers";
import { StatusChip } from "../StatusChip";

function fmtBytes(n: number | null | undefined, locale: Locale): string {
  if (n === null || n === undefined) return na(locale);
  const units = ["B", "KB", "MB", "GB", "TB"];
  let v = Math.abs(n);
  let i = 0;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i += 1;
  }
  return `${n < 0 ? "−" : ""}${fmtNumber(v, locale, v < 10 ? 1 : 0)} ${units[i]}`;
}

type Loaded = { status: ApiResult<OpsStatus>; runs: ApiResult<JobRunRow[]> };

async function fetchOps(token: string): Promise<Loaded> {
  const [status, runs] = await Promise.all([
    apiGet<OpsStatus>("/api/v1/ops/status", {}, token),
    apiGet<JobRunRow[]>("/api/v1/ops/jobs", { limit: 25 }, token),
  ]);
  return { status, runs };
}

/** Monitoring and job control for administrators: issues, scheduler, jobs, source lag, storage, backups. */
export function OpsPanel({ token }: { token: string }) {
  const { locale, t } = useI18n();
  const [data, setData] = useState<Loaded | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    const refresh = () =>
      fetchOps(token)
        .then((d) => {
          if (live) setData(d);
        })
        .catch(() => undefined);
    refresh();
    const id = setInterval(refresh, 30000);
    return () => {
      live = false;
      clearInterval(id);
    };
  }, [token]);

  async function runNow(job: string) {
    setBusy(job);
    setNotice(null);
    const r = await apiRequest<JobRunRow>(`/api/v1/ops/jobs/${encodeURIComponent(job)}/run`, { method: "POST", token });
    setBusy(null);
    setNotice(r.ok ? `${job}: ${t("ops.queued")}` : `${job}: ${r.message}`);
    setData(await fetchOps(token));
  }

  if (!data) {
    return (
      <div className="state state--loading" role="status">
        <span className="spinner" aria-hidden="true" />
        {t("state.loading")}
      </div>
    );
  }
  const { status, runs } = data;
  if (!status.ok) {
    return (
      <section aria-labelledby="ops-title">
        <h2 id="ops-title">{t("ops.title")}</h2>
        <p className="state state--empty">{status.status === 403 ? t("ops.adminOnly") : `${t("state.error")} (${status.message})`}</p>
      </section>
    );
  }
  const s = status.data;
  const latest = s.storage.latest;

  return (
    <section aria-labelledby="ops-title" className="ops">
      <h2 id="ops-title">
        {t("ops.title")} <StatusChip kind="ops" value={s.overall} locale={locale} />
      </h2>
      <p className="muted">{t("ops.intro")}</p>
      {notice ? (
        <p className="callout" role="status">
          {notice}
        </p>
      ) : null}

      <h3>{t("ops.issues")}</h3>
      {s.issues.length === 0 ? (
        <p className="state state--empty">{t("ops.noIssues")}</p>
      ) : (
        <ul className="ops-issues">
          {s.issues.map((i, n) => (
            <li key={`${i.area}-${i.subject}-${n}`}>
              <StatusChip kind="ops" value={i.severity} locale={locale} /> <strong>{i.area}</strong> · <code>{i.subject}</code> · {i.message}
            </li>
          ))}
        </ul>
      )}

      <h3>{t("ops.scheduler")}</h3>
      <p>
        {s.scheduler.enabled ? t("ops.schedulerOn") : t("ops.schedulerOff")}
        {s.scheduler.last_tick ? ` · ${t("ops.lastTick")}: ${fmtDateTime(s.scheduler.last_tick, locale)}` : ""}
        {s.scheduler.current_job ? ` · ${t("ops.currentJob")}: ${s.scheduler.current_job}` : ""}
      </p>

      <h3 id="ops-jobs">{t("ops.jobs")}</h3>
      <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="ops-jobs">
        <table className="data" aria-labelledby="ops-jobs">
          <thead>
            <tr>
              <th scope="col">{t("ops.job")}</th>
              <th scope="col">{t("ops.every")}</th>
              <th scope="col">{t("ops.lastRun")}</th>
              <th scope="col">{t("ops.nextDue")}</th>
              <th scope="col">
                <span className="visually-hidden">{t("ops.runNow")}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {s.jobs.map((j) => (
              <tr key={j.job}>
                <td>
                  <code>{j.job}</code>
                  <div className="small muted">{j.description}</div>
                </td>
                <td className="nowrap">{j.interval_hours ? `${fmtNumber(j.interval_hours / 24, locale, 1)} ${t("ops.days")}` : na(locale)}</td>
                <td className="nowrap">
                  {j.active ? <StatusChip kind="run" value="running" locale={locale} /> : j.last_status ? <StatusChip kind="run" value={j.last_status} locale={locale} /> : na(locale)}
                  <div className="small">{fmtDateTime(j.last_started_at, locale)}</div>
                </td>
                <td className="nowrap">{j.next_due_at ? fmtDateTime(j.next_due_at, locale) : na(locale)}</td>
                <td>
                  <button type="button" className="btn btn--secondary" disabled={!s.scheduler.enabled || j.active || busy === j.job} onClick={() => runNow(j.job)}>
                    {t("ops.runNow")}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h3 id="ops-src">{t("ops.sources")}</h3>
      <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="ops-src">
        <table className="data" aria-labelledby="ops-src">
          <thead>
            <tr>
              <th scope="col">{t("common.status")}</th>
              <th scope="col">{t("evidence.dataset")}</th>
              <th scope="col">{t("ops.lastSuccess")}</th>
              <th scope="col">{t("ops.expected")}</th>
              <th scope="col">{t("ops.dataAge")}</th>
            </tr>
          </thead>
          <tbody>
            {s.sources.map((x) => (
              <tr key={x.dataset_id}>
                <td>
                  <StatusChip kind="ops" value={x.state} locale={locale} />
                </td>
                <td>
                  <code>{x.dataset_id}</code>
                </td>
                <td className="nowrap">{fmtDateTime(x.last_success_at, locale)}</td>
                <td>{fmtInt(x.expected_cadence_days, locale)}</td>
                <td className="nowrap">{fmtDate(x.latest_period_end, locale)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h3>{t("ops.storage")}</h3>
      {latest ? (
        <dl className="kv">
          <dt>{t("ops.database")}</dt>
          <dd>{fmtBytes(latest.database_bytes, locale)}</dd>
          <dt>{t("ops.objects")}</dt>
          <dd>
            {fmtBytes(latest.object_store.bytes, locale)} · {fmtInt(latest.object_store.files, locale)} files
          </dd>
          <dt>{t("ops.backupsSize")}</dt>
          <dd>{fmtBytes(latest.backups.bytes, locale)}</dd>
          <dt>{t("ops.diskFree")}</dt>
          <dd>{latest.disk ? `${fmtBytes(latest.disk.free_bytes, locale)} / ${fmtBytes(latest.disk.total_bytes, locale)}` : na(locale)}</dd>
          <dt>{t("ops.growth7")}</dt>
          <dd>{s.storage.growth_7d ? `${fmtBytes(s.storage.growth_7d.database_bytes, locale)} · ${fmtBytes(s.storage.growth_7d.object_bytes, locale)}` : na(locale)}</dd>
          <dt>{t("ops.growth30")}</dt>
          <dd>{s.storage.growth_30d ? `${fmtBytes(s.storage.growth_30d.database_bytes, locale)} · ${fmtBytes(s.storage.growth_30d.object_bytes, locale)}` : na(locale)}</dd>
        </dl>
      ) : (
        <p className="state state--empty">{s.storage.note ?? t("state.empty")}</p>
      )}

      <h3>{t("ops.backups")}</h3>
      {s.backups.sets.length === 0 ? (
        <p className="state state--empty">{t("ops.noBackup")}</p>
      ) : (
        <ul>
          {s.backups.sets.map((b) => (
            <li key={b.timestamp}>
              {fmtDateTime(b.created_at, locale)} · {fmtBytes(b.database_bytes, locale)} + {fmtBytes(b.objects_bytes, locale)}
              {b.observations !== null ? ` · ${fmtInt(b.observations, locale)} obs.` : ""}
            </li>
          ))}
        </ul>
      )}
      <p>
        {t("ops.restoreTest")}:{" "}
        {s.restore_test ? (
          <>
            <StatusChip kind="run" value={s.restore_test.status} locale={locale} /> {fmtDateTime(s.restore_test.started_at, locale)}
            {typeof s.restore_test.detail.restore_seconds === "number" ? ` · ${fmtNumber(Number(s.restore_test.detail.restore_seconds) / 60, locale, 1)} min` : ""}
          </>
        ) : (
          na(locale)
        )}
      </p>

      <h3 id="ops-hist">{t("ops.history")}</h3>
      {!runs.ok || runs.data.length === 0 ? (
        <p className="state state--empty">{runs.ok ? t("state.empty") : runs.message}</p>
      ) : (
        <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="ops-hist">
          <table className="data" aria-labelledby="ops-hist">
            <thead>
              <tr>
                <th scope="col">{t("common.status")}</th>
                <th scope="col">{t("ops.job")}</th>
                <th scope="col">{t("admin.trigger")}</th>
                <th scope="col">{t("admin.started")}</th>
                <th scope="col">{t("ops.duration")}</th>
                <th scope="col">{t("admin.error")}</th>
              </tr>
            </thead>
            <tbody>
              {runs.data.map((r) => (
                <tr key={r.id}>
                  <td>
                    <StatusChip kind="run" value={r.status} locale={locale} />
                  </td>
                  <td>
                    <code>{r.job}</code>
                  </td>
                  <td>{r.trigger}</td>
                  <td className="nowrap">{fmtDateTime(r.started_at, locale)}</td>
                  <td className="nowrap">{r.seconds !== null ? `${fmtNumber(r.seconds, locale, 1)} s` : na(locale)}</td>
                  <td className="reason">{r.error ?? na(locale)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
