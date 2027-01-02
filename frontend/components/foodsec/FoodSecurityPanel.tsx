import Link from "next/link";
import { apiGet } from "@/lib/api";
import { fmtCoverage, fmtCycle, fmtDate, fmtInt, fmtNumber, na, fmtShare } from "@/lib/format";
import type { Locale, MessageKey, Translator } from "@/lib/i18n";
import { indicatorName } from "@/lib/indicators-fr";
import type { FoodSecuritySummary, FsAnalysis, FsCheck, FsPoint } from "@/lib/types";
import { ErrorState } from "../States";
import { StatusChip, Tag } from "../StatusChip";

const MEASURE: Record<string, { label?: MessageKey; construct: MessageKey }> = {
  acute_fi_phase3plus_share: { label: "fs.m.acute", construct: "fs.c.acute" },
  fies_moderate_severe_prevalence: { construct: "fs.c.fies" },
  fies_severe_prevalence: { construct: "fs.c.fiesSevere" },
  undernourishment_prevalence: { construct: "fs.c.pou" },
  healthy_diet_unaffordable_pct: { construct: "fs.c.diet" },
};
const DOMAIN: Record<string, MessageKey> = {
  nutrition: "fs.domain.nutrition",
  food_access: "fs.domain.food_access",
  diet_cost: "fs.domain.diet_cost",
};
const TIMELINE_SHOWN = 8;

/** A value with its unit; FAO "<2.5" values (flag below_threshold) read as "below 2.5", never as 2.5. */
function value(p: FsPoint | null | undefined, locale: Locale, t: Translator): string {
  if (!p || p.value === null) return na(locale);
  const below = p.flags.includes("below_threshold") ? `${t("fs.below")} ` : "";
  if (p.unit?.startsWith("%")) return `${below}${fmtNumber(p.value, locale, 1)}%`;
  if (p.unit?.startsWith("PPP$")) return `${below}${fmtNumber(p.value, locale, 2)} PPP$`;
  return `${below}${fmtNumber(p.value, locale, 1)}${p.unit ? ` ${p.unit}` : ""}`;
}

function period(a: FsAnalysis, locale: Locale) {
  return `${fmtDate(a.period_start, locale)} – ${fmtDate(a.period_end, locale)}`;
}

