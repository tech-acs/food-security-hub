"use client";

import { useState } from "react";
import { apiDownload, saveBlob } from "@/lib/api";
import { EDITIONS, EDITION_FORMATS, EXPORT_FORMATS } from "@/lib/roles";
import { useAuth, useI18n } from "../Providers";
import { OutcomeBox, type Outcome } from "../m5common";

/** Internal exports (any version) fetched with the Bearer token and saved client-side. */
export function ExportLinks({ briefId, version, published, policy = false }: { briefId: string; version: number; published: boolean; policy?: boolean }) {
  const { t } = useI18n();
  const { auth } = useAuth();
  const [busy, setBusy] = useState<string | null>(null);
  const [outcome, setOutcome] = useState<Outcome | null>(null);

  async function get(fmt: string) {
    setBusy(fmt);
    setOutcome(null);
    const res = await apiDownload(`/api/v1/briefs/${encodeURIComponent(briefId)}/export/${fmt}`, {
      token: auth?.token,
      query: { version },
    });
    setBusy(null);
    if (!res.ok) return setOutcome({ ok: false, status: res.status, message: res.message });
    saveBlob(res.data);
    setOutcome({ ok: true, message: `${t("exp.saved")} ${res.data.filename}${res.data.sha256 ? ` · SHA-256 ${res.data.sha256}` : ""}` });
  }

  const button = (name: string, f: string) => (
    <button key={name} type="button" className="btn btn--secondary btn--small" onClick={() => get(name)} disabled={busy !== null} aria-busy={busy === name}>
      {published ? "" : `${t("exp.draftPreview")} · `}
      {f.toUpperCase()}
    </button>
  );
  return (
    <section className="card" aria-labelledby="exp-h">
      <h2 id="exp-h" style={{ marginTop: 0, fontSize: "1.05rem" }}>
        {published ? t("exp.titlePublished") : t("exp.titleDraft")}
      </h2>
      <p className="small muted">{published ? t("exp.introPublished") : t("exp.introDraft")}</p>
      {!auth ? (
        <p className="small">{t("m5.signInTab")}</p>
      ) : (
        <>
          {policy
            ? EDITIONS.map((e) => (
                <div key={e} role="group" aria-label={t(`pb.ed.${e}`)}>
                  <p className="small">{t(`pb.ed.${e}`)}</p>
                  <div className="btn-row">{EDITION_FORMATS.map((f) => button(`${e}-${f}`, f))}</div>
                </div>
              ))
            : null}
          {policy ? <p className="small">{t("pb.ed.L3")}</p> : null}
          <div className="btn-row">{EXPORT_FORMATS.map((f) => button(f, f))}</div>
        </>
      )}
      <OutcomeBox outcome={outcome} />
    </section>
  );
}
