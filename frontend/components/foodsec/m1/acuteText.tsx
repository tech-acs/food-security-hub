"use client";

import { useI18n } from "@/components/Providers";
import { StatusChip, Tag } from "@/components/StatusChip";
import { fmtCoverage, fmtDate, fmtInt, fmtMonth, fmtNumber, fmtShare } from "@/lib/format";
import type { Locale, MessageKey } from "@/lib/i18n";
import { ended, fill, inForce, periodDays, type M1Measure } from "@/lib/m1";
import type { FoodSecuritySummary, FsAnalysis } from "@/lib/types";

// How a CH/IPC assessment is worded wherever it is shown (Modules 1, 7 and 8): its period, type, validity and coverage.
type T = (k: MessageKey) => string;
type Situation = NonNullable<FoodSecuritySummary["acute_fi_situation"]["outputs"]>;

export const spanOf = (a: { period_start: string; period_end: string }, locale: Locale) => `${fmtMonth(a.period_start, locale)} – ${fmtMonth(a.period_end, locale)}`;

/** A value in its unit; FAO "<2.5" (flag below_threshold) reads "below 2.5". */
export const valueFormat =
  (measures: M1Measure[], locale: Locale, t: T) =>
  (id: string) =>
  (v: number, flags?: string[]): string => {
    const unit = measures.find((x) => x.id === id)?.unit ?? "%";
    const below = flags?.includes("below_threshold") ? `${t("fs.below")} ` : "";
    if (unit === "persons") return `${below}${fmtInt(v, locale)}`;
    if (id === "acute_fi_phase3plus_share") return `${below}${fmtShare(v, locale)}`;
    if (unit.startsWith("PPP$")) return `${below}${fmtNumber(v, locale, 2)} PPP$`;
    return `${below}${fmtNumber(v, locale, 1)}%`;
  };

/** The three attributes of an assessment, kept apart: what it is, whether its reference period applies today, and how much
 * of the country it covers. */
export function AssessmentAttrs({ a }: { a: FsAnalysis }) {
  const { locale, t } = useI18n();
  return (
    <>
      <Tag>{t(`m1.at.${a.assessment_type ?? (a.situation === "current" ? "current_analysis" : "projection")}` as MessageKey)}</Tag>{" "}
      {a.validity ? (
        <StatusChip kind="freshness" value={inForce(a.validity) ? "current" : ended(a.validity) ? "stale" : "unknown"} locale={locale} label={t(`m1.va.${a.validity}` as MessageKey)} />
      ) : null}{" "}
      {a.coverage ? (
        <Tag flag={a.coverage !== "full"}>
          {t(`m1.co.${a.coverage}` as MessageKey)}
          {a.analysed_share_of_national_pct !== undefined ? ` · ${fmtCoverage(a.analysed_share_of_national_pct, locale)}` : ""}
        </Tag>
      ) : null}
    </>
  );
}

/** Which assessment applies today, or that none does and what the latest ones said. Null for an API older than the validity
 * policy. */
export function validityLine(ao: Situation | null, locale: Locale, t: T): string | null {
  const span = (a: FsAnalysis) => spanOf(a, locale);
  if (!ao || !ao.status) return null; // an API older than the validity policy says nothing about validity
  const people = (a: FsAnalysis) => fmtInt(a.phase3plus, locale);
  if (ao.status === "valid" && ao.valid_now) {
    const v = ao.valid_now;
    return fill(t("m1.k.inForce"), { type: t(`m1.at.${v.assessment_type ?? "current_analysis"}` as MessageKey).toLowerCase(), period: span(v), people: people(v), share: fmtShare(v.share_phase3plus_pct, locale) });
  }
  const parts = [fill(t(ao.partial_now ? "m1.k.noValidUsual" : ao.current.coverage === "partial" ? "m1.k.noValidPart" : "m1.k.noValid"), { people: people(ao.current), period: span(ao.current) })];
  if (ao.projected) {
    parts.push(fill(t("m1.k.noValidProj"), { people: people(ao.projected), period: span(ao.projected) }));
    parts.push(t(ended(ao.projected.validity) ? "m1.k.bothEnded" : inForce(ao.projected.validity) ? "m1.k.projRunning" : "m1.k.projAhead"));
  } else parts.push(t("m1.k.oneEnded"));
  const pn = ao.partial_now;
  if (pn) parts.push(fill(t("m1.k.partNow"), { type: t(`m1.at.${pn.assessment_type ?? "projection"}` as MessageKey).toLowerCase(), period: span(pn), people: people(pn), analysed: fmtInt(pn.population_analysed, locale) }));
  return parts.join(" ");
}

/** The reference period's status in words: running until, starting on, or ended (how long ago). */
export function expiryOf(a: Pick<FsAnalysis, "period_start" | "period_end" | "situation" | "assessment_type">, asOf: string, locale: Locale, t: T): { cls: string; text: string } {
  const d = periodDays(a, asOf);
  const proj = (a.assessment_type ?? (a.situation === "current" ? "current_analysis" : "projection")) === "projection";
  if (d.toStart > 0) return { cls: "m1-exp--ahead", text: fill(t("m1.ex.starts"), { date: fmtDate(a.period_start, locale), n: fmtInt(d.toStart, locale) }) };
  if (d.toEnd >= 0) return { cls: "m1-exp--live", text: fill(t("m1.ex.until"), { date: fmtDate(a.period_end, locale), n: fmtInt(d.toEnd, locale) }) };
  return { cls: "m1-exp--ended", text: fill(t(proj ? "m1.ex.expired" : "m1.ex.ended"), { date: fmtDate(a.period_end, locale), n: fmtInt(-d.toEnd, locale) }) };
}

export function Expiry({ a, asOf }: { a: FsAnalysis; asOf: string }) {
  const { locale, t } = useI18n();
  const e = expiryOf(a, asOf, locale, t);
  return <span className={`m1-exp ${e.cls}`}>{e.text}</span>;
}

/** The latest current analysis and its projection, side by side. */
export function NowAndNext({ current, projected, asOf }: { current: FsAnalysis; projected: FsAnalysis | null; asOf: string }) {
  const { t } = useI18n();
  return (
    <div className="climate__grid">
      <AssessmentCard a={current} asOf={asOf} />
      {projected ? (
        <AssessmentCard a={projected} asOf={asOf} />
      ) : (
        <div className="climate__card">
          <p className="small">{t("fs.noProjection")}</p>
        </div>
      )}
    </div>
  );
}

function AssessmentCard({ a, asOf }: { a: FsAnalysis; asOf: string }) {
  const { locale, t } = useI18n();
  return (
    <div className="climate__card">
      <p className="small muted">
        {spanOf(a, locale)} · {a.classification_system}
      </p>
      <p className="small"><AssessmentAttrs a={a} /></p>
      <p className="small"><Expiry a={a} asOf={asOf} /></p>
      <p className="climate__headline">
        <span className="climate__big">{fmtInt(a.phase3plus, locale)}</span> <span className="small">{t("fs.phase3")}</span>
      </p>
      <p className="small">
        {a.share_phase3plus_pct !== null ? `${fmtShare(a.share_phase3plus_pct, locale)} ${t("fs.shareAnalysed")}` : null} · {t("fs.analysed")} {fmtInt(a.population_analysed, locale)}
        {a.analysed_share_of_national_pct !== undefined ? ` (${fmtCoverage(a.analysed_share_of_national_pct, locale)} ${t("fs.ofNational")})` : ""}
      </p>
    </div>
  );
}
