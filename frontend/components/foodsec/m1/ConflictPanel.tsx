"use client";

import Link from "next/link";
import { useI18n } from "@/components/Providers";
import { Tag } from "@/components/StatusChip";
import { fmtInt, fmtMonth, fmtNumber } from "@/lib/format";
import type { MessageKey } from "@/lib/i18n";
import { fill } from "@/lib/m1";
import type { ConflictContext, ConflictViolenceType } from "@/lib/types";
import { TableTwin } from "./chartKit";
import { ConflictChart } from "./ConflictChart";

const VIOLENCE_TYPES: ConflictViolenceType[] = ["state_based", "non_state", "one_sided"];
const TOP_AREAS = 10;

/** Lethal organized violence recorded by UCDP for one country (services/conflict.py): context, never a measure of food
 * insecurity. Modules 1 and 6 draw the same block of the same answer. */
export function ConflictPanel({ cf, name, heading: H = "h3" }: { cf: ConflictContext | undefined; name: string; heading?: "h3" | "h4" }) {
  const { locale, t } = useI18n();
  const l12 = cf?.available ? cf.last12 : null;
  const p12 = cf?.available ? cf.prev12 : null;
  const span = (s: string, e: string) => `${fmtMonth(s, locale)} – ${fmtMonth(e, locale)}`;
  const share = (part: number, whole: number) => (whole ? `${fmtNumber((100 * part) / whole, locale, 0)}%` : "–");
  const areas = cf?.areas ?? [];
  return (
    <>
      <p className="small m1-cf-context">{t("m1.cf.context")}</p>
      {!cf?.available ? (
        <p className="small">{cf?.reloading ? t("m1.cf.reloading") : t("m1.cf.none")}</p>
      ) : (
        <>
          <p className="small muted">
            {l12
              ? // a calendar year is named as one: "January–December 2025: the latest year available"
                fill(t(l12.start.slice(5, 7) === "01" && l12.end.slice(5, 7) === "12" && l12.start.slice(0, 4) === l12.end.slice(0, 4) ? "m1.cf.latestYear" : "m1.cf.latest12"), { period: span(l12.start, l12.end) })
              : fmtMonth(cf.month!, locale)}{" "}
            · {t("m1.cf.release")} {cf.release}
            {l12?.months_candidate ? (
              <>
                {" "}
                · <Tag flag>{t("m1.cf.candidateShort")}</Tag> {fill(t("m1.cf.candidateNote"), { n: l12.months_candidate })}
              </>
            ) : null}
          </p>
          {l12 ? (
            <div className="stat-grid m1-tiles">
              <div className="stat m1-tile">
                <p className="stat__label">{t("m1.cf.deaths12")}</p>
                <p className="stat__value">{fmtInt(l12.deaths, locale)}</p>
                <p className="stat__meta">
                  {t("m1.cf.range")} {fmtInt(l12.deaths_low, locale)}–{fmtInt(l12.deaths_high, locale)}
                </p>
                {p12 ? (
                  // Context, not a food security measure: the change is shown by its sign, never called worse or better.
                  <p className="stat__meta">
                    <span aria-hidden="true">{l12.deaths > p12.deaths ? "▲" : l12.deaths < p12.deaths ? "▼" : "■"}</span>{" "}
                    <strong>
                      {cf.change_deaths_pct === null || cf.change_deaths_pct === undefined
                        ? `${l12.deaths - p12.deaths > 0 ? "+" : ""}${fmtInt(l12.deaths - p12.deaths, locale)}`
                        : `${cf.change_deaths_pct > 0 ? "+" : ""}${fmtNumber(cf.change_deaths_pct, locale, 0)}%`}
                    </strong>{" "}
                    {fill(t("m1.cf.vsPrev"), { v: fmtInt(p12.deaths, locale), p: span(p12.start, p12.end) })}
                  </p>
                ) : null}
              </div>
              <div className="stat m1-tile">
                <p className="stat__label">{t("m1.cf.events12")}</p>
                <p className="stat__value">{fmtInt(l12.events, locale)}</p>
                {p12 ? <p className="stat__meta">{fill(t("m1.cf.vsPrev"), { v: fmtInt(p12.events, locale), p: span(p12.start, p12.end) })}</p> : null}
              </div>
              <div className="stat m1-tile">
                <p className="stat__label">{t("m1.cf.civilians12")}</p>
                <p className="stat__value">{fmtInt(l12.deaths_civilians, locale)}</p>
                <p className="stat__meta">{fill(t("m1.cf.ofDeaths"), { v: share(l12.deaths_civilians, l12.deaths) })}</p>
              </div>
            </div>
          ) : (
            <p className="small">{t("m1.cf.noWindow")}</p>
          )}
          <div className="small-multiples">
            <ConflictChart points={cf.series ?? []} title={`${t("m1.cf.chart")} · ${name}`} />
            {l12 ? (
              <div className="m1-cf-tables">
                <H className="chart__title">{t("m1.cf.byType")}</H>
                <div className="table-wrap" tabIndex={0} role="region" aria-label={t("m1.cf.byType")}>
                  <table className="data data--compact" aria-label={t("m1.cf.byType")}>
                    <thead>
                      <tr>
                        <th scope="col">{t("m1.cf.type")}</th>
                        <th scope="col" className="num">{t("m1.cf.deathsCol")}</th>
                        <th scope="col" className="num">{t("m1.cf.shareCol")}</th>
                        <th scope="col" className="num">{t("m1.cf.eventsCol")}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {VIOLENCE_TYPES.map((k) => (
                        <tr key={k}>
                          <th scope="row">{t(`m1.cf.t.${k}` as MessageKey)}</th>
                          <td className="num">{fmtInt(l12.by_type[k]?.deaths ?? 0, locale)}</td>
                          <td className="num">{share(l12.by_type[k]?.deaths ?? 0, l12.deaths)}</td>
                          <td className="num">{fmtInt(l12.by_type[k]?.events ?? 0, locale)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <H className="chart__title">{t("m1.cf.areas")}</H>
                {areas.length ? (
                  <>
                    <AreaTable areas={areas.slice(0, TOP_AREAS)} label={t("m1.cf.areas")} />
                    {areas.length > TOP_AREAS ? (
                      <TableTwin summary={fill(t("m1.cf.allAreas"), { n: areas.length })}>
                        <AreaTable areas={areas} label={fill(t("m1.cf.allAreas"), { n: areas.length })} />
                      </TableTwin>
                    ) : null}
                  </>
                ) : (
                  <p className="small muted">{t("m1.cf.noAreas")}</p>
                )}
                <p className="small muted">
                  {t("m1.cf.areasNote")}
                  {cf.areas_complete === true ? "" : ` ${t("m1.cf.areasLower")}`}
                  {l12.events_country_level ? ` ${fill(t("m1.cf.countryLevel"), { n: fmtInt(l12.events_country_level, locale) })}` : ""}
                </p>
              </div>
            ) : null}
          </div>
          <p className="small muted">
            {t("m1.cf.zero")} {cf.excluded_no_country_area ? `${t("m1.cf.excluded")} ${Object.entries(cf.excluded_no_country_area).map(([a, k]) => `${a}: ${fmtInt(k, locale)}`).join(" · ")}.` : t("m1.cf.excludedRule")}
          </p>
          <p className="small muted">
            {t("m1.cf.source")} {cf.citation} {t("m1.cf.licence")}
            {cf.observation_ids?.length ? (
              <>
                {" "}
                ({t("m1.i.evidence")}:{" "}
                {cf.observation_ids.slice(0, 2).map((id, j) => (
                  <span key={id}>
                    {j ? ", " : null}
                    <Link href={`/evidence/${id}`} aria-label={`${t("m1.i.evidence")} ${j + 1}`}>
                      {j + 1}
                    </Link>
                  </span>
                ))}
                )
              </>
            ) : null}
          </p>
        </>
      )}
    </>
  );
}

function AreaTable({ areas, label }: { areas: NonNullable<ConflictContext["areas"]>; label: string }) {
  const { locale, t } = useI18n();
  return (
    <div className="table-wrap" tabIndex={0} role="region" aria-label={label}>
      <table className="data data--compact" aria-label={label}>
        <thead>
          <tr>
            <th scope="col">{t("era5.unit")}</th>
            <th scope="col" className="num">{t("m1.cf.deathsCol")}</th>
            <th scope="col" className="num">{t("m1.cf.eventsCol")}</th>
          </tr>
        </thead>
        <tbody>
          {areas.map((a) => (
            <tr key={a.code}>
              <th scope="row">{a.name}</th>
              <td className="num">{fmtInt(a.deaths, locale)}</td>
              <td className="num">{fmtInt(a.events, locale)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
