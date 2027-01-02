"use client";

import { useI18n } from "@/components/Providers";
import { fmtCoverage, fmtCycle, fmtInt, fmtShare } from "@/lib/format";
import type { MessageKey } from "@/lib/i18n";
import type { FoodSecuritySummary } from "@/lib/types";
import { NowAndNext, spanOf, validityLine } from "./acuteText";
import { AcuteColumns } from "./CompareCharts";
import { FewsNet } from "./FewsNet";
import { PhaseChanges, PhaseHistory } from "./PhaseHistory";
import { SourceNotices, useSourceNotices } from "./SourceNotices";

const COLUMNS = 16;

/** Module 7: the published outlooks for one country. CH/IPC projections and FEWS NET's scenarios stand one after the other
 * and are never put together. The figures are those of Module 1's summary and FEWS NET answers. */
export function Outlooks({ iso3, name, summary: sm }: { iso3: string; name: string; summary: FoodSecuritySummary }) {
  const { locale, t } = useI18n();
  const [notices, updateNotice] = useSourceNotices(iso3, sm.notices);
  const ao = sm.acute_fi_situation.eligible ? sm.acute_fi_situation.outputs : null;
  const asOf = (ao?.as_of ?? new Date().toISOString()).slice(0, 10);
  const periods = sm.assessment_timeline.outputs?.periods ?? [];
  const projections = periods.filter((a) => a.situation === "projected").reverse();
  const line = validityLine(ao ?? null, locale, t);
  return (
    <>
      <h3 id="m7-projections">{t("m7.proj.title")}</h3>
      {ao ? (
        <>
          <NowAndNext current={ao.current} projected={ao.projected} asOf={asOf} />
          {line ? <p className={`small${ao.status === "valid" ? "" : " m1-warn"}`}>{line}</p> : null}
          <AcuteColumns periods={periods.slice(-COLUMNS)} title={`${t("m1.a.chart")} · ${name}`} />
        </>
      ) : (
        <p className="small">{t("fs.noAcute")}</p>
      )}
      {projections.length ? (
        <>
          <h4>{t("m7.proj.all")}</h4>
          <div className="table-wrap" tabIndex={0} role="region" aria-label={t("m7.proj.all")}>
            <table className="data data--compact" aria-label={t("m7.proj.all")}>
              <thead>
                <tr>
                  <th scope="col">{t("fs.period")}</th>
                  <th scope="col">{t("m1.a.status")}</th>
                  <th scope="col" className="num">{t("fs.phase3")}</th>
                  <th scope="col" className="num">{t("fs.shareAnalysed")}</th>
                  <th scope="col" className="num">{t("fs.analysed")}</th>
                  <th scope="col">{t("fs.cycle")}</th>
                </tr>
              </thead>
              <tbody>
                {projections.map((a, i) => (
                  <tr key={i}>
                    <th scope="row" className="nowrap">{spanOf(a, locale)}</th>
                    <td className="small">
                      {a.validity ? t(`m1.va.${a.validity}` as MessageKey) : null}
                      {a.coverage ? (
                        <div className={a.coverage === "full" ? "muted" : "m1-warn"}>
                          {t(`m1.co.${a.coverage}` as MessageKey)}
                          {a.analysed_share_of_national_pct !== undefined ? ` (${fmtCoverage(a.analysed_share_of_national_pct, locale)})` : ""}
                        </div>
                      ) : null}
                    </td>
                    <td className="num">{fmtInt(a.phase3plus, locale)}</td>
                    <td className="num">{fmtShare(a.share_phase3plus_pct, locale)}</td>
                    <td className="num">{fmtInt(a.population_analysed, locale)}</td>
                    <td className="small">{fmtCycle(a.analysis_cycle, locale)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <PhaseHistory periods={periods} name={name} only="projected" />
          <PhaseChanges periods={projections.slice().reverse()} />
        </>
      ) : ao ? (
        <p className="small muted">{t("m7.proj.none")}</p>
      ) : null}
      <SourceNotices notices={notices} kinds={["outlook"]} onChange={updateNotice} />
      <FewsNet iso3={iso3} name={name} />
    </>
  );
}
