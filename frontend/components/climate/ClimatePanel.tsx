import Link from "next/link";
import { apiGet } from "@/lib/api";
import { fmtDate, fmtMonth, fmtNumber, na } from "@/lib/format";
import type { Locale, Translator } from "@/lib/i18n";
import type { ClimateSummary, Era5Summary, ObservationRow, ProfileIndicator, RainfallSummary } from "@/lib/types";
import { EvidencePanel } from "../EvidencePanel";
import { ErrorState } from "../States";
import { StatusChip, Tag } from "../StatusChip";
import { Admin1Map } from "./Admin1Map";
import { Era5Chart } from "./Era5Chart";
import { RainfallRunBox } from "./RainfallRunBox";
import { SeasonalOutlookSection } from "./SeasonalOutlook";

const RAIN = [
  ["rainfall_3m_anomaly_pct", "climate.r3m"],
  ["rainfall_1m_anomaly_pct", "climate.r1m"],
] as const;
// The current rainfall series; the CHIRPS v2 history (wfp-hdx-rainfall) was retired from this panel on 2026-12-16.
const RAIN_DATASET = "chirps-v3-admin1";
const ERA5_DATASET = "era5-land-admin1";
// Bars run 0–200 % of the series' long-term average; 100 = normal is marked.
const BAR_MAX = 200;

type ObsPage = { total: number; items: ObservationRow[] };

/**
 * M5 climate panel: latest rainfall anomaly summaries (CHIRPS v3 processed by the Hub), ERA5-Land temperature and
 * soil moisture (processed by the Hub) and FAO ASIS agricultural stress. The CHIRPS v2 history stays stored but is no longer shown here.
 * Unavailable summaries show the coverage checks and gaps verbatim instead of a number.
 */
