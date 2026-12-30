"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { apiRequest } from "@/lib/api";
import { fmtDate, fmtInt } from "@/lib/format";
import { indicatorName } from "@/lib/indicators-fr";
import { MODULES_FR } from "@/lib/modules-fr";
import { findGroup, type GroupCategoryOption, type GroupOption } from "@/lib/country-groups";
import { CountryGroupOptions } from "../CountryGroupOptions";
import { useI18n } from "../Providers";
import { countryName, countryOptions } from "./countries";
import { FormStatus, useFailText } from "./FormStatus";
import { Honeypot } from "./Honeypot";
import "./account.css";
import { baseLocale } from "@/lib/i18n";

export type PickerModule = { id: string; name: string };
export type PickerIndicator = { id: string; name: string; module_id: string };
type Available = { indicator_id: string; countries_with_data: number; first_period: string | null; last_period: string | null };
type Submitted = { reference: string | null; already_available: Available[] };

const MAX_INDICATORS = 20;
const MAX_COUNTRIES = 60;
const SCOPES = [
  ["country", "acct.dr.scope.country"],
  ["subnational", "acct.dr.scope.subnational"],
  ["regional", "acct.dr.scope.regional"],
  ["continental", "acct.dr.scope.continental"],
] as const;
const FORMATS = [
  ["csv", "CSV"],
  ["xlsx", "Excel (XLSX)"],
  ["json", "JSON"],
  ["other", "acct.dr.format.other"],
] as const;
const SEEN = [
  ["yes", "common.yes"],
  ["no", "common.no"],
  ["not_sure", "acct.dr.notSure"],
] as const;

