"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiGet, type ApiResult } from "@/lib/api";
import type { IngestionRun, QuarantineResponse } from "@/lib/types";
import { fmtDateTime, fmtInt } from "@/lib/format";
import { useAuth, useI18n } from "./Providers";
import { StatusChip } from "./StatusChip";
import { OpsPanel } from "./admin/OpsPanel";
import { UsersPanel } from "./admin/UsersPanel";

type Loaded = { token: string; runs: ApiResult<IngestionRun[]>; quarantine: ApiResult<QuarantineResponse> };

/** Ingestion runs + quarantine queue; both require an analyst (or higher) bearer token. */
export function AdminPanel() {
  const { locale, t } = useI18n();
  const { auth, signOut } = useAuth();
  const token = auth?.token ?? null;
  const [loaded, setLoaded] = useState<Loaded | null>(null);

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    Promise.all([
      apiGet<IngestionRun[]>("/api/v1/ingestion/runs", { limit: 50 }, token),
      apiGet<QuarantineResponse>("/api/v1/quarantine", { limit: 100 }, token),
    ]).then(([runs, quarantine]) => {
      if (!cancelled) setLoaded({ token, runs, quarantine });
    });
    return () => {
      cancelled = true;
    };
  }, [token]);

  const signInRequired = (
    <div className="callout callout--warning" role="status">
      <span className="callout__icon" aria-hidden="true">
        !
      </span>
      <div>
        <p className="callout__title">{t("auth.required")}</p>
        <p>{t("auth.requiredBody")}</p>
        <p>
          <Link className="btn" href="/signin?next=/admin">
            {t("auth.signIn")}
          </Link>
        </p>
      </div>
    </div>
  );

  if (!token) return signInRequired;
  const data = loaded && loaded.token === token ? loaded : null;
  if (!data) {
    return (
      <div className="state state--loading" role="status">
        <span className="spinner" aria-hidden="true" />
        {t("state.loading")}
      </div>
    );
  }

  const { runs, quarantine } = data;
  const unauthorized = (!runs.ok && runs.status === 401) || (!quarantine.ok && quarantine.status === 401);
  if (unauthorized) {
    return (
      <>
        {signInRequired}
        <p className="small muted">
          {locale === "fr" ? "Le jeton de session a été refusé (HTTP 401)." : "The session token was rejected (HTTP 401)."}{" "}
          <button type="button" className="btn btn--secondary" onClick={signOut}>
            {t("auth.signOut")}
          </button>
        </p>
      </>
    );
  }

  const err = (r: { ok: false; status: number | null; message: string }) => (
    <div className="state state--error" role="alert">
      <span className="state__icon" aria-hidden="true">
        ✕
      </span>
      <div>
        <p className="state__title">
          {r.status === 403 ? t("auth.forbidden") : t("state.error")}
          {r.status ? ` (HTTP ${r.status})` : ""}
        </p>
        {r.status === null ? <p>{t("state.apiDown")}</p> : null}
        <p className="state__detail">{r.message}</p>
      </div>
    </div>
  );

  return (
    <>
      {auth?.user.role === "admin" ? (
        <>
          <UsersPanel token={token} selfId={auth.user.id} />
          <OpsPanel token={token} />
        </>
      ) : null}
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
                        .join(" · ") || "—"}
                    </td>
                    <td className="reason">
                      {r.error ?? "—"}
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
                          <code>{q.row_ref ?? "—"}</code>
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
