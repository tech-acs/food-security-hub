import Link from "next/link";
import { apiGet } from "@/lib/api";
import { fmtDate, fmtInt, fmtNumber, na } from "@/lib/format";
import { statusLabel, type Locale, type MessageKey, type Translator } from "@/lib/i18n";
import type { ObservationDetail, ObservationPage, ObservationRow, ProfileIndicator, UncertaintyInterval } from "@/lib/types";
import { EvidencePanel } from "../EvidencePanel";
import { StatusChip, Tag } from "../StatusChip";
import { SparsePointsChart, type SparseSeries } from "./SparsePointsChart";

/** Baseline groups per module. Survey and JME-modelled nutrition series share a card but never a line. */
type Group =
  | { kind: "nutrition"; key: MessageKey; survey: string; modelled?: string }
  | { kind: "survey"; key: MessageKey; id: string }
  | { kind: "annual"; key: MessageKey; id: string }
  | { kind: "counts"; key: MessageKey; ids: string[] };

export const BASELINE_GROUPS: Record<"M1" | "M6", Group[]> = {
  M1: [
    { kind: "nutrition", key: "base.stunting", survey: "stunting_prevalence", modelled: "stunting_prevalence_modelled" },
    { kind: "nutrition", key: "base.wasting", survey: "wasting_prevalence" },
    { kind: "nutrition", key: "base.overweight", survey: "overweight_prevalence", modelled: "overweight_prevalence_modelled" },
  ],
  M6: [
    { kind: "annual", key: "base.population", id: "population_total" },
    { kind: "survey", key: "base.poverty", id: "poverty_headcount" },
    { kind: "survey", key: "base.gini", id: "gini_index" },
    { kind: "counts", key: "base.displacement", ids: ["refugees_hosted", "asylum_seekers_hosted", "idps_unhcr", "stateless_persons"] },
  ],
};

const SURVEY_DETAILS = 12;

type Loaded = {
  rows: ObservationRow[];
  total: number;
  /** Detail of the latest point (and of survey points, for intervals), keyed by observation id. */
  details: Map<string, ObservationDetail>;
  error?: string;
};

async function load(iso3: string, indicator: string, detailCount: number): Promise<Loaded> {
  const list = await apiGet<ObservationPage>("/api/v1/observations", { iso3, indicator, page_size: 100 });
  if (!list.ok) return { rows: [], total: 0, details: new Map(), error: `${list.status ?? ""} ${list.message}`.trim() };
  const rows = list.data.items;
  const ids = rows.slice(0, Math.max(1, detailCount)).map((r) => r.id);
  const details = await Promise.all(ids.map((id) => apiGet<ObservationDetail>(`/api/v1/observations/${id}`)));
  const map = new Map<string, ObservationDetail>();
  details.forEach((d) => {
    if (d.ok) map.set(d.data.observation_id, d.data);
  });
  return { rows, total: list.data.total, details: map };
}

/** The published interval of an observation, from its detail or from its list row (which carries it too). */
function interval(d?: { uncertainty?: unknown } | null): UncertaintyInterval | null {
  const u = d?.uncertainty as UncertaintyInterval | null | undefined;
  return u && (typeof u.lower_bound === "number" || typeof u.upper_bound === "number") ? u : null;
}

function year(iso: string): number {
  return Number.parseInt(iso.slice(0, 4), 10);
}

function fmtVal(v: number | null, unit: string, locale: Locale): string {
  if (v === null) return na(locale);
  if (unit === "persons") return fmtInt(v, locale);
  return fmtNumber(v, locale, 1);
}

