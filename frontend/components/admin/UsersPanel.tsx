"use client";

import { useCallback, useEffect, useState } from "react";
import { apiGet, apiRequest, type ApiResult } from "@/lib/api";
import type { UserRow, UserWithTempPassword } from "@/lib/types";
import { fmtDateTime } from "@/lib/format";
import type { MessageKey } from "@/lib/i18n";
import { useI18n } from "../Providers";

const ROLES: UserRow["role"][] = ["viewer", "analyst", "reviewer", "publisher", "admin"];

type Draft = { name: string; role: UserRow["role"]; allCountries: boolean; countries: string; restricted: boolean; active: boolean };

function parseCodes(v: string): string[] {
  return v
    .split(/[\s,;]+/)
    .map((c) => c.trim().toUpperCase())
    .filter(Boolean);
}

function draftOf(u: UserRow): Draft {
  return {
    name: u.name,
    role: u.role,
    allCountries: u.country_scope === null,
    countries: (u.country_scope ?? []).join(", "),
    restricted: u.can_access_restricted,
    active: u.is_active,
  };
}

/** Role, country scope and restricted-data rights for one user; used for both create and edit. */
function PermissionFields({ id, d, set }: { id: string; d: Draft; set: (d: Draft) => void }) {
  const { t } = useI18n();
  return (
    <>
      <div className="field">
        <label htmlFor={`${id}-role`}>{t("auth.role")}</label>
        <select id={`${id}-role`} value={d.role} onChange={(e) => set({ ...d, role: e.target.value as UserRow["role"] })}>
          {ROLES.map((r) => (
            <option key={r} value={r}>
              {r} — {t(`users.role.${r}` as MessageKey)}
            </option>
          ))}
        </select>
      </div>
      <fieldset className="field">
        <legend>{t("users.countries")}</legend>
        <label className="check">
          <input type="checkbox" checked={d.allCountries} onChange={(e) => set({ ...d, allCountries: e.target.checked })} /> {t("users.allCountries")}
        </label>
        {!d.allCountries ? (
          <>
            <label htmlFor={`${id}-iso`} className="visually-hidden">
              {t("users.countryCodes")}
            </label>
            <input
              id={`${id}-iso`}
              type="text"
              value={d.countries}
              placeholder="KEN, ETH, SOM"
              aria-describedby={`${id}-iso-hint`}
              onChange={(e) => set({ ...d, countries: e.target.value })}
            />
            <p id={`${id}-iso-hint`} className="small muted">
              {t("users.countryHint")}
            </p>
          </>
        ) : null}
      </fieldset>
      <label className="check">
        <input type="checkbox" checked={d.restricted} onChange={(e) => set({ ...d, restricted: e.target.checked })} /> {t("users.restrictedLabel")}
      </label>
    </>
  );
}

function TempPassword({ email, password, onClose }: { email: string; password: string; onClose: () => void }) {
  const { t } = useI18n();
  const [copied, setCopied] = useState(false);
  return (
    <div className="callout callout--warning" role="status">
      <span className="callout__icon" aria-hidden="true">
        !
      </span>
      <div>
        <p className="callout__title">
          {t("users.tempTitle")} <code>{email}</code>
        </p>
        <p>
          <code className="temp-password">{password}</code>{" "}
          <button
            type="button"
            className="btn btn--secondary"
            onClick={() => {
              navigator.clipboard?.writeText(password).then(() => setCopied(true), () => undefined);
            }}
          >
            {copied ? t("users.copied") : t("users.copy")}
          </button>
        </p>
        <p className="small">{t("users.tempBody")}</p>
        <p>
          <button type="button" className="btn btn--secondary" onClick={onClose}>
            {t("users.tempDone")}
          </button>
        </p>
      </div>
    </div>
  );
}

