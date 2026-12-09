"use client";

import Link from "next/link";
import { useState } from "react";
import { apiRequest } from "@/lib/api";
import { fmtNumber } from "@/lib/format";
import { roleAtLeast } from "@/lib/roles";
import type { Eligibility, GenericRun, RainfallOutputs } from "@/lib/types";
import { useAuth, useI18n } from "../Providers";
import { StatusChip } from "../StatusChip";
import { Busy, EligibilityBlock, RunErrorBox, type RunError } from "../workbench/common";
import type { SessionRun } from "../workbench/PackAndBrief";

const INDICATORS = ["rainfall_3m_anomaly_pct", "rainfall_1m_anomaly_pct"] as const;

/**
 * Persist a rainfall anomaly summary run (analyst). With `onAdded` (workbench) the run joins the session's
 * evidence-pack list; elsewhere the persisted run id is shown with a pointer to the workbench.
 */
export function RainfallRunBox({ iso3, countryName, onAdded }: { iso3: string; countryName?: string; onAdded?: (r: SessionRun) => void }) {
  const { locale, t } = useI18n();
  const { auth } = useAuth();
  const [indicator, setIndicator] = useState<string>(INDICATORS[0]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<RunError | null>(null);
  const [run, setRun] = useState<(GenericRun<RainfallOutputs> & { eligibility: Eligibility }) | null>(null);
  const base = `rain-run-${iso3}${onAdded ? "-wb" : ""}`;

  if (!auth) {
    return (
      <p className="small muted">
        <span aria-hidden="true">○ </span>
        {t("climate.runSignin")} <Link href={`/signin?next=/countries/${iso3}`}>{t("auth.signIn")}</Link>
      </p>
    );
  }
  if (!roleAtLeast(auth.user.role, "analyst")) {
    return (
      <p className="small muted">
        <span aria-hidden="true">○ </span>
        {t("climate.runRole")}
      </p>
    );
  }

  async function go() {
    setBusy(true);
    setError(null);
    const res = await apiRequest<GenericRun<RainfallOutputs> & { eligibility: Eligibility }>("/api/v1/products/rainfall_anomaly_summary/run", {
      method: "POST",
      token: auth?.token,
      body: { iso3, indicator },
    });
    setBusy(false);
    if (!res.ok) return setError({ status: res.status, message: res.message });
    setRun(res.data);
    onAdded?.({ id: res.data.id, label: `${t("climate.runLabel")} · ${countryName ?? iso3} · ${indicator === INDICATORS[0] ? t("climate.r3m") : t("climate.r1m")}` });
  }

  return (
    <div className="run-box">
      <div className="filters filters--plain">
        <div className="field">
          <label htmlFor={`${base}-ind`}>{t("common.indicator")}</label>
          <select id={`${base}-ind`} value={indicator} onChange={(e) => setIndicator(e.target.value)} disabled={busy}>
            {INDICATORS.map((i) => (
              <option key={i} value={i}>
                {i === INDICATORS[0] ? t("climate.r3m") : t("climate.r1m")}
              </option>
            ))}
          </select>
        </div>
        <button type="button" className="btn" onClick={go} disabled={busy}>
          {onAdded ? t("climate.runAdd") : t("climate.runPersist")}
        </button>
      </div>
      {busy ? <Busy label={t("wb.running")} /> : null}
      {error ? <RunErrorBox error={error} /> : null}
      {run ? (
        <div className="result-card" aria-live="polite">
          <p className="chip-row" style={{ alignItems: "center" }}>
            <StatusChip kind="run" value={run.status} locale={locale} />
            <span className="small">
              {t("climate.runId")} <code>{run.id.slice(0, 8)}</code>
            </span>
          </p>
          {run.outputs?.weighted_anomaly_pct !== undefined ? (
            <p className="small">
              {t("climate.weighted")}: <strong>{fmtNumber(run.outputs.weighted_anomaly_pct, locale, 1)}%</strong> · {t("climate.deficitShare")}:{" "}
              {fmtNumber(run.outputs.area_share_deficit_pct, locale, 1)}%
            </p>
          ) : null}
          {run.eligibility ? <EligibilityBlock e={run.eligibility} /> : null}
          {onAdded ? (
            <p className="small muted">{t("climate.runAdded")}</p>
          ) : (
            <p className="small muted">
              {t("climate.runPackHint")} <Link href="/workbench">{t("nav.workbench")}</Link>
            </p>
          )}
        </div>
      ) : null}
    </div>
  );
}
