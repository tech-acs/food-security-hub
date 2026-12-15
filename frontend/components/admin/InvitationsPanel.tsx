"use client";

import { useState } from "react";
import { apiRequest } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import type { MessageKey } from "@/lib/i18n";
import { useI18n } from "../Providers";
import { ApiError, CopyButton, errText, Loading, Notice, ToneChip, useApi } from "./common";
import type { Invitation, InviteResult } from "./types";

const ROLES = ["viewer", "analyst", "reviewer", "publisher", "admin"];
const STATE_TONE = { registered: "good", awaiting: "warning", expired: "neutral" } as const;

/** Invitations: links come back once (hand them over when email is off); list, resend, withdraw, preview. */
export function InvitationsPanel({ token }: { token: string }) {
  const { locale, t } = useI18n();
  const q = useApi<{ mail_configured: boolean; invitations: Invitation[] }>("/api/v1/admin/invitations", token);
  const [emails, setEmails] = useState("");
  const [role, setRole] = useState("viewer");
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const [result, setResult] = useState<InviteResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const body = (addresses: string, r = role) => ({ emails: addresses, role: r, subject: subject || null, message: message || null });

  async function invite(addresses: string, r?: string) {
    setBusy(true);
    setError(null);
    setNotice(null);
    const res = await apiRequest<InviteResult>("/api/v1/admin/invitations", { method: "POST", token, body: body(addresses, r) });
    setBusy(false);
    if (!res.ok) return setError(errText(res));
    setResult(res.data);
    setEmails("");
    q.reload();
  }

  async function preview() {
    setBusy(true);
    setError(null);
    setNotice(null);
    const res = await apiRequest<{ sent_to: string }>("/api/v1/admin/invitations/preview", { method: "POST", token, body: body(emails || "preview@example.org") });
    setBusy(false);
    if (!res.ok) return setError(res.status === 503 ? t("con.inv.previewOff") : errText(res));
    setNotice(`${t("con.inv.previewSent")} ${res.data.sent_to}`);
  }

  async function withdraw(i: Invitation) {
    if (!window.confirm(`${t("con.inv.withdrawConfirm")} ${i.email}`)) return;
    const res = await apiRequest<{ ok: boolean }>(`/api/v1/admin/invitations/${encodeURIComponent(i.id)}`, { method: "DELETE", token });
    if (!res.ok) return setError(errText(res));
    q.reload();
  }

  const mailOn = q.data?.ok ? q.data.data.mail_configured : true;
  return (
    <section aria-labelledby="inv-title" className="adm-section">
      <h2 id="inv-title">{t("con.inv.title")}</h2>
      <p className="muted">{t("con.inv.intro")}</p>
      {!mailOn ? (
        <p className="callout callout--info" role="status">
          {t("con.inv.mailOff")}
        </p>
      ) : null}
      <Notice error={error} notice={notice} />
      {result ? (
        <div className="callout callout--warning" role="status">
          <span className="callout__icon" aria-hidden="true">
            !
          </span>
          <div className="adm-onetime">
            <p className="callout__title">{t("con.inv.linksTitle")}</p>
            <p className="small">{result.mail_configured ? t("con.inv.linksSent") : t("con.inv.linksHand")}</p>
            <ul className="plain-list">
              {result.invited.map((x) => (
                <li key={x.email}>
                  <strong>{x.email}</strong>: <code>{x.link}</code> <CopyButton text={x.link} />
                </li>
              ))}
            </ul>
            {result.skipped_registered.length ? (
              <p className="small">
                {t("con.inv.skipped")} {result.skipped_registered.join(", ")}
              </p>
            ) : null}
            <p>
              <button type="button" className="btn btn--secondary" onClick={() => setResult(null)}>
                {t("users.tempDone")}
              </button>
            </p>
          </div>
        </div>
      ) : null}
      <form
        className="adm-form card"
        onSubmit={(e) => {
          e.preventDefault();
          invite(emails);
        }}
      >
        <div className="field">
          <label htmlFor="inv-emails">{t("con.inv.addresses")}</label>
          <textarea id="inv-emails" required rows={3} value={emails} onChange={(e) => setEmails(e.target.value)} aria-describedby="inv-emails-hint" />
          <p id="inv-emails-hint" className="small muted">
            {t("con.inv.addressesHint")}
          </p>
        </div>
        <div className="adm-form-grid">
          <div className="field">
            <label htmlFor="inv-role">{t("auth.role")}</label>
            <select id="inv-role" value={role} onChange={(e) => setRole(e.target.value)}>
              {ROLES.map((r) => (
                <option key={r} value={r}>
                  {r} — {t(`users.role.${r}` as MessageKey)}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="inv-subject">{t("con.inv.subject")}</label>
            <input id="inv-subject" type="text" maxLength={200} value={subject} onChange={(e) => setSubject(e.target.value)} />
          </div>
        </div>
        <div className="field">
          <label htmlFor="inv-message">{t("con.inv.message")}</label>
          <textarea id="inv-message" rows={3} maxLength={4000} value={message} onChange={(e) => setMessage(e.target.value)} />
        </div>
        <p className="adm-row-actions">
          <button className="btn" type="submit" disabled={busy}>
            {t("con.inv.send")}
          </button>
          <button className="btn btn--secondary" type="button" disabled={busy} onClick={preview}>
            {t("con.inv.preview")}
          </button>
        </p>
      </form>

      {!q.data ? (
        <Loading />
      ) : !q.data.ok ? (
        <ApiError r={q.data} />
      ) : q.data.data.invitations.length === 0 ? (
        <p className="state state--empty">{t("con.inv.none")}</p>
      ) : (
        <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="inv-title">
          <table className="data">
            <thead>
              <tr>
                <th scope="col">{t("auth.email")}</th>
                <th scope="col">{t("auth.role")}</th>
                <th scope="col">{t("common.status")}</th>
                <th scope="col">{t("con.inv.lastSent")}</th>
                <th scope="col">{t("con.inv.expires")}</th>
                <th scope="col">
                  <span className="visually-hidden">{t("users.actions")}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {q.data.data.invitations.map((i) => (
                <tr key={i.id}>
                  <td>{i.email}</td>
                  <td>{i.role}</td>
                  <td>
                    <ToneChip tone={STATE_TONE[i.state]} label={t(`con.inv.state.${i.state}` as MessageKey)} />
                  </td>
                  <td className="small nowrap">
                    {fmtDateTime(i.last_sent_at, locale)} · ×{i.send_count}
                  </td>
                  <td className="small nowrap">{i.state === "registered" ? fmtDateTime(i.registered_at, locale) : fmtDateTime(i.expires_at, locale)}</td>
                  <td className="adm-row-actions">
                    {i.state !== "registered" ? (
                      <>
                        <button type="button" className="btn btn--secondary btn--small" disabled={busy} onClick={() => invite(i.email, i.role)}>
                          {t("con.inv.resend")}
                        </button>
                        <button type="button" className="btn btn--secondary btn--small" onClick={() => withdraw(i)}>
                          {t("con.inv.withdraw")}
                        </button>
                      </>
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