/** Baseline indicator cards for one country and module (M1 nutrition, M6 population, poverty and displacement). */
export async function BaselineIndicators({
  iso3,
  module,
  profile,
  locale,
  t,
  headingLevel = 2,
}: {
  iso3: string;
  module: "M1" | "M6";
  profile: ProfileIndicator[];
  locale: Locale;
  t: Translator;
  headingLevel?: 2 | 3;
}) {
  const groups = BASELINE_GROUPS[module];
  const prof = new Map(profile.map((p) => [p.indicator_id, p]));
  const H = `h${headingLevel}` as "h2";
  const hid = `base-${module}-${iso3}`;
  const ids = groups.flatMap((g) => (g.kind === "nutrition" ? [g.survey, ...(g.modelled ? [g.modelled] : [])] : g.kind === "counts" ? g.ids : [g.id]));
  const loaded = await Promise.all(
    ids.map((id) => {
      const p = prof.get(id);
      if (p && p.availability !== "available") return Promise.resolve({ rows: [], total: 0, details: new Map() } as Loaded);
      const surveyLike = id.endsWith("_prevalence") || id === "poverty_headcount" || id === "gini_index";
      return load(iso3, id, surveyLike ? SURVEY_DETAILS : 1);
    }),
  );
  const data = new Map(ids.map((id, i) => [id, loaded[i]]));

  return (
    <section aria-labelledby={hid} className="baseline">
      <H id={hid}>{module === "M1" ? t("base.titleM1") : t("base.titleM6")}</H>
      <p className="small muted">{t("base.intro")}</p>
      <div className="baseline__grid">
        {groups.map((g) => {
          const props = { g, prof, data, locale, t, iso3, S: (`h${headingLevel + 1}` as "h3") };
          if (g.kind === "nutrition") return <NutritionCard key={g.key} {...props} g={g} />;
          if (g.kind === "counts") return <CountsCard key={g.key} {...props} g={g} />;
          return <SingleCard key={g.key} {...props} g={g} />;
        })}
      </div>
    </section>
  );
}

type CardProps<G> = {
  g: G;
  prof: Map<string, ProfileIndicator>;
  data: Map<string, Loaded>;
  locale: Locale;
  t: Translator;
  iso3: string;
  S: "h3";
};

function MissingBlock({ p, d, locale, t }: { p?: ProfileIndicator; d?: Loaded; locale: Locale; t: Translator }) {
  return (
    <div className="state state--empty">
      <span className="state__icon" aria-hidden="true">
        ○
      </span>
      <div>
        <p className="chip-row">
          <StatusChip kind="availability" value={p?.availability ?? "missing"} locale={locale} prefix={t("common.availability")} />
        </p>
        <p className="small">
          <strong>{t("common.missingReason")}:</strong> {p?.missing_reason ?? d?.error ?? t("common.notProvided")}
        </p>
      </div>
    </div>
  );
}

function Panel({ id, p, d, locale, t, extraMethod }: { id: string; p?: ProfileIndicator; d: Loaded; locale: Locale; t: Translator; extraMethod?: string }) {
  const latest = d.rows[0];
  const det = latest ? d.details.get(latest.id) : undefined;
  return (
    <EvidencePanel
      t={t}
      title={`${t("evidence.panel")} · ${p?.indicator_name ?? id}`}
      unit={latest?.unit ?? na(locale)}
      period={
        p?.reference_period ? `${fmtDate(p.reference_period.start, locale)} – ${fmtDate(p.reference_period.end, locale)} (${fmtInt(p.observations, locale)} ${t("base.points")})` : na(locale)
      }
      source={
        <>
          {det?.source.dataset_name ?? latest?.dataset_id ?? na(locale)}
          {det?.source.original_provider ? <span className="small muted"> · {det.source.original_provider}</span> : null}
        </>
      }
      method={
        <>
          {det?.transformation ?? na(locale)}
          {extraMethod ? <span className="small muted"> · {extraMethod}</span> : null}
        </>
      }
      status={
        <>
          {latest ? <Tag>{statusLabel(locale, latest.evidence_type)}</Tag> : null}
          {p ? <StatusChip kind="freshness" value={p.freshness} locale={locale} prefix={t("common.freshness")} /> : null}
          {latest ? <StatusChip kind="validation" value={latest.validation_status} locale={locale} prefix={t("common.validation")} /> : null}
          {(det?.quality_flags ?? latest?.quality_flags ?? []).map((f) => (
            <Tag key={f} flag>
              {f}
            </Tag>
          ))}
        </>
      }
    />
  );
}

function IntervalText({ u, locale, t }: { u: UncertaintyInterval | null; locale: Locale; t: Translator }) {
  if (!u) return null;
  return (
    <span className="small muted">
      {" "}
      ({t("base.interval")} {fmtNumber(u.lower_bound, locale, 1)}–{fmtNumber(u.upper_bound, locale, 1)})
    </span>
  );
}