/** User administration for admins: create accounts, set role / country scope / restricted access, reset passwords. */
export function UsersPanel({ token, selfId }: { token: string; selfId: string }) {
  const { locale, t } = useI18n();
  const [rows, setRows] = useState<ApiResult<UserRow[]> | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [creating, setCreating] = useState(false);
  const [newEmail, setNewEmail] = useState("");
  const [newDraft, setNewDraft] = useState<Draft>({ name: "", role: "viewer", allCountries: true, countries: "", restricted: false, active: true });
  const [temp, setTemp] = useState<{ email: string; password: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => apiGet<UserRow[]>("/api/v1/users", {}, token).then(setRows), [token]);
  useEffect(() => {
    let live = true;
    apiGet<UserRow[]>("/api/v1/users", {}, token).then((r) => {
      if (live) setRows(r);
    });
    return () => {
      live = false;
    };
  }, [token]);

  function scopeBody(d: Draft) {
    return d.allCountries ? { all_countries: true } : { country_scope: parseCodes(d.countries) };
  }

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (!newDraft.allCountries && parseCodes(newDraft.countries).length === 0) return setError(t("users.needCountry"));
    setBusy(true);
    const r = await apiRequest<UserWithTempPassword>("/api/v1/users", {
      method: "POST",
      token,
      body: {
        email: newEmail,
        name: newDraft.name,
        role: newDraft.role,
        country_scope: newDraft.allCountries ? null : parseCodes(newDraft.countries),
        can_access_restricted: newDraft.restricted,
      },
    });
    setBusy(false);
    if (!r.ok) return setError(`${r.message}${r.status ? ` (HTTP ${r.status})` : ""}`);
    setTemp({ email: r.data.user.email, password: r.data.temporary_password });
    setCreating(false);
    setNewEmail("");
    setNewDraft({ name: "", role: "viewer", allCountries: true, countries: "", restricted: false, active: true });
    await load();
  }

  async function save(u: UserRow) {
    if (!draft) return;
    setError(null);
    if (!draft.allCountries && parseCodes(draft.countries).length === 0) return setError(t("users.needCountry"));
    setBusy(true);
    const r = await apiRequest<UserRow>(`/api/v1/users/${encodeURIComponent(u.id)}`, {
      method: "PATCH",
      token,
      body: { name: draft.name, role: draft.role, can_access_restricted: draft.restricted, is_active: draft.active, ...scopeBody(draft) },
    });
    setBusy(false);
    if (!r.ok) return setError(`${r.message}${r.status ? ` (HTTP ${r.status})` : ""}`);
    setEditing(null);
    setDraft(null);
    setNotice(`${u.email}: ${t("users.saved")}`);
    await load();
  }

  async function reset(u: UserRow) {
    if (!window.confirm(`${t("users.resetConfirm")} ${u.email}`)) return;
    setError(null);
    setBusy(true);
    const r = await apiRequest<UserWithTempPassword>(`/api/v1/users/${encodeURIComponent(u.id)}/reset-password`, { method: "POST", token });
    setBusy(false);
    if (!r.ok) return setError(`${r.message}${r.status ? ` (HTTP ${r.status})` : ""}`);
    setTemp({ email: u.email, password: r.data.temporary_password });
    await load();
  }

  if (!rows) {
    return (
      <div className="state state--loading" role="status">
        <span className="spinner" aria-hidden="true" />
        {t("state.loading")}
      </div>
    );
  }
  if (!rows.ok) {
    return (
      <section aria-labelledby="users-title">
        <h2 id="users-title">{t("users.title")}</h2>
        <p className="state state--empty">{rows.status === 403 ? t("ops.adminOnly") : `${t("state.error")} (${rows.message})`}</p>
      </section>
    );
  }

  return (
    <section aria-labelledby="users-title" className="users">
      <h2 id="users-title">{t("users.title")}</h2>
      <p className="muted">{t("users.intro")}</p>
      {temp ? <TempPassword email={temp.email} password={temp.password} onClose={() => setTemp(null)} /> : null}
      <div aria-live="polite">
        {error ? (
          <p className="state state--error" role="alert">
            {error}
          </p>
        ) : notice ? (
          <p className="callout" role="status">
            {notice}
          </p>
        ) : null}
      </div>

      {creating ? (
        <form className="card users-form" onSubmit={create} aria-labelledby="users-new">
          <h3 id="users-new">{t("users.new")}</h3>
          <div className="field">
            <label htmlFor="nu-email">{t("auth.email")}</label>
            <input id="nu-email" type="email" required value={newEmail} onChange={(e) => setNewEmail(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="nu-name">{t("users.name")}</label>
            <input id="nu-name" type="text" required value={newDraft.name} onChange={(e) => setNewDraft({ ...newDraft, name: e.target.value })} />
          </div>
          <PermissionFields id="nu" d={newDraft} set={setNewDraft} />
          <p className="actions">
            <button className="btn" type="submit" disabled={busy}>
              {t("users.create")}
            </button>{" "}
            <button className="btn btn--secondary" type="button" onClick={() => setCreating(false)}>
              {t("common.cancel")}
            </button>
          </p>
        </form>
      ) : (
        <p>
          <button className="btn" type="button" onClick={() => setCreating(true)}>
            {t("users.new")}
          </button>
        </p>
      )}

      <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="users-title">
        <table className="data">
          <thead>
            <tr>
              <th scope="col">{t("users.name")}</th>
              <th scope="col">{t("auth.role")}</th>
              <th scope="col">{t("users.countries")}</th>
              <th scope="col">{t("users.restricted")}</th>
              <th scope="col">{t("common.status")}</th>
              <th scope="col">{t("users.lastLogin")}</th>
              <th scope="col">
                <span className="visually-hidden">{t("users.actions")}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.data.map((u) =>
              editing === u.id && draft ? (
                <tr key={u.id} className="users-editing">
                  <td colSpan={7}>
                    <form
                      className="users-form"
                      aria-label={`${t("users.edit")} ${u.email}`}
                      onSubmit={(e) => {
                        e.preventDefault();
                        save(u);
                      }}
                    >
                      <p>
                        <strong>{u.email}</strong>
                      </p>
                      <div className="field">
                        <label htmlFor={`ed-${u.id}-name`}>{t("users.name")}</label>
                        <input id={`ed-${u.id}-name`} type="text" required value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} />
                      </div>
                      <PermissionFields id={`ed-${u.id}`} d={draft} set={setDraft} />
                      <label className="check">
                        <input type="checkbox" checked={draft.active} disabled={u.id === selfId} onChange={(e) => setDraft({ ...draft, active: e.target.checked })} />{" "}
                        {t("users.activeLabel")}
                      </label>
                      {u.id === selfId ? <p className="small muted">{t("users.selfNote")}</p> : null}
                      <p className="actions">
                        <button className="btn" type="submit" disabled={busy}>
                          {t("common.save")}
                        </button>{" "}
                        <button
                          className="btn btn--secondary"
                          type="button"
                          onClick={() => {
                            setEditing(null);
                            setDraft(null);
                          }}
                        >
                          {t("common.cancel")}
                        </button>
                      </p>
                    </form>
                  </td>
                </tr>
              ) : (
                <tr key={u.id} className={u.is_active ? undefined : "muted"}>
                  <td>
                    {u.name}
                    {u.id === selfId ? ` (${t("users.you")})` : ""}
                    <div className="small">{u.email}</div>
                  </td>
                  <td>{u.role}</td>
                  <td className="small">{u.country_scope ? u.country_scope.join(", ") : t("users.allCountries")}</td>
                  <td>{u.can_access_restricted ? t("common.yes") : t("common.no")}</td>
                  <td className="small">
                    {u.is_active ? t("users.active") : t("users.inactive")}
                    {u.must_change_password ? <div>{t("users.pendingChange")}</div> : null}
                  </td>
                  <td className="nowrap small">{u.last_login_at ? fmtDateTime(u.last_login_at, locale) : "—"}</td>
                  <td className="nowrap">
                    <button
                      type="button"
                      className="btn btn--secondary"
                      onClick={() => {
                        setEditing(u.id);
                        setDraft(draftOf(u));
                        setNotice(null);
                        setError(null);
                      }}
                    >
                      {t("users.edit")}
                    </button>{" "}
                    <button type="button" className="btn btn--secondary" disabled={busy} onClick={() => reset(u)}>
                      {t("users.reset")}
                    </button>
                  </td>
                </tr>
              ),
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
