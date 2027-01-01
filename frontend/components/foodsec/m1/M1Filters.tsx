"use client";

import { CountryGroupOptions } from "@/components/CountryGroupOptions";
import { useI18n } from "@/components/Providers";
import type { GroupCategoryOption } from "@/lib/country-groups";
import type { MessageKey } from "@/lib/i18n";
import { isAcute, type M1Measure, type Situation } from "@/lib/m1";

/** The filter bar of Module 1 and of the comparison of Module 8. Ids are `${uid}-…`: the notes beneath the bar carry the
 * ids it is described by (gn, ln, pn). */
export function M1Filters({
  uid,
  pending,
  countries,
  groups,
  measures,
  years,
  value: v,
  onGo,
  onMeasure,
  onYear,
  onSituation,
  onPartial,
  level = false,
}: {
  uid: string;
  pending: boolean;
  countries: [string, string][];
  groups: GroupCategoryOption[] | null;
  measures: M1Measure[];
  years: number[];
  value: { country: string; group: string; measure: string; year: number | null; situation: Situation; partial: boolean };
  /** A new country or group is another page. */
  onGo: (next: { country: string } | { group: string }) => void;
  onMeasure: (id: string) => void;
  onYear: (year: number | null) => void;
  onSituation: (s: Situation) => void;
  onPartial: (on: boolean) => void;
  /** Offer the admin-1 view, a map of Module 1. */
  level?: boolean;
}) {
  const { t } = useI18n();
  return (
    <div className="filters m1-filters" role="search" aria-label={t("m1.f.label")} aria-busy={pending}>
      <div className="field">
        <label htmlFor={`${uid}-c`}>{t("m1.f.country")}</label>
        <select id={`${uid}-c`} value={v.country} onChange={(e) => onGo({ country: e.target.value })}>
          {countries.map(([c, n]) => (
            <option key={c} value={c}>
              {n}
            </option>
          ))}
        </select>
      </div>
      <div className="field">
        <label htmlFor={`${uid}-g`}>{t("m1.f.group")}</label>
        <select id={`${uid}-g`} value={v.group} onChange={(e) => onGo({ group: e.target.value })} disabled={!groups} aria-describedby={`${uid}-gn`}>
          {groups ? <CountryGroupOptions cats={groups} /> : <option value="africa">{t("grp.unavailable")}</option>}
        </select>
      </div>
      {level ? (
        <div className="field">
          <label htmlFor={`${uid}-l`}>{t("m1.f.level")}</label>
          <select
            id={`${uid}-l`}
            value="national"
            aria-describedby={`${uid}-ln`}
            onChange={(e) => {
              // the admin-1 view is the subnational map in section 4: the filter takes the reader there
              if (e.target.value === "admin1") document.getElementById("m1-subnational")?.scrollIntoView({ behavior: "smooth", block: "start" });
            }}
          >
            <option value="national">{t("m1.f.national")}</option>
            <option value="admin1">{t("m1.f.admin1")}</option>
          </select>
        </div>
      ) : null}
      <div className="field">
        <label htmlFor={`${uid}-m`}>{t("m1.f.indicator")}</label>
        <select id={`${uid}-m`} value={v.measure} onChange={(e) => onMeasure(e.target.value)}>
          {(["acute", "food_access", "nutrition", "diet_cost"] as const).map((d) => (
            <optgroup key={d} label={t(`m1.domain.${d}` as MessageKey)}>
              {measures
                .filter((x) => x.domain === d)
                .map((x) => (
                  <option key={x.id} value={x.id}>
                    {t(`m1.m.${x.id}` as MessageKey)}
                  </option>
                ))}
            </optgroup>
          ))}
        </select>
      </div>
      <div className="field">
        <label htmlFor={`${uid}-y`}>{t("m1.f.period")}</label>
        <select id={`${uid}-y`} value={v.year ?? ""} onChange={(e) => onYear(e.target.value ? Number(e.target.value) : null)}>
          <option value="">{t("m1.f.latest")}</option>
          {years.map((y) => (
            <option key={y} value={y}>
              {y}
            </option>
          ))}
        </select>
      </div>
      <fieldset className="field m1-seg-field" disabled={!isAcute(v.measure)}>
        <legend>{t("m1.f.type")}</legend>
        <div className="seg" role="group">
          {(["current", "projected"] as const).map((s) => (
            <button key={s} type="button" className="seg__btn" aria-pressed={v.situation === s} onClick={() => onSituation(s)} disabled={!isAcute(v.measure)}>
              {t(s === "current" ? "m1.f.current" : "m1.f.projected")}
            </button>
          ))}
        </div>
      </fieldset>
      <label className="m1-check small m1-filters__check">
        <input type="checkbox" checked={v.partial} onChange={(e) => onPartial(e.target.checked)} aria-describedby={`${uid}-pn`} /> {t("m1.f.partial")}
      </label>
    </div>
  );
}