export async function ClimatePanel({
  iso3,
  countryName,
  locale,
  t,
  headingLevel = 2,
  profile,
}: {
  iso3: string;
  countryName: string;
  locale: Locale;
  t: Translator;
  headingLevel?: 2 | 3;
  /** Country profile rows, when the caller has them: freshness and missing reasons per indicator. */
  profile?: ProfileIndicator[];
}) {
  const prof = new Map((profile ?? []).map((p) => [p.indicator_id, p]));
  const freshness = Object.fromEntries((profile ?? []).map((p) => [p.indicator_id, p.freshness]));
  const H = `h${headingLevel}` as "h2";
  const S = `h${headingLevel + 1}` as "h3";
  const hid = `climate-${iso3}`;
  const [res, rainObs, asiObs, era5Obs] = await Promise.all([
    apiGet<ClimateSummary>(`/api/v1/climate/${iso3}/summary`),
    apiGet<ObsPage>("/api/v1/observations", { iso3, indicator: "rainfall_3m_anomaly_pct", dataset_id: RAIN_DATASET, page_size: 1 }),
    apiGet<ObsPage>("/api/v1/observations", { iso3, indicator: "agricultural_stress_index", page_size: 1 }),
    apiGet<ObsPage>("/api/v1/observations", { iso3, indicator: "temperature_2m_anomaly_c", dataset_id: ERA5_DATASET, page_size: 1 }),
  ]);
  const era5Row = era5Obs.ok ? era5Obs.data.items[0] : undefined;
  const rainRow = rainObs.ok ? rainObs.data.items[0] : undefined;
  const asiRow = asiObs.ok ? asiObs.data.items[0] : undefined;

  return (
    <section className="card climate" aria-labelledby={hid}>
      <H id={hid} style={{ marginTop: 0 }}>
        {t("climate.title")} · {countryName}
      </H>
      <div className="callout callout--info" role="note">
        <span className="callout__icon" aria-hidden="true">
          ○
        </span>
        <p>{t("climate.interpretation")}</p>
      </div>
      {!res.ok ? (
        <ErrorState t={t} status={res.status} message={res.message} />
      ) : (
        <>
          <div className="climate__grid">
            {RAIN.map(([ind, label]) => (
              <RainfallCard key={ind} id={`${hid}-${ind}`} S={S} title={t(label)} r={res.data.rainfall[ind]} missingReason={prof.get(ind)?.missing_reason ?? null} locale={locale} t={t} />
            ))}
          </div>
          <EvidencePanel
            t={t}
            title={`${t("evidence.panel")} · ${t("climate.rainfall")}`}
            unit={rainRow?.unit ?? "% of long-term average"}
            period={
              res.data.rainfall.rainfall_3m_anomaly_pct?.dekad
                ? `${t("climate.dekad")} ${fmtDate(res.data.rainfall.rainfall_3m_anomaly_pct.dekad, locale)}`
                : t("common.none")
            }
            source={
              <>
                {seriesLabel(res.data.rainfall.rainfall_3m_anomaly_pct?.series, t)}
                {res.data.rainfall.rainfall_3m_anomaly_pct?.series ? (
                  <>
                    {" "}
                    · <code>{res.data.rainfall.rainfall_3m_anomaly_pct.series}</code>
                  </>
                ) : null}
              </>
            }
            method={locale === "fr" ? t("climate.methodRain") : res.data.rainfall.rainfall_3m_anomaly_pct?.method ?? t("climate.methodRain")}
            status={<RowStatus row={rainRow} fresh={freshness.rainfall_3m_anomaly_pct} locale={locale} t={t} />}
          />

          <Era5Section id={`${hid}-era5`} S={S} e={res.data.temperature_soil} locale={locale} t={t} />
          {res.data.temperature_soil?.available ? (
            <EvidencePanel
              t={t}
              title={`${t("evidence.panel")} · ${t("era5.title")}`}
              unit={`°C · m³/m³ · ${t("era5.smPctCol")}`}
              period={`${t("era5.month")} ${fmtMonth(res.data.temperature_soil.month, locale)}`}
              source={
                <>
                  ERA5-Land (Copernicus C3S / ECMWF) · <code>{ERA5_DATASET}</code>
                </>
              }
              method={t("era5.method")}
              status={<RowStatus row={era5Row} fresh={freshness.temperature_2m_anomaly_c} locale={locale} t={t} />}
            />
          ) : null}

          <SeasonalOutlookSection id={`${hid}-outlook`} S={S} o={res.data.seasonal_outlook} locale={locale} t={t} />
          <SeasonalOutlookSection id={`${hid}-outlook2`} S={S} o={res.data.second_outlook} second agreement={res.data.outlook_agreement} locale={locale} t={t} />

          <S id={`${hid}-map`}>{t("a1.title")}</S>
          <Admin1Map iso3={iso3} name={countryName} />

          <AsiTable id={`${hid}-asi`} S={S} data={res.data.agricultural_stress} locale={locale} t={t} />
          <EvidencePanel
            t={t}
            title={`${t("evidence.panel")} · ${t("climate.asi")}`}
            unit={asiRow?.unit ?? "% of cropland area"}
            period={res.data.agricultural_stress ? `${t("climate.dekad")} ${fmtDate(res.data.agricultural_stress.dekad, locale)}` : t("common.none")}
            source={
              <>
                FAO ASIS
                {asiRow ? (
                  <>
                    {" "}
                    · <code>{asiRow.dataset_id}</code>
                  </>
                ) : null}
              </>
            }
            method={t("climate.methodAsi")}
            status={<RowStatus row={asiRow} fresh={freshness.agricultural_stress_index} locale={locale} t={t} />}
          />
          <p className="small muted">{t("climate.sourceLine")}</p>
          {res.data.temperature_soil?.available ? <p className="small muted">{t("era5.attribution")}</p> : null}
        </>
      )}
      <details className="disclosure">
        <summary>{t("climate.runTitle")}</summary>
        <p className="small muted">{t("climate.runIntro")}</p>
        <RainfallRunBox iso3={iso3} countryName={countryName} />
      </details>
    </section>
  );
}

