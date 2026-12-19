"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { apiRequest } from "@/lib/api";
import type { Brief, EvidencePack } from "@/lib/types";
import { useAuth, useI18n } from "../Providers";
import { Busy, RunErrorBox, type RunError } from "./common";

export interface SessionRun {
  id: string;
  label: string;
}

/** Session run list → freeze evidence pack → draft brief → navigate to the brief. */
export function PackAndBrief({
  workflow,
  runs,
  defaultTitle,
  geography,
  period,
  onClear,
}: {
  workflow: "price_affordability" | "supply_import_risk" | "food_security_situation";
  runs: SessionRun[];
  defaultTitle: string;
  geography: Record<string, unknown>;
  period: Record<string, unknown>;
  onClear: () => void;
}) {
  const { t } = useI18n();
  const { auth } = useAuth();
  const router = useRouter();
  const [packTitle, setPackTitle] = useState("");
  const [briefTitle, setBriefTitle] = useState("");
  const [pack, setPack] = useState<EvidencePack | null>(null);
  const [packRuns, setPackRuns] = useState<string>("");
  const [busy, setBusy] = useState<"" | "pack" | "brief">("");
  const [error, setError] = useState<RunError | null>(null);
  const runKey = runs.map((r) => r.id).join(",");
  const currentPack = pack && packRuns === runKey ? pack : null;

  async function freeze() {
    setBusy("pack");
    setError(null);
    const res = await apiRequest<EvidencePack>("/api/v1/evidence-packs", {
      method: "POST",
      token: auth?.token,
      body: { title: packTitle || defaultTitle, product_run_ids: runs.map((r) => r.id) },
    });
    setBusy("");
    if (!res.ok) return setError({ status: res.status, message: res.message });
    setPack(res.data);
    setPackRuns(runKey);
  }

  async function draft() {
    if (!currentPack) return;
    setBusy("brief");
    setError(null);
    const res = await apiRequest<Brief>("/api/v1/briefs/draft", {
      method: "POST",
      token: auth?.token,
      body: { workflow, pack_id: currentPack.id, title: briefTitle || defaultTitle, geography, period },
    });
    setBusy("");
    if (!res.ok) return setError({ status: res.status, message: res.message });
    router.push(`/briefs/${res.data.id}`);
  }

  return (
    <section className="card pack-card" aria-label={t("wb.sessionRuns")}>
      <h3 style={{ marginTop: 0 }}>
        {t("wb.sessionRuns")} ({runs.length})
      </h3>
      {runs.length === 0 ? (
        <p className="muted small">{t("wb.sessionRunsNone")}</p>
      ) : (
        <>
          <ul className="checklist small">
            {runs.map((r) => (
              <li key={r.id}>
                <code>{r.id}</code> <span className="muted">{r.label}</span>
              </li>
            ))}
          </ul>
          <div className="filters" style={{ boxShadow: "none" }}>
            <div className="field field--grow">
              <label htmlFor={`${workflow}-pack-title`}>{t("wb.packTitle")}</label>
              <input id={`${workflow}-pack-title`} type="text" value={packTitle} placeholder={defaultTitle} onChange={(e) => setPackTitle(e.target.value)} />
            </div>
            <button type="button" className="btn" onClick={freeze} disabled={busy !== ""}>
              {t("wb.freeze")}
            </button>
            <button type="button" className="btn btn--secondary" onClick={onClear} disabled={busy !== ""}>
              {t("wb.clear")}
            </button>
          </div>
        </>
      )}
      {busy ? <Busy label={t("wb.running")} /> : null}
      {error ? <RunErrorBox error={error} /> : null}
      {currentPack ? (
        <div className="callout callout--info" role="status">
          <span className="callout__icon" aria-hidden="true">
            ✓
          </span>
          <div style={{ minWidth: 0, flex: 1 }}>
            <p className="callout__title">{t("wb.frozen")}</p>
            <p className="small">
              {t("brief.pack")}: <code>{currentPack.id}</code> · {currentPack.status} · {currentPack.runs ?? runs.length} runs
              <br />
              {t("wb.snapshot")}: <code>{currentPack.snapshot_hash}</code>
            </p>
            <div className="filters" style={{ boxShadow: "none", marginBottom: 0 }}>
              <div className="field field--grow">
                <label htmlFor={`${workflow}-brief-title`}>{t("wb.briefTitle")}</label>
                <input id={`${workflow}-brief-title`} type="text" value={briefTitle} placeholder={defaultTitle} onChange={(e) => setBriefTitle(e.target.value)} />
              </div>
              <button type="button" className="btn" onClick={draft} disabled={busy !== ""}>
                {t("wb.draftBrief")}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </section>
  );
}