function NutritionCard({ g, prof, data, locale, t, iso3, S }: CardProps<Extract<Group, { kind: "nutrition" }>>) {
  const sp = prof.get(g.survey);
  const sd = data.get(g.survey)!;
  const mp = g.modelled ? prof.get(g.modelled) : undefined;
  const md = g.modelled ? data.get(g.modelled) : undefined;
  const sLatest = sd.rows[0];
  const sDet = sLatest ? sd.details.get(sLatest.id) : undefined;
  const mLatest = md?.rows[0];
  const mDet = mLatest ? md?.details.get(mLatest.id) : undefined;
  const id = `nut-${g.survey}-${iso3}`;
  const series: SparseSeries[] = [
    {
      key: "survey",
      label: t("base.survey"),
      shape: "filled",
      points: sd.rows.map((r) => ({ x: year(r.period_start), y: r.value, interval: interval(sd.details.get(r.id) ?? r), id: r.id })),
    },
  ];
  if (md && md.rows.length) {
    series.push({
      key: "modelled",
      label: t("base.modelled"),
      shape: "hollow",
      points: md.rows.map((r) => ({ x: year(r.period_start), y: r.value, interval: interval(md.details.get(r.id) ?? r), id: r.id })),
    });
  }
  const hasAny = sd.rows.length > 0 || (md?.rows.length ?? 0) > 0;

  return (
    <article className="card baseline__card" aria-labelledby={id}>
      <S id={id} style={{ marginTop: 0 }}>
        {t(g.key)}
      </S>
      <dl className="kv kv--compact">
        <div>
          <dt>
            <span aria-hidden="true">● </span>
            {t("base.surveyLatest")}
          </dt>
          <dd>
            {sLatest ? (
              <>
                <strong>
                  {fmtVal(sLatest.value, sLatest.unit, locale)} {sLatest.unit}
                </strong>{" "}
                · {year(sLatest.period_start)}
                <IntervalText u={interval(sDet ?? sLatest)} locale={locale} t={t} />
                {sDet?.source.original_provider ? <div className="small muted">{sDet.source.original_provider}</div> : null}
              </>
            ) : (
              <MissingBlock p={sp} d={sd} locale={locale} t={t} />
            )}
          </dd>
        </div>
        {g.modelled ? (
          <div>
            <dt>
              <span aria-hidden="true">◇ </span>
              {t("base.modelledLatest")}
            </dt>
            <dd>
              {mLatest ? (
                <>
                  <strong>
                    {fmtVal(mLatest.value, mLatest.unit, locale)} {mLatest.unit}
                  </strong>{" "}
                  · {year(mLatest.period_start)}
                  <IntervalText u={interval(mDet ?? mLatest)} locale={locale} t={t} />
                  <div className="small muted">{t("base.modelledNote")}</div>
                </>
              ) : (
                <MissingBlock p={mp} d={md} locale={locale} t={t} />
              )}
            </dd>
          </div>
        ) : (
          <div>
            <dt>{t("base.modelledLatest")}</dt>
            <dd className="small muted">{t("base.noModelled")}</dd>
          </div>
        )}
      </dl>
      {hasAny ? (
        <SparsePointsChart
          id={`${id}-chart`}
          title={`${t(g.key)} · ${t("base.chartTitle")}`}
          unit={sLatest?.unit ?? mLatest?.unit ?? ""}
          series={series}
          locale={locale}
          t={t}
        />
      ) : null}
      {sLatest ? <Panel id={g.survey} p={sp} d={sd} locale={locale} t={t} /> : null}
      {mLatest && g.modelled ? <Panel id={g.modelled} p={mp} d={md!} locale={locale} t={t} /> : null}
    </article>
  );
}

function SingleCard({ g, prof, data, locale, t, iso3, S }: CardProps<Extract<Group, { kind: "survey" | "annual" }>>) {
  const p = prof.get(g.id);
  const d = data.get(g.id)!;
  const latest = d.rows[0];
  const det = latest ? d.details.get(latest.id) : undefined;
  const id = `base-${g.id}-${iso3}`;
  const welfare = det?.quality_flags.find((f) => f.startsWith("welfare_"));
  const extra = g.kind === "survey" && det ? `${t("base.reportingLevel")}: ${det.geography.label}${welfare ? ` · ${t("base.welfare")}: ${welfare.replace("welfare_", "")}` : ""}` : undefined;
  return (
    <article className="card baseline__card" aria-labelledby={id}>
      <S id={id} style={{ marginTop: 0 }}>
        {t(g.key)}
      </S>
      {!latest ? (
        <MissingBlock p={p} d={d} locale={locale} t={t} />
      ) : (
        <>
          <p className="baseline__headline">
            <strong className="baseline__big">{fmtVal(latest.value, latest.unit, locale)}</strong> <span className="small">{latest.unit}</span>
            <span className="small muted"> · {g.kind === "annual" ? fmtDate(latest.period_start, locale) : year(latest.period_start)}</span>
            {latest.value === 0 ? (
              <>
                {" "}
                <Tag>{t("base.validZero")}</Tag>
              </>
            ) : null}
          </p>
          {extra ? <p className="small muted">{extra}</p> : null}
          {g.kind === "survey" ? (
            <SparsePointsChart
              id={`${id}-chart`}
              title={`${t(g.key)} · ${t("base.chartTitle")}`}
              unit={latest.unit}
              series={[{ key: "survey", label: t("base.survey"), shape: "filled", points: d.rows.map((r) => ({ x: year(r.period_start), y: r.value, interval: interval(r), id: r.id })) }]}
              locale={locale}
              t={t}
            />
          ) : (
            <details className="disclosure">
              <summary>
                {t("base.recent")} ({Math.min(d.rows.length, 10)})
              </summary>
              <RecentTable rows={d.rows.slice(0, 10)} locale={locale} t={t} />
            </details>
          )}
          <Panel id={g.id} p={p} d={d} locale={locale} t={t} extraMethod={extra} />
        </>
      )}
    </article>
  );
}