function seriesLabel(series: string | undefined, t: Translator) {
  if (series === "chirps-v3-admin1") return t("climate.series.v3");
  if (series === "wfp-hdx-rainfall") return t("climate.series.v2");
  return "CHIRPS";
}

function RowStatus({ row, fresh, locale, t }: { row?: ObservationRow; fresh?: string; locale: Locale; t: Translator }) {
  if (!row) return <StatusChip kind="availability" value="missing" locale={locale} prefix={t("common.availability")} />;
  return (
    <>
      <Tag>{row.evidence_type.replace(/_/g, " ")}</Tag>
      <StatusChip kind="validation" value={row.validation_status} locale={locale} prefix={t("common.validation")} />
      {fresh ? <StatusChip kind="freshness" value={fresh} locale={locale} prefix={t("common.freshness")} /> : null}
      {row.quality_flags.map((f) => (
        <Tag key={f} flag>
          {f}
        </Tag>
      ))}
    </>
  );
}

function band(v: number | null, o: RainfallSummary["outputs"]): "deficit" | "surplus" | "normal" | "none" {
  if (v === null) return "none";
  if (v < (o?.deficit_below_pct ?? 75)) return "deficit";
  if (v > (o?.surplus_above_pct ?? 125)) return "surplus";
  return "normal";
}

function RainfallCard({
  id,
  S,
  title,
  r,
  missingReason,
  locale,
  t,
}: {
  id: string;
  S: "h3";
  title: string;
  r?: RainfallSummary;
  missingReason: string | null;
  locale: Locale;
  t: Translator;
}) {
  const o = r?.outputs;
  return (
    <article className="climate__card" aria-labelledby={id}>
      <S id={id} style={{ marginTop: 0 }}>
        {title}
      </S>
      {!r ? (
        <p className="small muted">{t("common.notProvided")}</p>
      ) : !r.available ? (
        <div className="state state--empty">
          <span className="state__icon" aria-hidden="true">
            ○
          </span>
          <div>
            <p className="state__title">{t("climate.unavailable")}</p>
            {r.reason ? <p className="small">{r.reason}</p> : null}
            {missingReason ? (
              <p className="small">
                <strong>{t("common.missingReason")}:</strong> {missingReason}
              </p>
            ) : null}
            {r.checks?.length ? (
              <ul className="checklist small">
                {r.checks.map((c) => (
                  <li key={c.check}>
                    <StatusChip kind="check" value={c.passed ? "passed" : "failed"} locale={locale} label={c.check} /> {c.detail}
                  </li>
                ))}
              </ul>
            ) : null}
            {r.gaps?.length ? (
              <ul className="checklist small">
                {r.gaps.map((g, i) => (
                  <li key={i}>
                    <code>{g.requirement}</code>: {g.status}
                  </li>
                ))}
              </ul>
            ) : null}
          </div>
        </div>
      ) : (
        <>
          <p className="climate__headline">
            <span className="climate__big">{fmtNumber(o?.weighted_anomaly_pct, locale, 1)}%</span>{" "}
            <span className="small">{t("climate.ofNormal")}</span>
          </p>
          <p className="small muted">
            {t("climate.dekad")} {fmtDate(r.dekad, locale)}
            {r.baseline ? (
              <>
                {" "}
                · {t("climate.baseline")} {r.baseline.replace("-", "–")}
              </>
            ) : null}
            {o?.contains_prelim ? (
              <>
                {" "}
                · <Tag flag>{t("climate.prelim")}</Tag>
              </>
            ) : null}
          </p>
          <dl className="kv kv--compact">
            <div>
              <dt>{t("climate.deficitShare")}</dt>
              <dd>
                {fmtNumber(o?.area_share_deficit_pct, locale, 1)}% <span className="small muted">(&lt; {fmtNumber(o?.deficit_below_pct, locale)}%)</span>
              </dd>
            </div>
            <div>
              <dt>{t("climate.surplusShare")}</dt>
              <dd>
                {fmtNumber(o?.area_share_surplus_pct, locale, 1)}% <span className="small muted">(&gt; {fmtNumber(o?.surplus_above_pct, locale)}%)</span>
              </dd>
            </div>
            <div>
              <dt>{t("climate.coverage")}</dt>
              <dd>
                {o?.units ?? na(locale)} / {o?.units_expected ?? na(locale)} {t("climate.units")} · {o?.coverage !== undefined ? `${fmtNumber(o.coverage * 100, locale, 0)}%` : na(locale)}{" "}
                {t("climate.ofPixels")}
              </dd>
            </div>
            <div>
              <dt>{t("climate.unitsDeficit")}</dt>
              <dd>{o?.units_in_deficit?.length ? o.units_in_deficit.join(", ") : t("common.none")}</dd>
            </div>
          </dl>
          {r.units?.length ? <UnitBars id={`${id}-units`} card={id} r={r} locale={locale} t={t} /> : null}
          {o?.formula ? (
            <details className="disclosure">
              <summary>{t("climate.formula")}</summary>
              <p className="small">{o.formula}</p>
              {o.interpretation ? <p className="small">{o.interpretation}</p> : null}
            </details>
          ) : null}
        </>
      )}
    </article>
  );
}

