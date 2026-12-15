"use client";

import type { IngestionRun, QuarantineResponse } from "@/lib/types";
import { fmtDateTime, fmtInt, na } from "@/lib/format";
import { useI18n } from "../Providers";
import { StatusChip } from "../StatusChip";
import { ApiError, Loading, useApi } from "./common";

/** Ingestion runs and the quarantine queue (analyst and above). */
export function PipelinePanel({ token }: { token: string }) {
  const { locale, t } = useI18n();
  const runsQ = useApi<IngestionRun[]>("/api/v1/ingestion/runs", token, { limit: 50 });
  const quarantineQ = useApi<QuarantineResponse>("/api/v1/quarantine", token, { limit: 100 });
  const runs = runsQ.data;
  const quarantine = quarantineQ.data;
  if (!runs || !quarantine) return <Loading />;
  const err = (r: { ok: false; status: number | null; message: string }) => <ApiError r={r} />;

  return (
    <>
      <section aria-labelledby="adm-runs">
        <h2 id="adm-runs">{t("admin.runs")}</h2>
        {!runs.ok ? (
          err(runs)
        ) : runs.data.length === 0 ? (
          <p className="state state--empty">{t("state.empty")}</p>
        ) : (
          <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="adm-runs">
            <table className="data">
              <thead>
                <tr>
                  <th scope="col">{t("common.status")}</th>
                  <th scope="col">{t("evidence.dataset")}</th>
                  <th scope="col">{t("admin.scope")}</th>
                  <th scope="col">{t("admin.trigger")}</th>
                  <th scope="col">{t("admin.started")}</th>
                  <th scope="col">{t("admin.finished")}</th>
                  <th scope="col">Stats</th>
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
                      <code>{r.dataset_id}</code>
                    </td>
                    <td>{r.scope}</td>
                    <td>{r.trigger}</td>
                    <td className="nowrap">{fmtDateTime(r.started_at, locale)}</td>
                    <td className="nowrap">{fmtDateTime(r.finished_at, locale)}</td>
                    <td className="small">
                      {Object.entries(r.stats ?? {})
                        .filter(([, v]) => typeof v !== "object")
                        .map(([k, v]) => `${k}: ${String(v)}`)
                        .join(" · ") || na(locale)}
                    </td>
                    <td className="reason">
                      {r.error ?? na(locale)}
                      {r.next_step ? <div>{r.next_step}</div> : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section aria-labelledby="adm-q">
        <h2 id="adm-q">{t("admin.quarantine")}</h2>
        {!quarantine.ok ? (
          err(quarantine)
        ) : (
          <>
            {quarantine.data.summary.length ? (
              <p className="chip-row">
                {quarantine.data.summary.map((s) => (
                  <span key={`${s.rule}|${s.severity}`} className="tag">
                    {s.rule} · {s.severity}: {fmtInt(s.count, locale)}
                  </span>
                ))}
              </p>
            ) : null}
            {quarantine.data.items.length === 0 ? (
              <p className="state state--empty">{t("state.empty")}</p>
            ) : (
              <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="adm-q">
                <table className="data">
                  <thead>
                    <tr>
                      <th scope="col">{t("admin.severity")}</th>
                      <th scope="col">{t("admin.rule")}</th>
                      <th scope="col">{t("admin.message")}</th>
                      <th scope="col">{t("evidence.dataset")}</th>
                      <th scope="col">Row</th>
                      <th scope="col">{t("admin.started")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {quarantine.data.items.map((q) => (
                      <tr key={q.id}>
                        <td>{q.severity}</td>
                        <td>
                          <code>{q.rule}</code>
                        </td>
                        <td className="reason">{q.message}</td>
                        <td>
                          <code>{q.dataset_id}</code>
                        </td>
                        <td>
                          <code>{q.row_ref ?? na(locale)}</code>
                        </td>
                        <td className="nowrap">{fmtDateTime(q.created_at, locale)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </section>
    </>
  );
}
