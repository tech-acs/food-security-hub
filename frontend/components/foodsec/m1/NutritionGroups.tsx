"use client";

import { useEffect, useState } from "react";
import { useI18n } from "@/components/Providers";
import { PUBLIC_API_BASE } from "@/lib/api";
import { intlLocale, type MessageKey } from "@/lib/i18n";
import { fill } from "@/lib/m1";

interface GVal {
  value: number | null;
  lower: number | null;
  upper: number | null;
}
interface Group extends GVal {
  group: string;
  label: string;
}
interface Survey {
  measure: string;
  survey: string;
  year: number;
  time_period: string;
  total: GVal | null;
  dimensions: { dimension: string; groups: Group[] }[];
  later_surveys_with_fewer_breakdowns?: string[];
}
interface Modelled {
  measure: string;
  year: number;
  total: GVal | null;
  boys: GVal | null;
  girls: GVal | null;
}
interface NutritionGroupsData {
  surveys: Survey[];
  modelled_by_sex: Modelled[];
}

const cache = new Map<string, Promise<NutritionGroupsData>>();
const load = (iso3: string) => {
  let p = cache.get(iso3);
  if (!p) {
    p = fetch(`${PUBLIC_API_BASE}/api/v1/food-security/${encodeURIComponent(iso3)}/nutrition-groups`).then((r) =>
      r.ok ? (r.json() as Promise<NutritionGroupsData>) : Promise.reject(new Error(String(r.status))),
    );
    p.catch(() => cache.delete(iso3));
    cache.set(iso3, p);
  }
  return p;
};

const MEASURE_KEY: Record<string, MessageKey> = {
  stunting_prevalence: "m1.n.stunting",
  wasting_prevalence: "m1.n.wasting",
  overweight_prevalence: "m1.n.overweight",
  stunting_prevalence_modelled: "m1.n.stunting",
  overweight_prevalence_modelled: "m1.n.overweight",
};

/** Child nutrition by population group: the latest survey with breakdowns per measure, against that survey's
 * national total (JME). A table, since the groups come from one survey and carry intervals. */
export function NutritionGroups({ iso3, name }: { iso3: string; name: string }) {
  const { t, locale } = useI18n();
  const [got, setGot] = useState<{ iso3: string; data?: NutritionGroupsData; failed?: boolean } | null>(null);
  useEffect(() => {
    let live = true;
    load(iso3).then(
      (d) => live && setGot({ iso3, data: d }),
      () => live && setGot({ iso3, failed: true }),
    );
    return () => {
      live = false;
    };
  }, [iso3]);
  const cur = got?.iso3 === iso3 ? got : null;
  const data = cur?.data ?? null;
  const failed = !!cur?.failed;
  const one = new Intl.NumberFormat(intlLocale(locale), { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const pct = (v: number | null | undefined) => (v === null || v === undefined ? "–" : `${one.format(v)}%`);
  const ci = (g: GVal | null) => (g && g.lower !== null && g.upper !== null ? `${one.format(g.lower)}–${one.format(g.upper)}` : "–");
  if (failed) return <p className="small muted">{t("m1.ng.failed")}</p>;
  if (!data) return <p className="small muted">{t("m1.ng.loading")}</p>;
  if (!data.surveys.length && !data.modelled_by_sex.length) return <p className="small m1-gap-note">{fill(t("m1.ng.none"), { country: name })}</p>;
  return (
    <div className="m1-groups">
      <h3>{fill(t("m1.ng.title"), { country: name })}</h3>
      <p className="small muted">
        {t("m1.ng.rule")}
        {data.surveys.some((sv) => sv.dimensions.some((d) => d.dimension === "age")) ? ` ${t("m1.ng.ageNote")}` : null}
      </p>
      <div className="m1-groups__grid">
        {data.surveys.map((sv) => {
          const total = sv.total?.value ?? null;
          return (
            <div key={sv.measure} className="table-wrap">
              <table className="data-table m1-groups__table">
                <caption>
                  <strong>{t(MEASURE_KEY[sv.measure] ?? "m1.n.stunting")}</strong>
                  <br />
                  <span className="small muted">{fill(t("m1.ng.survey"), { survey: surveyName(sv.survey), year: sv.year })}</span>
                  {sv.later_surveys_with_fewer_breakdowns?.length ? (
                    <>
                      <br />
                      <span className="small muted">{fill(t("m1.ng.later"), { n: sv.later_surveys_with_fewer_breakdowns.length })}</span>
                    </>
                  ) : null}
                </caption>
                <thead>
                  <tr>
                    <th scope="col">{t("m1.ng.group")}</th>
                    <th scope="col" className="num">{t("m1.ng.value")}</th>
                    <th scope="col" className="num">{t("m1.ng.ci")}</th>
                  </tr>
                </thead>
                <tbody>
                  <tr className="m1-groups__total">
                    <th scope="row">{t("m1.ng.total")}</th>
                    <td className="num">{pct(total)}</td>
                    <td className="num">{ci(sv.total)}</td>
                  </tr>
                  {sv.dimensions.map((d) => (
                    <GroupRows key={d.dimension} dim={d.dimension} groups={d.groups} total={total} pct={pct} ci={ci} />
                  ))}
                </tbody>
              </table>
            </div>
          );
        })}
      </div>
      {data.modelled_by_sex.length ? (
        <p className="small">
          <strong>{t("m1.ng.modelled")}:</strong>{" "}
          {data.modelled_by_sex
            .map((m) => fill(t("m1.ng.modelledLine"), { measure: t(MEASURE_KEY[m.measure] ?? "m1.n.stunting"), year: m.year, boys: pct(m.boys?.value), girls: pct(m.girls?.value), all: pct(m.total?.value) }))
            .join(" · ")}
        </p>
      ) : null}
      <p className="small muted">{t("m1.ng.source")}</p>
    </div>
  );
}

/** The survey's name without the publisher citation JME appends ("… Survey 2018. Abuja Nigeria and …"). */
const surveyName = (s: string) => s.split(/\.\s/)[0].replace(/\s+/g, " ").trim();

function GroupRows({ dim, groups, total, pct, ci }: { dim: string; groups: Group[]; total: number | null; pct: (v: number | null) => string; ci: (g: GVal) => string }) {
  const { t } = useI18n();
  const max = Math.max(...groups.map((g) => g.value ?? 0), total ?? 0, 1);
  return (
    <>
      <tr className="m1-groups__dim">
        <th scope="rowgroup" colSpan={3}>
          {t(`m1.ng.dim.${dim}` as MessageKey)}
        </th>
      </tr>
      {groups.map((g) => (
        <tr key={g.group}>
          <th scope="row" className="m1-groups__label">
            {t(`m1.ng.g.${g.group}` as MessageKey)}
            <span className="m1-groups__bar" aria-hidden="true">
              <span style={{ width: `${(100 * (g.value ?? 0)) / max}%` }} />
            </span>
          </th>
          <td className="num">{pct(g.value)}</td>
          <td className="num">{ci(g)}</td>
        </tr>
      ))}
    </>
  );
}