function CountsCard({ g, prof, data, locale, t, iso3, S }: CardProps<Extract<Group, { kind: "counts" }>>) {
  const id = `base-counts-${iso3}`;
  const first = g.ids.map((x) => data.get(x)!).find((d) => d.rows.length);
  const firstId = g.ids.find((x) => data.get(x)?.rows.length);
  return (
    <article className="card baseline__card" aria-labelledby={id}>
      <S id={id} style={{ marginTop: 0 }}>
        {t(g.key)}
      </S>
      <div className="table-wrap" tabIndex={0} role="region" aria-labelledby={id}>
        <table className="data data--compact" aria-labelledby={id}>
          <thead>
            <tr>
              <th scope="col">{t("common.indicator")}</th>
              <th scope="col" className="num">
                {t("common.value")}
              </th>
              <th scope="col">{t("common.period")}</th>
              <th scope="col">{t("common.status")}</th>
            </tr>
          </thead>
          <tbody>
            {g.ids.map((x) => {
              const p = prof.get(x);
              const d = data.get(x)!;
              const r = d.rows[0];
              return (
                <tr key={x}>
                  <th scope="row">{p?.indicator_name ?? x}</th>
                  <td className="num">
                    {r ? (
                      <>
                        {fmtVal(r.value, r.unit, locale)}
                        {r.value === 0 ? (
                          <>
                            {" "}
                            <Tag>{t("base.validZero")}</Tag>
                          </>
                        ) : null}
                      </>
                    ) : (
                      <span className="muted">{na(locale)}</span>
                    )}
                  </td>
                  <td>{r ? fmtDate(r.period_end, locale) : na(locale)}</td>
                  <td>
                    {r ? (
                      <span className="chip-row">
                        <StatusChip kind="freshness" value={p?.freshness ?? "unknown"} locale={locale} prefix={t("common.freshness")} />
                        <Link className="small" href={`/evidence/${r.id}`}>
                          <span className="visually-hidden">{t("ew.openObservation")} </span>
                          <code>{r.id.slice(0, 8)}</code>
                        </Link>
                      </span>
                    ) : (
                      <>
                        <StatusChip kind="availability" value={p?.availability ?? "missing"} locale={locale} prefix={t("common.availability")} />
                        <div className="small">{p?.missing_reason ?? d.error ?? t("common.notProvided")}</div>
                      </>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="small muted">{t("base.unhcrNote")}</p>
      {first && firstId ? <Panel id={firstId} p={prof.get(firstId)} d={first} locale={locale} t={t} /> : null}
    </article>
  );
}

function RecentTable({ rows, locale, t }: { rows: ObservationRow[]; locale: Locale; t: Translator }) {
  return (
    <div className="table-wrap" tabIndex={0} role="region" aria-label={t("base.recent")}>
      <table className="data data--compact" aria-label={t("base.recent")}>
        <thead>
          <tr>
            <th scope="col">{t("common.period")}</th>
            <th scope="col" className="num">
              {t("common.value")}
            </th>
            <th scope="col">{t("common.evidenceType")}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <th scope="row">
                <Link href={`/evidence/${r.id}`}>{fmtDate(r.period_start, locale)}</Link>
              </th>
              <td className="num">{fmtVal(r.value, r.unit, locale)}</td>
              <td>{statusLabel(locale, r.evidence_type)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