/** The public data-request form. Requests are read only by ECA administrators and never published. */
export function RequestDataForm({
  modules,
  indicators,
  groups = null,
}: {
  modules: PickerModule[];
  indicators: PickerIndicator[];
  /** ECA groupings: adding one ticks its member States. */
  groups?: GroupCategoryOption[] | null;
}) {
  const { locale, t } = useI18n();
  const fail = useFailText();
  const [f, setF] = useState({
    name: "",
    email: "",
    organization: "",
    role_title: "",
    country: "",
    topic: "",
    spatial_scope: "",
    time_period: "",
    period_start: "",
    period_end: "",
    format_preferred: "",
    description: "",
    seen_on_platform: "",
    seen_link: "",
    reason: "",
    needed_by: "",
  });
  const [noDeadline, setNoDeadline] = useState(false);
  const [contactOk, setContactOk] = useState(true);
  const [inds, setInds] = useState<string[]>([]);
  const [countries, setCountries] = useState<string[]>([]);
  const [added, setAdded] = useState<GroupOption | null>(null);
  const [website, setWebsite] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<Submitted | null>(null);

  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
    setF({ ...f, [k]: e.target.value });
  const names = useMemo(() => new Map(indicators.map((i) => [i.id, indicatorName(locale, i.id, i.name)])), [indicators, locale]);
  const modName = (m: PickerModule) => (locale === "fr" ? (MODULES_FR[m.id]?.name ?? m.name) : m.name);
  const byModule = useMemo(
    () => modules.map((m) => ({ m, items: indicators.filter((i) => i.module_id === m.id) })).filter((g) => g.items.length),
    [modules, indicators],
  );
  const options = useMemo(() => countryOptions(locale), [locale]);

  function toggle(list: string[], setList: (v: string[]) => void, id: string, max: number) {
    if (list.includes(id)) setList(list.filter((x) => x !== id));
    else if (list.length < max) setList([...list, id]);
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (f.description.trim().length < 20) return setError(t("acct.dr.descTooShort"));
    if (f.spatial_scope === "country" && countries.length === 0) return setError(t("acct.dr.needCountry"));
    if (f.period_start && f.period_end && f.period_start > f.period_end) return setError(t("acct.dr.periodOrder"));
    setBusy(true);
    const r = await apiRequest<Submitted>("/api/v1/data-requests", {
      method: "POST",
      body: {
        ...f,
        name: f.name.trim(),
        email: f.email.trim(),
        description: f.description.trim(),
        period_start: f.period_start || null,
        period_end: f.period_end || null,
        needed_by: noDeadline ? "no_deadline" : f.needed_by || null,
        indicator_ids: inds,
        country_codes: countries,
        contact_ok: contactOk,
        language: baseLocale(locale),
        website,
      },
    });
    setBusy(false);
    if (!r.ok) return setError(fail(r));
    setDone(r.data);
    window.scrollTo({ top: 0 });
  }

  if (done) {
    return (
      <div className="acct-stack">
        <div className="callout" role="status">
          <div>
            <p className="callout__title">{t("acct.dr.received")}</p>
            {done.reference ? (
              <>
                <p>{t("acct.dr.keepRef")}</p>
                <p className="acct-ref">{done.reference}</p>
              </>
            ) : null}
            <p>{contactOk ? t("acct.dr.receiptSent") : t("acct.dr.noReceipt")}</p>
          </div>
        </div>
        {done.already_available?.length ? (
          <section className="card" aria-labelledby="dr-avail">
            <h2 id="dr-avail">{t("acct.dr.alreadyTitle")}</h2>
            <p>{t("acct.dr.alreadyBody")}</p>
            <ul>
              {done.already_available.map((a) => (
                <li key={a.indicator_id}>
                  <Link href={`/evidence?indicator=${encodeURIComponent(a.indicator_id)}&availability=available`}>
                    {names.get(a.indicator_id) ?? a.indicator_id}
                  </Link>{" "}
                  · {fmtInt(a.countries_with_data, locale)} {t("acct.dr.countriesWithData")}
                  {a.first_period ? `, ${fmtDate(a.first_period, locale)} – ${fmtDate(a.last_period, locale)}` : ""}
                </li>
              ))}
            </ul>
          </section>
        ) : null}
      </div>
    );
  }

  return (
    <form className="acct-form" onSubmit={submit}>
      <Honeypot value={website} onChange={setWebsite} />
      <div className="callout callout--info">
        <div>
          <p className="callout__title">{t("acct.dr.privacyTitle")}</p>
          <p>{t("acct.dr.privacy")}</p>
        </div>
      </div>

      <fieldset>
        <legend>{t("acct.dr.about")}</legend>
        <div className="acct-row">
          <div className="field">
            <label htmlFor="dr-name">{t("users.name")}</label>
            <input id="dr-name" type="text" autoComplete="name" required minLength={2} maxLength={200} value={f.name} onChange={set("name")} />
          </div>
          <div className="field">
            <label htmlFor="dr-email">{t("auth.email")}</label>
            <input id="dr-email" type="email" autoComplete="email" required maxLength={200} value={f.email} onChange={set("email")} />
          </div>
          <div className="field">
            <label htmlFor="dr-org">{t("acct.organization")}</label>
            <input id="dr-org" type="text" autoComplete="organization" maxLength={200} value={f.organization} onChange={set("organization")} />
          </div>
          <div className="field">
            <label htmlFor="dr-role">{t("acct.dr.roleTitle")}</label>
            <input id="dr-role" type="text" autoComplete="organization-title" maxLength={200} value={f.role_title} onChange={set("role_title")} />
          </div>
          <div className="field">
            <label htmlFor="dr-based">{t("acct.country")}</label>
            <select id="dr-based" value={f.country} onChange={set("country")}>
              <option value="">{t("acct.notStated")}</option>
              {options.map((c) => (
                <option key={c.iso3} value={c.iso3}>
                  {c.name}
                </option>
              ))}
            </select>
          </div>
        </div>
      </fieldset>

      <fieldset>
        <legend>{t("acct.dr.what")}</legend>
        <div className="field">
          <label htmlFor="dr-topic">{t("acct.dr.topic")}</label>
          <select id="dr-topic" value={f.topic} onChange={set("topic")}>
            <option value="">{t("acct.notStated")}</option>
            {modules.map((m) => (
              <option key={m.id} value={m.id}>
                {m.id} · {modName(m)}
              </option>
            ))}
            <option value="other">{t("acct.dr.topicOther")}</option>
          </select>
        </div>
        {byModule.length ? (
          <div className="field" role="group" aria-labelledby="dr-ind-label">
            <p id="dr-ind-label" className="field-label">
              <strong>{t("acct.dr.indicators")}</strong>{" "}
              <span className="acct-hint">
                ({inds.length}/{MAX_INDICATORS})
              </span>
            </p>
            <div className="acct-scroll">
              {byModule.map(({ m, items }) => (
                <div key={m.id} className="acct-group">
                  <h2>
                    {m.id} · {modName(m)}
                  </h2>
                  <div className="acct-choices acct-choices--flat">
                    {items.map((i) => (
                      <label key={i.id}>
                        <input
                          type="checkbox"
                          checked={inds.includes(i.id)}
                          disabled={!inds.includes(i.id) && inds.length >= MAX_INDICATORS}
                          onChange={() => toggle(inds, setInds, i.id, MAX_INDICATORS)}
                        />
                        <span>{names.get(i.id)}</span>
                      </label>
                    ))}
                  </div>
                </div>
              ))}
            </div>
            <p className="acct-hint">{t("acct.dr.indicatorsHint")}</p>
          </div>
        ) : (
          <p className="acct-hint">{t("acct.dr.noPicker")}</p>
        )}
        <div className="field">
          <label htmlFor="dr-desc">{t("acct.dr.description")}</label>
          <textarea id="dr-desc" required minLength={20} maxLength={4000} aria-describedby="dr-desc-hint" value={f.description} onChange={set("description")} />
          <p id="dr-desc-hint" className="acct-hint">
            {t("acct.dr.descriptionHint")}
          </p>
        </div>
      </fieldset>

      <fieldset>
        <legend>{t("acct.dr.whereWhen")}</legend>
        <div className="field">
          <label htmlFor="dr-scope">{t("acct.dr.scope")}</label>
          <select id="dr-scope" value={f.spatial_scope} onChange={set("spatial_scope")}>
            <option value="">{t("acct.notStated")}</option>
            {SCOPES.map(([v, key]) => (
              <option key={v} value={v}>
                {t(key)}
              </option>
            ))}
          </select>
        </div>
        <div className="field" role="group" aria-labelledby="dr-c-label">
          <p id="dr-c-label" className="field-label">
            <strong>{t("acct.dr.countries")}</strong>{" "}
            <span className="acct-hint">
              ({countries.length}/54){f.spatial_scope === "country" ? ` · ${t("acct.dr.required")}` : ""}
            </span>
          </p>
          <div className="acct-tools">
            <button type="button" onClick={() => setCountries(options.map((c) => c.iso3))}>
              {t("acct.dr.allCountries")}
            </button>
            <button type="button" onClick={() => { setCountries([]); setAdded(null); }}>
              {t("acct.dr.clear")}
            </button>
            {groups ? (
              <select
                aria-label={t("grp.add")}
                value=""
                onChange={(e) => {
                  const g = findGroup(groups, e.target.value);
                  if (!g) return;
                  setCountries((cur) => [...cur, ...g.members.filter((m) => !cur.includes(m))]);
                  setAdded(g);
                }}
              >
                <option value="">{t("grp.add")}</option>
                <CountryGroupOptions cats={groups} />
              </select>
            ) : null}
            {countries.length ? (
              <span className="acct-hint">{countries.map((c) => countryName(c, locale)).slice(0, 6).join(", ")}{countries.length > 6 ? "…" : ""}</span>
            ) : null}
          </div>
          <div className="acct-choices acct-scroll">
            {options.map((c) => (
              <label key={c.iso3}>
                <input type="checkbox" checked={countries.includes(c.iso3)} onChange={() => toggle(countries, setCountries, c.iso3, MAX_COUNTRIES)} />
                <span>{c.name}</span>
              </label>
            ))}
          </div>
          {added ? (
            <p className="acct-hint" role="status">
              {t("grp.added")}: <strong>{added.name}</strong> ({fmtInt(added.count, locale)} {t("grp.countries")}). {t("grp.source")}
              {added.note ? <span className="grp-note">{added.note}</span> : null}
            </p>
          ) : null}
          <p className="acct-hint">{t("acct.dr.countriesHint")}</p>
        </div>
        <div className="acct-row">
          <div className="field">
            <label htmlFor="dr-from">{t("acct.dr.from")}</label>
            <input id="dr-from" type="date" value={f.period_start} onChange={set("period_start")} />
          </div>
          <div className="field">
            <label htmlFor="dr-to">{t("acct.dr.to")}</label>
            <input id="dr-to" type="date" value={f.period_end} onChange={set("period_end")} />
          </div>
        </div>
        <div className="field">
          <label htmlFor="dr-period">{t("acct.dr.periodText")}</label>
          <input id="dr-period" type="text" maxLength={120} placeholder={t("acct.dr.periodPlaceholder")} value={f.time_period} onChange={set("time_period")} />
        </div>
      </fieldset>

      <fieldset>
        <legend>{t("acct.dr.delivery")}</legend>
        <div className="acct-row">
          <div className="field">
            <label htmlFor="dr-format">{t("acct.dr.format")}</label>
            <select id="dr-format" value={f.format_preferred} onChange={set("format_preferred")}>
              <option value="">{t("acct.notStated")}</option>
              {FORMATS.map(([v, label]) => (
                <option key={v} value={v}>
                  {label === "acct.dr.format.other" ? t(label) : label}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="dr-needed">{t("acct.dr.neededBy")}</label>
            <input id="dr-needed" type="date" disabled={noDeadline} value={f.needed_by} onChange={set("needed_by")} />
            <div className="acct-radio">
              <label>
                <input type="checkbox" checked={noDeadline} onChange={(e) => setNoDeadline(e.target.checked)} />
                {t("acct.dr.noDeadline")}
              </label>
            </div>
          </div>
        </div>
        <div className="field">
          <label htmlFor="dr-reason">{t("acct.dr.reason")}</label>
          <textarea id="dr-reason" maxLength={2000} value={f.reason} onChange={set("reason")} />
        </div>
        <div className="acct-row">
          <div className="field">
            <label htmlFor="dr-seen">{t("acct.dr.seen")}</label>
            <select id="dr-seen" value={f.seen_on_platform} onChange={set("seen_on_platform")}>
              <option value="">{t("acct.notStated")}</option>
              {SEEN.map(([v, key]) => (
                <option key={v} value={v}>
                  {t(key)}
                </option>
              ))}
            </select>
          </div>
          {f.seen_on_platform === "yes" ? (
            <div className="field">
              <label htmlFor="dr-seen-link">{t("acct.dr.seenLink")}</label>
              <input id="dr-seen-link" type="text" maxLength={500} value={f.seen_link} onChange={set("seen_link")} />
            </div>
          ) : null}
        </div>
        <div className="field field--check">
          <input id="dr-contact" type="checkbox" checked={contactOk} onChange={(e) => setContactOk(e.target.checked)} />
          <label htmlFor="dr-contact">{t("acct.dr.contactOk")}</label>
        </div>
        {!contactOk ? <p className="acct-hint">{t("acct.dr.contactOff")}</p> : null}
      </fieldset>

      <FormStatus error={error} />
      <button className="btn" type="submit" disabled={busy}>
        {busy ? t("acct.sending") : t("acct.dr.send")}
      </button>
    </form>
  );
}
