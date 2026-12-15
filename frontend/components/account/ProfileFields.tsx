"use client";

import { useI18n } from "../Providers";
import { countryOptions } from "./countries";

export type ProfileValues = { organization: string; country: string; gender: string };
export const EMPTY_PROFILE: ProfileValues = { organization: "", country: "", gender: "" };
const GENDERS = [
  ["female", "acct.gender.female"],
  ["male", "acct.gender.male"],
  ["other", "acct.gender.other"],
  ["prefer_not_to_say", "acct.gender.prefer_not_to_say"],
] as const;

/** Optional profile fields shared by request access, invitation sign-up and the account page. */
export function ProfileFields({
  idPrefix,
  value,
  onChange,
}: {
  idPrefix: string;
  value: ProfileValues;
  onChange: (v: ProfileValues) => void;
}) {
  const { locale, t } = useI18n();
  const set = (k: keyof ProfileValues) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    onChange({ ...value, [k]: e.target.value });
  return (
    <>
      <div className="field">
        <label htmlFor={`${idPrefix}-org`}>{t("acct.organization")}</label>
        <input id={`${idPrefix}-org`} type="text" autoComplete="organization" maxLength={200} value={value.organization} onChange={set("organization")} />
      </div>
      <div className="acct-row">
        <div className="field">
          <label htmlFor={`${idPrefix}-country`}>{t("acct.country")}</label>
          <select id={`${idPrefix}-country`} value={value.country} onChange={set("country")} aria-describedby={`${idPrefix}-country-hint`}>
            <option value="">{t("acct.notStated")}</option>
            {countryOptions(locale).map((c) => (
              <option key={c.iso3} value={c.iso3}>
                {c.name}
              </option>
            ))}
          </select>
          <p id={`${idPrefix}-country-hint`} className="acct-hint">
            {t("acct.countryHint")}
          </p>
        </div>
        <div className="field">
          <label htmlFor={`${idPrefix}-gender`}>{t("acct.gender")}</label>
          <select id={`${idPrefix}-gender`} value={value.gender} onChange={set("gender")}>
            <option value="">{t("acct.notStated")}</option>
            {GENDERS.map(([g, key]) => (
              <option key={g} value={g}>
                {t(key)}
              </option>
            ))}
          </select>
        </div>
      </div>
      <p className="acct-hint">{t("acct.profileOptional")}</p>
    </>
  );
}

/** The profile as the API takes it: an empty string clears a field. */
export function profileBody(v: ProfileValues) {
  return { organization: v.organization.trim(), country: v.country, gender: v.gender };
}
