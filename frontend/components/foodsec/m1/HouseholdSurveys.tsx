"use client";

import { useEffect, useState } from "react";
import { useI18n } from "@/components/Providers";
import { PUBLIC_API_BASE } from "@/lib/api";
import { fmtDate, fmtInt } from "@/lib/format";
import { intlLocale } from "@/lib/i18n";
import { fill } from "@/lib/m1";

interface Val {
  value: number | null;
  lower: number | null;
  upper: number | null;
}
interface Unit {
  name: string;
  pcode: string;
  households: number;
  poor: Val | null;
  borderline: Val | null;
  rcsi: Val | null;
  small_sample: boolean;
}
interface Surveys {
  round: number | null;
  period_start?: string;
  period_end?: string;
  households?: number;
  units: Unit[];
  earlier_rounds: number;
}

/** Food consumption and reduced coping per surveyed area, latest FAO DIEM round. A table of areas, never a national
 * figure: the survey covers the areas FAO monitors. */
export function HouseholdSurveys({ iso3, name }: { iso3: string; name: string }) {
  const { t, locale } = useI18n();
  const [got, setGot] = useState<{ iso3: string; data?: Surveys } | null>(null);
  useEffect(() => {
    let live = true;
    fetch(`${PUBLIC_API_BASE}/api/v1/food-security/${encodeURIComponent(iso3)}/household-surveys`)
      .then((r) => (r.ok ? (r.json() as Promise<Surveys>) : Promise.reject(new Error(String(r.status)))))
      .then(
        (data) => live && setGot({ iso3, data }),
        () => live && setGot({ iso3 }),
      );
    return () => {
      live = false;
    };
  }, [iso3]);
  const cur = got?.iso3 === iso3 ? got : null;
  if (!cur) return <p className="small muted m1-anchor" id="m1-household-surveys">{t("m1.hs.loading")}</p>;
  const d = cur.data;
  if (!d) return <p className="small muted m1-anchor" id="m1-household-surveys">{t("m1.hs.failed")}</p>;
  if (!d.units.length || !d.period_start || !d.period_end) return (
    <div className="m1-groups m1-anchor" id="m1-household-surveys">
      <h3>{fill(t("m1.hs.noneTitle"), { country: name })}</h3>
      <p className="small m1-gap-note">{fill(t("m1.hs.none"), { country: name })}</p>
    </div>
  );
  const one = new Intl.NumberFormat(intlLocale(locale), { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const cell = (v: Val | null, unit = "") => (v?.value === null || v === null ? <span className="muted">{t("m1.hs.missing")}</span> : `${one.format(v.value)}${unit}`);
  const ci = (v: Val | null) => (v && v.lower !== null && v.upper !== null ? ` (${one.format(v.lower)}–${one.format(v.upper)})` : null);
  return (
    <div className="m1-groups m1-anchor" id="m1-household-surveys">
      <h3>{fill(t("m1.hs.title"), { country: name })}</h3>
      <p className="small muted">{t("m1.hs.rule")}</p>
      <p className="small">
        {fill(t("m1.hs.round"), {
          round: d.round ?? "",
          period: `${fmtDate(d.period_start, locale)} – ${fmtDate(d.period_end, locale)}`,
          n: fmtInt(d.households ?? 0, locale),
          u: d.units.length,
          e: d.earlier_rounds,
        })}
      </p>
      <div className="table-wrap" tabIndex={0} role="region" aria-label={fill(t("m1.hs.title"), { country: name })}>
        <table className="data-table m1-groups__table">
          <thead>
            <tr>
              <th scope="col">{t("m1.hs.area")}</th>
              <th scope="col" className="num">{t("m1.hs.poor")}</th>
              <th scope="col" className="num">{t("m1.hs.borderline")}</th>
              <th scope="col" className="num">{t("m1.hs.rcsi")}</th>
              <th scope="col" className="num">{t("m1.hs.hh")}</th>
            </tr>
          </thead>
          <tbody>
            {d.units.map((u) => (
              <tr key={u.pcode}>
                <th scope="row">{u.name}</th>
                <td className="num">{cell(u.poor, "%")}</td>
                <td className="num">{cell(u.borderline, "%")}</td>
                <td className="num">
                  {cell(u.rcsi)}
                  {ci(u.rcsi)}
                </td>
                <td className="num">
                  {fmtInt(u.households, locale)}
                  {u.small_sample ? <span className="m1-warn"> · {t("m1.hs.small")}</span> : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">
        {t("m1.hs.rcsiNote")} {t("m1.hs.source")}
      </p>
    </div>
  );
}