function UnitBars({ id, card, r, locale, t }: { id: string; card: string; r: RainfallSummary; locale: Locale; t: Translator }) {
  const o = r.outputs;
  return (
    <div className="table-wrap" tabIndex={0} role="region" aria-labelledby={`${card} ${id}-cap`}>
      <table className="data data--compact unit-bars">
        <caption id={`${id}-cap`} className="small">
          {t("climate.perUnit")} <span className="muted">({t("climate.normalMark")})</span>
        </caption>
        <thead>
          <tr>
            <th scope="col">{t("climate.unit")}</th>
            <th scope="col" className="num">
              {t("climate.pctAvg")}
            </th>
            <th scope="col">{t("climate.band")}</th>
            <th scope="col" aria-hidden="true" className="unit-bars__barcol">
              <span className="unit-bars__scale">
                <span>0</span>
                <span style={{ left: "50%" }}>100</span>
                <span style={{ left: "100%" }}>200</span>
              </span>
            </th>
          </tr>
        </thead>
        <tbody>
          {r.units!.map((u) => {
            const b = band(u.value, o);
            const w = u.value === null ? 0 : Math.max(0, Math.min(u.value, BAR_MAX)) / BAR_MAX;
            return (
              <tr key={u.unit}>
                <th scope="row">
                  <code>{u.unit}</code>
                </th>
                <td className="num">
                  {fmtNumber(u.value, locale, 1)}
                  {u.prelim ? <span className="muted small"> ({t("climate.prelimShort")})</span> : null}
                </td>
                <td>
                  <span className={`band band--${b}`}>
                    <span aria-hidden="true">{b === "deficit" ? "▼ " : b === "surplus" ? "▲ " : b === "normal" ? "● " : "○ "}</span>
                    {t(`climate.band.${b}`)}
                  </span>
                </td>
                <td aria-hidden="true" className="unit-bars__barcol">
                  <span className="unit-bars__track">
                    <span className={`unit-bars__bar unit-bars__bar--${b}`} style={{ width: `${w * 100}%` }} />
                    <span className="unit-bars__normal" />
                  </span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

const signed = (v: number | null | undefined, locale: Locale, d = 1) =>
  v === null || v === undefined ? na(locale) : `${v > 0 ? "+" : v < 0 ? "−" : ""}${fmtNumber(Math.abs(v), locale, d)}`;

function UnitList({ units, of, t }: { units: string[]; of: number; t: Translator }) {
  if (!units.length) return <>{t("common.none")}</>;
  if (units.length > 10) {
    return (
      <details className="era5-list">
        <summary>
          <strong>
            {units.length} {t("era5.of")} {of}
          </strong>
        </summary>
        {units.join(", ")}
      </details>
    );
  }
  return (
    <>
      <strong>
        {units.length} {t("era5.of")} {of}
      </strong>
      : {units.join(", ")}
    </>
  );
}

function Era5Section({ id, S, e, locale, t }: { id: string; S: "h3"; e?: Era5Summary; locale: Locale; t: Translator }) {
  if (!e?.available || !e.national) {
    return (
      <div className="era5">
        <S id={id}>{t("era5.title")}</S>
        <div className="state state--empty">
          <span className="state__icon" aria-hidden="true">
            ○
          </span>
          <p>{t("era5.none")}</p>
        </div>
      </div>
    );
  }
  const n = e.national;
  const meta = (
    <p className="small muted">
      {t("era5.month")} {fmtMonth(e.month, locale)} · {t("climate.baseline")} {(e.baseline ?? "1991-2020").replace("-", "–")} · {n.units} / {n.units_expected}{" "}
      {t("climate.units")}
      {e.prelim ? (
        <>
          {" "}
          · <Tag flag>{t("climate.prelimShort")}</Tag> {t("era5.prelim")}
        </>
      ) : null}
    </p>
  );
  return (
    <div className="era5">
      <S id={id}>{t("era5.title")}</S>
      {meta}
      <div className="era5__tiles">
        <article className="climate__card" aria-labelledby={`${id}-t`}>
          <S id={`${id}-t`} style={{ marginTop: 0 }}>
            {t("era5.tAnom")}
          </S>
          <p className="climate__headline">
            <span className="climate__big">{signed(n.t2m_anom_c, locale)} °C</span> <span className="small">{t("era5.tAnomNote")}</span>
          </p>
          <dl className="kv kv--compact">
            <div>
              <dt>{t("era5.meanT")}</dt>
              <dd>{n.t2m_c === null ? na(locale) : `${fmtNumber(n.t2m_c, locale, 1)} °C`}</dd>
            </div>
            <div>
              <dt>{t("era5.warmer")}</dt>
              <dd>
                <UnitList units={n.units_warmer} of={n.units_t_assessed} t={t} />
              </dd>
            </div>
            <div>
              <dt>{t("era5.cooler")}</dt>
              <dd>
                <UnitList units={n.units_cooler} of={n.units_t_assessed} t={t} />
              </dd>
            </div>
          </dl>
        </article>
        <article className="climate__card" aria-labelledby={`${id}-sm`}>
          <S id={`${id}-sm`} style={{ marginTop: 0 }}>
            {t("era5.sm")}
          </S>
          {n.sm_pct === null ? (
            <p className="small">
              {n.sm_pct_units > 0 ? (
                <>
                  {t("era5.smTooFew")} ({n.sm_pct_units} {t("era5.of")} {n.sm_units}).
                </>
              ) : (
                t("era5.smNoNational")
              )}
            </p>
          ) : (
            <p className="climate__headline">
              <span className="climate__big">{fmtNumber(n.sm_pct, locale, 0)}%</span> <span className="small">{t("era5.smNote")}</span>
            </p>
          )}
          <dl className="kv kv--compact">
            <div>
              <dt>{t("era5.meanSm")}</dt>
              <dd>{n.sm_m3m3 === null ? na(locale) : `${fmtNumber(n.sm_m3m3, locale, 3)} m³/m³`}</dd>
            </div>
            <div>
              <dt>{t("era5.drier")}</dt>
              <dd>
                <UnitList units={n.units_drier} of={n.units_sm_assessed} t={t} />
              </dd>
            </div>
            <div>
              <dt>{t("era5.wetter")}</dt>
              <dd>
                <UnitList units={n.units_wetter} of={n.units_sm_assessed} t={t} />
              </dd>
            </div>
          </dl>
          {n.units_low_baseline ? (
            <p className="small muted">
              {n.units_low_baseline} {t("era5.lowBase")}
            </p>
          ) : null}
        </article>
      </div>
      <p className="small muted">{t("era5.usual")}</p>
      {e.series?.length ? (
        <div className="era5__charts">
          <Era5Chart kind="t" points={e.series} />
          <Era5Chart kind="sm" points={e.series} />
        </div>
      ) : null}
      {e.units?.length ? (
        <details className="disclosure">
          <summary>{t("era5.perUnit")}</summary>
          <div className="table-wrap" tabIndex={0} role="region" aria-labelledby={`${id}-units`}>
            <table className="data data--compact">
              <caption id={`${id}-units`} className="small">
                {t("era5.perUnit")} · {fmtMonth(e.month, locale)}
              </caption>
              <thead>
                <tr>
                  <th scope="col">{t("era5.unit")}</th>
                  <th scope="col" className="num">
                    {t("era5.t")}
                  </th>
                  <th scope="col" className="num">
                    {t("era5.tAnomCol")}
                  </th>
                  <th scope="col" className="num">
                    {t("era5.smCol")}
                  </th>
                  <th scope="col" className="num">
                    {t("era5.smPctCol")}
                  </th>
                  <th scope="col">{t("era5.flags")}</th>
                </tr>
              </thead>
              <tbody>
                {e.units.map((u) => (
                  <tr key={u.code}>
                    <th scope="row">{u.unit}</th>
                    <td className="num">{fmtNumber(u.t2m, locale, 1)}</td>
                    <td className="num">{signed(u.t2m_anom, locale)}</td>
                    <td className="num">{fmtNumber(u.sm, locale, 3)}</td>
                    <td className="num">{fmtNumber(u.sm_pct, locale, 0)}</td>
                    <td>
                      {u.prelim ? <Tag flag>{t("climate.prelimShort")}</Tag> : null} {u.low_baseline ? <Tag flag>{t("era5.flag.lowBase")}</Tag> : null}{" "}
                      {u.shared ? <Tag flag>{t("era5.flag.shared")}</Tag> : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      ) : null}
    </div>
  );
}

function AsiTable({ id, S, data, locale, t }: { id: string; S: "h3"; data: ClimateSummary["agricultural_stress"]; locale: Locale; t: Translator }) {
  return (
    <div>
      <S id={id}>{t("climate.asi")}</S>
      {!data ? (
        <div className="state state--empty">
          <span className="state__icon" aria-hidden="true">
            ○
          </span>
          <p>{t("climate.asiNone")}</p>
        </div>
      ) : (
        <>
          <p className="small muted">
            {t("climate.dekad")} {fmtDate(data.dekad, locale)} · {data.source} · {data.note}
          </p>
          <div className="table-wrap" tabIndex={0} role="region" aria-labelledby={id}>
            <table className="data data--compact" aria-labelledby={id}>
              <thead>
                <tr>
                  <th scope="col">{t("climate.region")}</th>
                  <th scope="col" className="num">
                    {t("climate.asiPct")}
                  </th>
                  <th scope="col">{t("climate.evidence")}</th>
                </tr>
              </thead>
              <tbody>
                {data.regions.map((r) => (
                  <tr key={r.observation_id}>
                    <th scope="row">{r.region}</th>
                    <td className="num">{r.asi_pct === null ? na(locale) : `${fmtNumber(r.asi_pct, locale, 1)}%`}</td>
                    <td>
                      <Link href={`/evidence/${r.observation_id}`}>
                        <span className="visually-hidden">{t("ew.openObservation")} </span>
                        <code>{r.observation_id.slice(0, 8)}</code>
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
