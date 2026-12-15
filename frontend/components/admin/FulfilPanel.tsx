"use client";

import { useEffect, useRef, useState } from "react";
import { apiDownload, apiGet, apiRequest, PUBLIC_API_BASE, qs, saveBlob } from "@/lib/api";
import { fmtDateTime, fmtInt, na } from "@/lib/format";
import { useAuth, useI18n } from "../Providers";
import { CopyButton, errText, ToneChip } from "./common";
import type { FulfilRun, RequestDetail, SendPreview } from "./types";

const STATE_TONE = { running: "warning", succeeded: "good", failed: "critical", interrupted: "warning" } as const;

function codes(v: string): string[] {
  return v
    .split(/[\s,;]+/)
    .map((x) => x.trim())
    .filter(Boolean);
}

/** Fulfilment in two steps: Collect (write and show the files), then Send (email them). */
export function FulfilPanel({ d, token, onChanged }: { d: RequestDetail; token: string; onChanged: () => void }) {
  const { locale, t } = useI18n();
  const { auth } = useAuth();
  const base = `/api/v1/admin/data-requests/${encodeURIComponent(d.id)}/fulfil`;
  const [run, setRun] = useState<FulfilRun | null>(d.fulfilment);
  const [inds, setInds] = useState(d.indicator_ids.join(", "));
  const [ctry, setCtry] = useState(d.country_codes.join(", "));
  const [all54, setAll54] = useState(false);
  const [start, setStart] = useState(d.period_start ?? "");
  const [end, setEnd] = useState(d.period_end ?? "");
  const [cc, setCc] = useState("");
  const [testTo, setTestTo] = useState(auth?.user.email ?? "");
  const [message, setMessage] = useState(d.message_to_requester ?? "");
  const [preview, setPreview] = useState<SendPreview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [mailOff, setMailOff] = useState(!d.mail_configured);

  const running = run?.state === "running";
  // The parent passes a new callback on every render; keep the latest one in a ref so the poll timer is not
  // restarted by unrelated re-renders.
  const onChangedRef = useRef(onChanged);
  useEffect(() => {
    onChangedRef.current = onChanged;
  }, [onChanged]);
  useEffect(() => {
    if (!running) return;
    let live = true;
    const id = setInterval(() => {
      apiGet<{ fulfilment: FulfilRun | null }>(base, {}, token).then((r) => {
        if (!live || !r.ok) return;
        setRun(r.data.fulfilment);
        if (r.data.fulfilment?.state !== "running") onChangedRef.current();
      });
    }, 2000);
    return () => {
      live = false;
      clearInterval(id);
    };
  }, [running, base, token]);

  async function collect() {
    setBusy(true);
    setError(null);
    setNotice(null);
    setPreview(null);
    const body: Record<string, unknown> = { indicator_ids: codes(inds), start: start || null, end: end || null };
    if (all54) body.all_countries = true;
    else body.country_codes = codes(ctry).map((c) => c.toUpperCase());
    const r = await apiRequest<FulfilRun>(base, { method: "POST", token, body });
    setBusy(false);
    if (!r.ok) return setError(errText(r));
    setRun(r.data);
  }

  async function download(name: string) {
    const r = await apiDownload(`${base}/files/${encodeURIComponent(name)}`, { token });
    if (!r.ok) return setError(errText(r));
    saveBlob(r.data);
  }

  const sendBody = (test: boolean) => ({ message, cc: codes(cc), ...(test ? { to: testTo } : {}) });

  async function showPreview(test: boolean) {
    setError(null);
    const r = await apiRequest<SendPreview>(`${base}/preview`, { method: "POST", token, body: sendBody(test) });
    if (!r.ok) return setError(errText(r));
    setPreview(r.data);
  }

  async function send(test: boolean) {
    const ok = window.confirm(test ? `${t("con.ff.confirmTest")} ${testTo}` : `${t("con.ff.confirmReal")} ${d.email}`);
    if (!ok) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    const r = await apiRequest<{ sent_to: string[] }>(`${base}/send`, { method: "POST", token, body: sendBody(test) });
    setBusy(false);
    if (!r.ok) {
      if (r.status === 503) setMailOff(true);
      return setError(errText(r));
    }
    setNotice(`${t("con.ff.sent")} ${r.data.sent_to.join(", ")}`);
    onChanged();
  }

  const apiUrl = (ind: string) =>
    `${PUBLIC_API_BASE}/api/v1/observations${qs({
      indicator: ind,
      iso3: d.country_codes.length === 1 ? d.country_codes[0] : undefined,
      from: d.period_start ?? undefined,
      to: d.period_end ?? undefined,
      availability: "available",
      page_size: 500,
    })}`;

  return (
    <section className="adm-box" aria-labelledby={`ff-${d.id}`} style={{ margin: "1rem 0" }}>
      <h4 id={`ff-${d.id}`}>{t("con.ff.title")}</h4>
      <p className="small muted">{t("con.ff.intro")}</p>

      <fieldset className="adm-form-grid">
        <legend className="visually-hidden">{t("con.ff.overrides")}</legend>
        <div className="field">
          <label htmlFor={`ffi-${d.id}`}>{t("common.indicators")}</label>
          <input id={`ffi-${d.id}`} type="text" value={inds} onChange={(e) => setInds(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor={`ffc-${d.id}`}>{t("common.countries")}</label>
          <input id={`ffc-${d.id}`} type="text" value={ctry} disabled={all54} placeholder="ETH, KEN" onChange={(e) => setCtry(e.target.value)} />
          <label className="check">
            <input type="checkbox" checked={all54} onChange={(e) => setAll54(e.target.checked)} /> {t("con.ff.all54")}
          </label>
        </div>
        <div className="field">
          <label htmlFor={`ffs-${d.id}`}>{t("common.from")}</label>
          <input id={`ffs-${d.id}`} type="date" value={start} onChange={(e) => setStart(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor={`ffe-${d.id}`}>{t("common.to")}</label>
          <input id={`ffe-${d.id}`} type="date" value={end} onChange={(e) => setEnd(e.target.value)} />
        </div>
      </fieldset>
      <p>
        <button type="button" className="btn" disabled={busy || running} onClick={collect}>
          {running ? t("con.ff.collecting") : t("con.ff.collect")}
        </button>
      </p>

      <div aria-live="polite">
        {error ? (
          <p className="state state--error" role="alert">
            {error}
          </p>
        ) : null}
        {notice ? (
          <p className="callout" role="status">
            {notice}
          </p>
        ) : null}
      </div>

      {run ? (
        <div>
          <p className="chip-row">
            <ToneChip tone={STATE_TONE[run.state]} label={t(`con.ff.state.${run.state}`)} />
            <span className="small muted">
              {run.run_key} · {fmtDateTime(run.started_at, locale)}
              {run.requested_by ? ` · ${run.requested_by}` : ""}
            </span>
          </p>
          {run.state === "failed" || run.state === "interrupted" ? (
            <p className="callout callout--warning" role="alert">
              {t("con.ff.notSendable")} {run.error}
            </p>
          ) : null}
          {run.withheld.length ? (
            <div className="callout callout--info">
              <p className="callout__title">{t("con.ff.withheld")}</p>
              <ul>
                {run.withheld.map((w, i) => (
                  <li key={i}>
                    {w.indicator_id} · <code>{w.dataset_id}</code> · {t("con.ff.reuse")}: {w.redistribution} · {fmtInt(w.rows, locale)} {t("con.ff.rows")}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          {run.files.length ? (
            <ul className="download-list">
              {run.files.map((f) => (
                <li key={f.name}>
                  <button type="button" className="btn btn--secondary btn--small" onClick={() => download(f.name)}>
                    {t("con.ff.download")} {f.name}
                  </button>{" "}
                  <span className="small muted">
                    {fmtInt(f.rows, locale)} {t("con.ff.rows")} · {f.countries.join(", ") || na(locale)} · {f.period || na(locale)}
                  </span>
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : (
        <p className="small muted">{t("con.ff.nothing")}</p>
      )}

      {run?.sendable ? (
        <div className="adm-form" style={{ marginTop: "1rem" }}>
          <h5>{t("con.ff.sendTitle")}</h5>
          {mailOff ? (
            <p className="callout callout--warning" role="status">
              {t("con.ff.mailOff")}
            </p>
          ) : null}
          <div className="field">
            <label htmlFor={`ffm-${d.id}`}>{t("con.ff.message")}</label>
            <textarea id={`ffm-${d.id}`} rows={3} value={message} onChange={(e) => setMessage(e.target.value)} />
          </div>
          <div className="adm-form-grid">
            <div className="field">
              <label htmlFor={`ffcc-${d.id}`}>{t("con.ff.cc")}</label>
              <input id={`ffcc-${d.id}`} type="text" value={cc} onChange={(e) => setCc(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor={`fft-${d.id}`}>{t("con.ff.testTo")}</label>
              <input id={`fft-${d.id}`} type="email" value={testTo} onChange={(e) => setTestTo(e.target.value)} />
            </div>
          </div>
          <p className="btn-row adm-row-actions">
            <button type="button" className="btn btn--secondary" disabled={busy} onClick={() => showPreview(false)}>
              {t("con.ff.preview")}
            </button>
            <button type="button" className="btn btn--secondary" disabled={busy || !testTo} onClick={() => send(true)}>
              {t("con.ff.sendTest")}
            </button>
            <button type="button" className="btn" disabled={busy || !d.contact_ok} onClick={() => send(false)}>
              {t("con.ff.sendTo")} {d.email}
            </button>
          </p>
          {!d.contact_ok ? <p className="small muted">{t("con.ff.noConsent")}</p> : null}
          {preview ? (
            <div className="adm-box">
              <p className="small">
                <strong>{t("con.ff.to")}:</strong> {preview.to.join(", ")}
                {preview.cc.length ? ` · cc ${preview.cc.join(", ")}` : ""}
                <br />
                <strong>{t("con.ff.subject")}:</strong> {preview.subject}
                <br />
                <strong>{t("con.ff.attachments")}:</strong> {preview.attachments.map((a) => a.name).join(", ")}
              </p>
              <pre className="adm-pre">{preview.body}</pre>
            </div>
          ) : null}
        </div>
      ) : null}

      {d.indicator_ids.length ? (
        <details>
          <summary>{t("con.ff.apiCall")}</summary>
          <p className="small muted">{t("con.ff.apiCallHint")}</p>
          <ul className="plain-list">
            {d.indicator_ids.map((ind) => (
              <li key={ind}>
                <code className="adm-onetime">{apiUrl(ind)}</code> <CopyButton text={apiUrl(ind)} />
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </section>
  );
}