function Checks({ checks, gaps, t, locale }: { checks: FsCheck[]; gaps: { requirement: string; status: string }[]; t: Translator; locale: Locale }) {
  return (
    <div className="state state--empty" role="status">
      <span className="state__icon" aria-hidden="true">
        ○
      </span>
      <div>
        <p className="state__title">{t("fs.insufficient")}</p>
        <ul className="checklist small">
          {checks.map((c) => (
            <li key={c.check}>
              <StatusChip kind="check" value={c.passed ? "passed" : "failed"} locale={locale} label={c.check} /> {c.detail}
            </li>
          ))}
          {gaps.map((g, i) => (
            <li key={`g${i}`}>
              <code>{g.requirement}</code>: {g.status}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

/**
 * M1 food security and nutrition for one country: acute situation (CH/IPC), assessment timeline, nutrition and
 * diet profile, and the measures of food insecurity side by side. Computed by the API from accepted evidence;
 * every figure links to its observation.
 */
export async function FoodSecurityPanel({
  iso3,
  countryName,
  locale,
  t,
  headingLevel = 2,
}: {
  iso3: string;
  countryName: string;
  locale: Locale;
  t: Translator;
  headingLevel?: 2 | 3;
}) {
  const H = `h${headingLevel}` as "h2";
  const S = `h${headingLevel + 1}` as "h3";
  const hid = `fs-${iso3}`;
  const res = await apiGet<FoodSecuritySummary>(`/api/v1/food-security/${iso3}/summary`);
  return (
    <section className="card" aria-labelledby={hid}>
      <H id={hid} style={{ marginTop: 0 }}>
        {t("fs.title")} · {countryName}
      </H>
      {!res.ok ? (
        <ErrorState t={t} status={res.status} message={res.message} />
      ) : (
        <>
          <Acute id={`${hid}-acute`} S={S} d={res.data} locale={locale} t={t} />
          <Timeline id={`${hid}-tl`} S={S} d={res.data} locale={locale} t={t} />
          <Profile id={`${hid}-prof`} S={S} d={res.data} locale={locale} t={t} />
          <Comparison id={`${hid}-cmp`} S={S} d={res.data} locale={locale} t={t} />
          <p className="small muted">{t("fs.sourceLine")}</p>
        </>
      )}
    </section>
  );
}

type Part = { id: string; S: "h3"; d: FoodSecuritySummary; locale: Locale; t: Translator };

function Acute({ id, S, d, locale, t }: Part) {
  const r = d.acute_fi_situation;
  const o = r.outputs;
  return (
    <article aria-labelledby={id}>
      <S id={id}>{t("fs.acute")}</S>
      {!r.eligible || !o ? (
        <p className="small">{t("fs.noAcute")}</p>
      ) : (
        <>
          <div className="callout callout--info" role="note">
            <span className="callout__icon" aria-hidden="true">
              ○
            </span>
            <p className="small">{t("fs.acuteRule")}</p>
          </div>
          <div className="climate__grid">
            {[o.current, o.projected].map((a, i) =>
              a ? (
                <div key={i} className="climate__card">
                  <p className="small muted">
                    {i === 0 ? t("fs.current") : <Tag flag>{t("fs.projected")}</Tag>} · {period(a, locale)} · {a.classification_system}
                  </p>
                  {a.validity || a.coverage ? (
                    <p className="small">
                      {a.validity ? <Tag flag={a.validity !== "active" && a.validity !== "upcoming"}>{t(`m1.va.${a.validity}` as MessageKey)}</Tag> : null}{" "}
                      {a.coverage ? <Tag flag={a.coverage !== "full"}>{t(`m1.co.${a.coverage}` as MessageKey)}</Tag> : null}
                    </p>
                  ) : null}
                  <p className="climate__headline">
                    <span className="climate__big">{fmtInt(a.phase3plus, locale)}</span> <span className="small">{t("fs.phase3")}</span>
                  </p>
                  <dl className="kv kv--compact">
                    <div>
                      <dt>{t("fs.shareAnalysed")}</dt>
                      <dd>{fmtShare(a.share_phase3plus_pct, locale)}</dd>
                    </div>
                    <div>
                      <dt>{t("fs.analysed")}</dt>
                      <dd>
                        {fmtInt(a.population_analysed, locale)}
                        {a.analysed_share_of_national_pct !== undefined ? (
                          <span className="small muted">
                            {" "}
                            ({fmtCoverage(a.analysed_share_of_national_pct, locale)} {t("fs.ofNational")}
                            {(a.national_population_year ?? o.national_population_year) ? `, ${a.national_population_year ?? o.national_population_year}` : ""})
                          </span>
                        ) : null}
                      </dd>
                    </div>
                    <div>
                      <dt>{t("fs.cycle")}</dt>
                      <dd>{fmtCycle(a.analysis_cycle, locale) || na(locale)}</dd>
                    </div>
                  </dl>
                  {a.flags.map((f) => (
                    <Tag key={f} flag>
                      {f}
                    </Tag>
                  ))}
                </div>
              ) : (
                <p key={i} className="small muted">
                  {t("fs.noProjection")}
                </p>
              ),
            )}
          </div>
          {o.change_phase3plus !== null ? (
            <p className="small">
              {t("fs.change")}: {o.change_phase3plus > 0 ? "+" : ""}
              {fmtInt(o.change_phase3plus, locale)}
            </p>
          ) : null}
          {o.status === "none_valid" ? <p className="small">{t("fs.stale")}</p> : null}
          {o.later_partial_analyses.length ? (
            <p className="small muted">
              {t("fs.partialLater")}:{" "}
              {o.later_partial_analyses
                .map((a) => `${period(a, locale)} (${fmtShare(a.share_phase3plus_pct, locale)})`)
                .join("; ")}
            </p>
          ) : null}
        </>
      )}
    </article>
  );
}

function Timeline({ id, S, d, locale, t }: Part) {
  const r = d.assessment_timeline;
  const o = r.outputs;
  if (!r.eligible || !o) return null;
  const rows = [...o.periods].reverse();
  const table = (list: FsAnalysis[], cap: string) => (
    <div className="table-wrap" tabIndex={0} role="group" aria-labelledby={cap}>
      <table className="data data--compact">
        <caption id={cap} className="visually-hidden">
          {t("fs.timeline")}
        </caption>
        <thead>
          <tr>
            <th scope="col">{t("fs.period")}</th>
            <th scope="col">{t("fs.situation")}</th>
            <th scope="col" className="num">
              {t("fs.phase3")}
            </th>
            <th scope="col" className="num">
              {t("fs.shareAnalysed")}
            </th>
            <th scope="col">{t("fs.cycle")}</th>
          </tr>
        </thead>
        <tbody>
          {list.map((a) => (
            <tr key={`${a.situation}${a.period_start}${a.period_end}`}>
              <th scope="row">{period(a, locale)}</th>
              <td>
                {a.situation === "current" ? t("fs.current") : <Tag flag>{t("fs.projected")}</Tag>}
                {a.flags.includes("partial_area_coverage") ? (
                  <>
                    {" "}
                    <Tag flag>partial_area_coverage</Tag>
                  </>
                ) : null}
              </td>
              <td className="num">{fmtInt(a.phase3plus, locale)}</td>
              <td className="num">{fmtShare(a.share_phase3plus_pct, locale)}</td>
              <td>{fmtCycle(a.analysis_cycle, locale)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
  return (
    <article aria-labelledby={id}>
      <S id={id}>{t("fs.timeline")}</S>
      <p className="small muted">
        {o.systems.join(", ")} · {fmtDate(o.first, locale)} – {fmtDate(o.last, locale)}
        {o.years_without_current_analysis.length ? ` · ${t("fs.yearsWithout")}: ${o.years_without_current_analysis.join(", ")}` : ""}
      </p>
      {table(rows.slice(0, TIMELINE_SHOWN), `${id}-cap`)}
      {rows.length > TIMELINE_SHOWN ? (
        <details className="disclosure">
          <summary>
            {t("fs.allPeriods")} ({rows.length})
          </summary>
          {table(rows.slice(TIMELINE_SHOWN), `${id}-cap-all`)}
        </details>
      ) : null}
    </article>
  );
}

function Profile({ id, S, d, locale, t }: Part) {
  const r = d.nutrition_diet_profile;
  const rows = r.outputs?.rows ?? [];
  return (
    <article aria-labelledby={id}>
      <S id={id}>{t("fs.profile")}</S>
      <p className="small muted">{t("fs.profileRule")}</p>
      {!rows.some((x) => x.latest) ? (
        <Checks checks={r.checks} gaps={r.gaps} t={t} locale={locale} />
      ) : (
        <div className="table-wrap" tabIndex={0} role="region" aria-labelledby={`${id}-cap`}>
          <table className="data data--compact">
            <caption id={`${id}-cap`} className="visually-hidden">
              {t("fs.profile")}
            </caption>
            <thead>
              <tr>
                <th scope="col">{t("fs.indicator")}</th>
                <th scope="col" className="num">
                  {t("fs.latest")}
                </th>
                <th scope="col">{t("fs.period")}</th>
                <th scope="col" className="num">
                  {t("fs.earlier")}
                </th>
                <th scope="col">{t("fs.source")}</th>
              </tr>
            </thead>
            {Object.keys(DOMAIN).map((dom) => (
              <tbody key={dom}>
                <tr>
                  <th scope="colgroup" colSpan={5} className="small muted">
                    {t(DOMAIN[dom])}
                  </th>
                </tr>
                {rows
                  .filter((x) => x.domain === dom)
                  .map((x) => (
                    <tr key={x.indicator}>
                      <th scope="row">{indicatorName(locale, x.indicator, x.label)}</th>
                      <td className="num">
                        {x.latest ? <Link href={`/evidence/${x.latest.observation_id}`}>{value(x.latest, locale, t)}</Link> : na(locale)}
                        {x.latest?.uncertainty && typeof x.latest.uncertainty.lower_bound === "number" ? (
                          <span className="small muted">
                            {" "}
                            ({fmtNumber(x.latest.uncertainty.lower_bound, locale, 1)}–{fmtNumber(x.latest.uncertainty.upper_bound, locale, 1)})
                          </span>
                        ) : null}
                      </td>
                      <td>{x.latest?.period.replace("-", "–") ?? na(locale)}</td>
                      <td className="num">
                        {x.earlier ? (
                          <>
                            {value(x.earlier, locale, t)} <span className="small muted">({x.earlier.period.replace("-", "–")})</span>
                          </>
                        ) : (
                          na(locale)
                        )}
                      </td>
                      <td>{x.latest ? <code>{x.latest.dataset}</code> : na(locale)}</td>
                    </tr>
                  ))}
              </tbody>
            ))}
          </table>
        </div>
      )}
    </article>
  );
}

function Comparison({ id, S, d, locale, t }: Part) {
  const r = d.source_comparison;
  const o = r.outputs;
  if (!o) return null;
  return (
    <article aria-labelledby={id}>
      <S id={id}>{t("fs.comparison")}</S>
      <div className="callout callout--info" role="note">
        <span className="callout__icon" aria-hidden="true">
          ○
        </span>
        <p className="small">{t("fs.comparisonRule")}</p>
      </div>
      {!r.eligible ? (
        <Checks checks={r.checks} gaps={r.gaps} t={t} locale={locale} />
      ) : (
        <div className="table-wrap" tabIndex={0} role="region" aria-labelledby={`${id}-cap`}>
          <table className="data data--compact">
            <caption id={`${id}-cap`} className="visually-hidden">
              {t("fs.comparison")}
            </caption>
            <thead>
              <tr>
                <th scope="col">{t("fs.measure")}</th>
                {o.years.map((y) => (
                  <th key={y} scope="col" className="num">
                    {y}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {o.table.map((row) => {
                const m = MEASURE[row.measure];
                return (
                  <tr key={row.measure}>
                    <th scope="row">
                      {m?.label ? t(m.label) : indicatorName(locale, row.measure, row.label)}
                      <br />
                      <span className="small muted">{m ? t(m.construct) : row.construct}</span>
                    </th>
                    {o.years.map((y) => {
                      const c = row.cells[String(y)];
                      return (
                        <td key={y} className="num">
                          {c ? (
                            <Link href={`/evidence/${c.observation_id}`} title={c.period}>
                              {value(c, locale, t)}
                            </Link>
                          ) : (
                            <span className="muted">{na(locale)}</span>
                          )}
                        </td>
                      );
                    })}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </article>
  );
}
