"use client";

import { useState } from "react";
import { apiRequest } from "@/lib/api";
import { fmtDateTime, fmtInt, na } from "@/lib/format";
import { useI18n } from "../Providers";
import { ApiError, CopyButton, errText, Loading, Notice, ToneChip, useApi } from "./common";
import type { ApiKeyRow } from "./types";

type Issued = { api_key: ApiKeyRow; key: string; warning: string };
const EMPTY = { label: "", organization: "", contact_email: "", rate: "", notes: "" };

/** Public-API keys: issue (the key is shown once, held only in this component's state), list, revoke. */
export function ApiKeysPanel({ token }: { token: string }) {
  const { locale, t } = useI18n();
  const q = useApi<{ api_keys: ApiKeyRow[]; default_rate_limit_per_hour: number }>("/api/v1/admin/api-keys", token);
  const [f, setF] = useState(EMPTY);
  const [issued, setIssued] = useState<Issued | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function issue(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setNotice(null);
    const r = await apiRequest<Issued>("/api/v1/admin/api-keys", {
      method: "POST",
      token,
      body: {
        label: f.label,
        organization: f.organization || null,
        contact_email: f.contact_email || null,
        rate_limit_per_hour: f.rate ? Number(f.rate) : null,
        notes: f.notes || null,
      },
    });
    setBusy(false);
    if (!r.ok) return setError(errText(r));
    setIssued(r.data);
    setF(EMPTY);
    q.reload();
  }

  async function revoke(k: ApiKeyRow) {
    if (!window.confirm(`${t("con.key.revokeConfirm")} ${k.prefix}… (${k.label})`)) return;
    const r = await apiRequest<{ ok: boolean }>(`/api/v1/admin/api-keys/${encodeURIComponent(k.id)}`, { method: "DELETE", token });
    if (!r.ok) return setError(errText(r));
    setNotice(`${k.prefix}…: ${t("con.key.revoked")}`);
    q.reload();
  }

  const dflt = q.data?.ok ? q.data.data.default_rate_limit_per_hour : null;
  return (
    <section aria-labelledby="keys-title" className="adm-section">
      <h2 id="keys-title">{t("con.key.title")}</h2>
      <p className="muted">{t("con.key.intro")}</p>
      <p className="small">
        {t("con.key.usage")} <code>X-API-Key: fsh_live_…</code>
      </p>
      <Notice error={error} notice={notice} />
      {issued ? (
        <div className="callout callout--warning" role="status">
          <span className="callout__icon" aria-hidden="true">
            !
          </span>
          <div className="adm-onetime">
            <p className="callout__title">
              {t("con.key.onceTitle")} {issued.api_key.label}
            </p>
            <p>
              <code>{issued.key}</code> <CopyButton text={issued.key} />
            </p>
            <p className="small">{t("con.key.onceBody")}</p>
            <p>
              <button type="button" className="btn btn--secondary" onClick={() => setIssued(null)}>
                {t("users.tempDone")}
              </button>
            </p>
          </div>
        </div>
      ) : null}

      <form className="adm-form card" onSubmit={issue} aria-labelledby="keys-new">
        <h3 id="keys-new">{t("con.key.new")}</h3>
        <div className="adm-form-grid">
          <div className="field">
            <label htmlFor="k-label">{t("con.key.label")}</label>
            <input id="k-label" type="text" required minLength={2} maxLength={200} value={f.label} onChange={(e) => setF({ ...f, label: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor="k-org">{t("con.key.org")}</label>
            <input id="k-org" type="text" maxLength={200} value={f.organization} onChange={(e) => setF({ ...f, organization: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor="k-contact">{t("con.key.contact")}</label>
            <input id="k-contact" type="email" value={f.contact_email} onChange={(e) => setF({ ...f, contact_email: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor="k-rate">{t("con.key.limit")}</label>
            <input
              id="k-rate"
              type="number"
              min={1}
              inputMode="numeric"
              value={f.rate}
              placeholder={dflt ? String(dflt) : ""}
              aria-describedby="k-rate-hint"
              onChange={(e) => setF({ ...f, rate: e.target.value })}
            />
            <p id="k-rate-hint" className="small muted">
              {t("con.key.limitHint")} {dflt ? fmtInt(dflt, locale) : ""}
            </p>
          </div>
        </div>
        <div className="field">
          <label htmlFor="k-notes">{t("con.key.notes")}</label>
          <textarea id="k-notes" rows={2} maxLength={4000} value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} />
        </div>
        <p>
          <button className="btn" type="submit" disabled={busy}>
            {t("con.key.issue")}
          </button>
        </p>
      </form>

      {!q.data ? (
        <Loading />
      ) : !q.data.ok ? (
        <ApiError r={q.data} />
      ) : q.data.data.api_keys.length === 0 ? (
        <p className="state state--empty">{t("con.key.none")}</p>
      ) : (
        <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="keys-title">
          <table className="data">
            <thead>
              <tr>
                <th scope="col">{t("con.key.prefix")}</th>
                <th scope="col">{t("con.key.label")}</th>
                <th scope="col">{t("con.key.contact")}</th>
                <th scope="col">{t("con.key.limit")}</th>
                <th scope="col">{t("con.key.issued")}</th>
                <th scope="col">{t("con.key.lastUsed")}</th>
                <th scope="col">{t("common.status")}</th>
                <th scope="col">
                  <span className="visually-hidden">{t("users.actions")}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {q.data.data.api_keys.map((k) => (
                <tr key={k.id} className={k.revoked_at ? "muted" : undefined}>
                  <td>
                    <code>{k.prefix}…</code>
                  </td>
                  <td>
                    {k.label}
                    {k.organization ? <div className="small muted">{k.organization}</div> : null}
                    {k.notes ? <div className="small muted">{k.notes}</div> : null}
                  </td>
                  <td className="small">{k.contact_email ?? na(locale)}</td>
                  <td className="small nowrap">
                    {fmtInt(k.effective_rate_limit_per_hour, locale)}/h{k.rate_limit_per_hour === null ? ` (${t("con.key.default")})` : ""}
                  </td>
                  <td className="small nowrap">{fmtDateTime(k.created_at, locale)}</td>
                  <td className="small nowrap">{k.last_used_at ? fmtDateTime(k.last_used_at, locale) : t("con.key.never")}</td>
                  <td>
                    {k.revoked_at ? (
                      <ToneChip tone="neutral" label={`${t("con.key.revokedOn")} ${fmtDateTime(k.revoked_at, locale)}`} />
                    ) : (
                      <ToneChip tone="good" label={t("con.key.active")} />
                    )}
                  </td>
                  <td>
                    {!k.revoked_at ? (
                      <button type="button" className="btn btn--secondary btn--small" onClick={() => revoke(k)}>
                        {t("con.key.revoke")}
                      </button>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
