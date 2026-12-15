"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import { apiGet, FRONTEND_SHA, type ApiResult } from "@/lib/api";
import { fmtDateTime, fmtInt, na } from "@/lib/format";
import type { MessageKey } from "@/lib/i18n";
import { useI18n } from "../Providers";
import type { Tone } from "../StatusChip";
import { ApiError, CopyButton, HEALTH_TONE, Loading, shortSha, ToneChip } from "./common";
import type { SystemEvent, SystemSummary } from "./types";

export const LEVEL_TONE: Record<SystemEvent["level"], Tone> = { info: "neutral", warning: "warning", error: "critical", critical: "critical" };

/** One copyable diagnostic line: time, level, route, request id, release SHAs. */
export function diagLine(e: SystemEvent): string {
  return [
    e.at,
    e.level.toUpperCase(),
    e.source,
    e.route ?? "-",
    e.status_code ?? "-",
    `req=${e.request_id ?? "-"}`,
    `be=${e.release_sha?.slice(0, 7) ?? "-"}`,
    `fe=${e.frontend_sha?.slice(0, 7) ?? "-"}`,
    e.message,
  ].join(" | ");
}

export function CommitLink({ sha, base }: { sha: string | null; base: string | null }) {
  const { locale } = useI18n();
  if (!sha) return <>{na(locale)}</>;
  return base ? (
    <a href={`${base}${sha}`} target="_blank" rel="noreferrer">
      <code>{shortSha(sha, locale)}</code>
    </a>
  ) : (
    <code>{shortSha(sha, locale)}</code>
  );
}

function subscribeVisibility(cb: () => void) {
  document.addEventListener("visibilitychange", cb);
  return () => document.removeEventListener("visibilitychange", cb);
}

/** Overview: dimension tiles, KPIs, release, recent activity. Polls every 60 s while the page is visible. */
export function MonitorOverview({ token }: { token: string }) {
  const { locale, t } = useI18n();
  const visible = useSyncExternalStore(subscribeVisibility, () => document.visibilityState === "visible", () => true);
  const [data, setData] = useState<ApiResult<SystemSummary> | null>(null);

  useEffect(() => {
    if (!visible) return;
    let live = true;
    const load = () =>
      apiGet<SystemSummary>("/api/v1/admin/system/summary", { frontend_sha: FRONTEND_SHA || undefined }, token).then((r) => {
        if (live) setData(r);
      });
    load();
    const id = setInterval(load, 60000);
    return () => {
      live = false;
      clearInterval(id);
    };
  }, [token, visible]);

  if (!data) return <Loading />;
  if (!data.ok) return <ApiError r={data} />;
  const s = data.data;
  const k = s.kpis;
  const tiles: [MessageKey, SystemSummary["overall"]][] = [
    ["con.mon.overall", s.overall],
    ["con.mon.technical", s.technical],
    ["con.mon.freshness", s.data_freshness],
  ];
  const kpis: [MessageKey, number][] = [
    ["con.mon.k.errors1h", k.errors_1h],
    ["con.mon.k.errors24h", k.errors_24h],
    ["con.mon.k.warnings24h", k.warnings_24h],
    ["con.mon.k.openIssues", k.open_issues],
    ["con.mon.k.failedJobs", k.failed_jobs_24h],
    ["con.mon.k.defects", k.new_defect_reports],
  ];
  const rel = s.release;
  const log = s.recent_events.map(diagLine).join("\n");
  return (
    <>
      <div className="stat-grid">
        {tiles.map(([label, h]) => (
          <div className="stat" key={label}>
            <p className="stat__label">{t(label)}</p>
            <ToneChip tone={HEALTH_TONE[h]} label={t(`con.mon.h.${h}` as MessageKey)} />
          </div>
        ))}
      </div>
      <div className="stat-grid stat-grid--small">
        {kpis.map(([label, n]) => (
          <div className="stat stat--compact" key={label}>
            <div className="stat__value">{fmtInt(n, locale)}</div>
            <p className="stat__label">{t(label)}</p>
          </div>
        ))}
        <div className="stat stat--compact">
          <div className="stat__value">
            {fmtInt(k.pipelines_fresh, locale)}/{fmtInt(k.pipelines_fresh + k.pipelines_lagging + k.pipelines_stale + k.pipelines_unknown, locale)}
          </div>
          <p className="stat__label">{t("con.mon.k.fresh")}</p>
          <p className="stat__meta">
            {t("con.mon.f.lagging")} {k.pipelines_lagging} · {t("con.mon.f.stale")} {k.pipelines_stale} · {t("con.mon.f.unknown")} {k.pipelines_unknown}
          </p>
        </div>
      </div>
      <ul className="chip-row" aria-label={t("con.mon.checks")}>
        {s.checks.map((c) => (
          <li key={c.name}>
            <ToneChip tone={HEALTH_TONE[c.status]} label={`${c.name}: ${t(`con.mon.h.${c.status}` as MessageKey)}`} title={c.detail} />
          </li>
        ))}
      </ul>
      <h3>{t("con.mon.release")}</h3>
      <dl className="kv kv--compact">
        <div>
          <dt>{t("con.mon.backend")}</dt>
          <dd>
            <CommitLink sha={rel.backend_sha} base={rel.commit_url_base} /> · {rel.version} · {rel.environment}
          </dd>
        </div>
        <div>
          <dt>{t("con.mon.frontend")}</dt>
          <dd>
            <CommitLink sha={rel.frontend_sha} base={rel.commit_url_base} />
            {rel.frontend_sha && rel.backend_sha && rel.frontend_sha !== rel.backend_sha ? ` · ${t("con.mon.shaDiffer")}` : ""}
          </dd>
        </div>
        <div>
          <dt>{t("con.mon.lastDeploy")}</dt>
          <dd>{rel.last_deployment ? `${shortSha(rel.last_deployment.sha, locale)} · ${fmtDateTime(rel.last_deployment.booted_at, locale)}` : na(locale)}</dd>
        </div>
      </dl>
      <h3>
        {t("con.mon.recent")} {s.recent_events.length ? <CopyButton text={log} label={t("con.mon.copyLog")} /> : null}
      </h3>
      {s.recent_events.length === 0 ? (
        <p className="state state--empty">{t("con.mon.noEvents")}</p>
      ) : (
        <ul className="adm-log">
          {s.recent_events.map((e) => (
            <li key={e.id}>
              <ToneChip tone={LEVEL_TONE[e.level]} label={e.level} />
              <span className="adm-log__text">
                {fmtDateTime(e.at, locale)} · {e.route ?? e.source} · {e.message}
                {e.request_id ? ` · ${e.request_id}` : ""}
              </span>
              <CopyButton text={diagLine(e)} />
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
