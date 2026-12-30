"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { apiGet, apiRequest, type ApiResult } from "@/lib/api";
import { fmtDate, fmtDateTime, fmtInt, fmtNumber, na } from "@/lib/format";
import { statusLabel, type Locale, type Translator } from "@/lib/i18n";
import { roleAtLeast } from "@/lib/roles";
import type { DecisionQuestion, WatchAlert, WatchAlertsResponse, WatchEvaluateStats } from "@/lib/types";
import { useAuth, useI18n } from "../Providers";
import { StatusChip } from "../StatusChip";
import { EmptyState, ErrorState, LoadingState } from "../States";
import { HistoryTimeline } from "../HistoryTimeline";
import { OutcomeBox, RoleCallout, SignInCallout, type Outcome } from "../m5common";
import { ExperimentalBadge } from "./WatchRules";

const STATUSES = ["open", "escalated", "dismissed", "resolved", "retired", "all"] as const;
const REVIEW_STATUSES = ["open", "escalated", "dismissed", "resolved"] as const;
const LIMITS = [25, 50, 100, 200, 500] as const;
const DEFAULT_LIMIT = 25;
const EVIDENCE_SHOWN = 6;

export type RuleOption = { id: string; version: string; title: string; active: boolean };
export type CountryOption = { iso3: string; name: string };

type Loaded = { key: string; res: ApiResult<WatchAlertsResponse> };

/**
 * Analyst review queue for experimental watch-rule alerts (M7). Filters live in the URL. Alerts are internal
 * review prompts: the Hub never publishes them and no alert triggers a decision.
 */
export function AlertQueue({ rules, countries }: { rules: RuleOption[]; countries: CountryOption[] }) {
  const { locale, t } = useI18n();
  const { auth } = useAuth();
  const router = useRouter();
  const pathname = usePathname() ?? "/early-warning";
  const search = useSearchParams();
  const status = STATUSES.includes((search.get("status") ?? "") as (typeof STATUSES)[number]) ? (search.get("status") as string) : "open";
  const iso3 = (search.get("iso3") ?? "").toUpperCase();
  const ruleId = search.get("rule_id") ?? "";
  const lRaw = Number.parseInt(search.get("limit") ?? String(DEFAULT_LIMIT), 10);
  const limit = (LIMITS as readonly number[]).includes(lRaw) ? lRaw : DEFAULT_LIMIT;
  const token = auth?.token;
  const [tick, setTick] = useState(0);
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [questions, setQuestions] = useState<DecisionQuestion[]>([]);
  const key = `${token}|${status}|${iso3}|${ruleId}|${limit}|${tick}`;
  const isAnalyst = roleAtLeast(auth?.user.role, "analyst");

  useEffect(() => {
    if (!token || !isAnalyst) return;
    let cancelled = false;
    apiGet<WatchAlertsResponse>("/api/v1/watch/alerts", { status, iso3: iso3 || undefined, rule_id: ruleId || undefined, limit }, token).then((res) => {
      if (!cancelled) setLoaded({ key, res });
    });
    return () => {
      cancelled = true;
    };
  }, [token, isAnalyst, status, iso3, ruleId, limit, key]);

  useEffect(() => {
    if (!token || !isAnalyst) return;
    let cancelled = false;
    apiGet<DecisionQuestion[]>("/api/v1/questions", undefined, token).then((res) => {
      if (!cancelled && res.ok) setQuestions(res.data);
    });
    return () => {
      cancelled = true;
    };
  }, [token, isAnalyst]);

  if (!auth) return <SignInCallout next={pathname} body={t("ew.signin")} />;
  if (!isAnalyst) return <RoleCallout body={t("ew.roleNeeded")} />;

  const setFilter = (name: string, value: string) => {
    const p = new URLSearchParams(search.toString());
    if (value) p.set(name, value);
    else p.delete(name);
    const q = p.toString();
    router.replace(q ? `${pathname}?${q}` : pathname, { scroll: false });
  };
  const countryName = (c: string) => countries.find((x) => x.iso3 === c)?.name ?? c;
  const res = loaded?.res ?? null;
  const refreshing = loaded !== null && loaded.key !== key;

  return (
    <>
      <EvaluateBox token={auth.token} rules={rules} countries={countries} iso3={iso3} ruleId={ruleId} onDone={() => setTick((n) => n + 1)} />

      <section aria-labelledby="ew-queue-h">
        <h2 id="ew-queue-h">{t("ew.queue")}</h2>
        <div className="filters filters--plain" role="group" aria-label={t("ew.filters")}>
          <div className="field">
            <label htmlFor="ew-status">{t("common.status")}</label>
            <select id="ew-status" value={status} onChange={(e) => setFilter("status", e.target.value === "open" ? "" : e.target.value)}>
              {STATUSES.map((s) => (
                <option key={s} value={s}>
                  {s === "all" ? t("ew.allStatuses") : statusLabel(locale, s)}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="ew-iso3">{t("common.country")}</label>
            <select id="ew-iso3" value={iso3} onChange={(e) => setFilter("iso3", e.target.value)}>
              <option value="">{t("ew.allCountries")}</option>
              {countries.map((c) => (
                <option key={c.iso3} value={c.iso3}>
                  {c.name} ({c.iso3})
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="ew-rule">{t("ew.rule")}</label>
            <select id="ew-rule" value={ruleId} onChange={(e) => setFilter("rule_id", e.target.value)}>
              <option value="">{t("ew.allRules")}</option>
              {rules.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.id} · {r.title}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="ew-limit">{t("ew.limit")}</label>
            <select id="ew-limit" value={limit} onChange={(e) => setFilter("limit", e.target.value === String(DEFAULT_LIMIT) ? "" : e.target.value)}>
              {LIMITS.map((l) => (
                <option key={l} value={l}>
                  {l}
                </option>
              ))}
            </select>
          </div>
        </div>

        {!res ? (
          <LoadingState label={t("state.loading")} />
        ) : !res.ok ? (
          res.status === 401 ? (
            <SignInCallout next={pathname} body={t("ew.signin")} />
          ) : res.status === 403 ? (
            <RoleCallout body={res.message} />
          ) : (
            <ErrorState t={t} status={res.status} message={res.message} />
          )
        ) : (
          <div aria-busy={refreshing}>
            <CountsRow counts={res.data.counts} locale={locale} t={t} />
            <p className="small muted" role="status">
              {refreshing ? t("state.loading") : `${t("ew.shown")}: ${fmtInt(res.data.alerts.length, locale)}`}
              {res.data.alerts.length >= limit ? ` · ${t("ew.limitReached")}` : ""}
            </p>
            {res.data.alerts.length === 0 ? (
              <EmptyState>
                <p>{t("ew.none")}</p>
                <p className="small">{t("ew.noneHint")}</p>
              </EmptyState>
            ) : (
              <ol className="alert-list" aria-label={t("ew.queue")}>
                {res.data.alerts.map((a) => (
                  <li key={a.id}>
                    <AlertCard alert={a} token={auth.token} countryName={countryName(a.iso3)} questions={questions} />
                  </li>
                ))}
              </ol>
            )}
          </div>
        )}
      </section>
    </>
  );
}

function CountsRow({ counts, locale, t }: { counts: Record<string, number>; locale: Locale; t: Translator }) {
  const entries = ["open", "escalated", "dismissed", "resolved", "retired"].map((s) => [s, counts[s] ?? 0] as const);
  return (
    <div>
      <p className="small muted" style={{ marginBottom: "0.25rem" }}>
        {t("ew.countsAll")}
      </p>
      <ul className="chip-row" aria-label={t("ew.countsAll")}>
        {entries.map(([s, n]) => (
          <li key={s}>
            <StatusChip kind="alert" value={s} locale={locale} label={`${statusLabel(locale, s)}: ${fmtInt(n, locale)}`} />
          </li>
        ))}
      </ul>
    </div>
  );
}

/** A disclosure that builds its content the first time it is opened, so a long queue stays light to load and read. */
function LazyDetails({ summary, children }: { summary: string; children: React.ReactNode }) {
  const [opened, setOpened] = useState(false);
  return (
    <details
      className="disclosure"
      onToggle={(e) => {
        if (e.currentTarget.open) setOpened(true);
      }}
    >
      <summary>{summary}</summary>
      {opened ? children : null}
    </details>
  );
}

// ------------------------------------------------------------------ alert card
function AlertCard({ alert: initial, token, countryName, questions }: { alert: WatchAlert; token: string; countryName: string; questions: DecisionQuestion[] }) {
  const { locale, t } = useI18n();
  const [a, setA] = useState(initial);
  const [notice, setNotice] = useState<Outcome | null>(null);
  const hId = `alert-${a.id}`;
  const linked = a.linked_question_id ? questions.find((q) => q.id === a.linked_question_id) : null;

  return (
    <article className={`card alert alert--${a.severity}`} aria-labelledby={hId}>
      <header className="alert__head">
        <h3 id={hId} className="alert__title">
          <StatusChip kind="severity" value={a.severity} locale={locale} label={statusLabel(locale, a.severity)} prefix={t("ew.severity")} />{" "}
          <Link href={`/countries/${a.iso3}`}>{countryName}</Link>
          <span className="muted"> · {a.period_start === a.period_end ? fmtDate(a.period_start, locale) : `${fmtDate(a.period_start, locale)} – ${fmtDate(a.period_end, locale)}`}</span>
        </h3>
        <p className="chip-row">
          <code>{a.rule_id}</code>
          <span className="tag">v{a.rule_version}</span>
          <ExperimentalBadge t={t} status={a.rule_status} />
          <StatusChip kind="alert" value={a.status} locale={locale} prefix={t("ew.reviewState")} />
          <Link className="small" href={`/modules/${a.module_id}`}>
            {a.module_id}
          </Link>
        </p>
      </header>
      <p>{a.summary}</p>
      <AlertValues a={a} locale={locale} t={t} />
      <EvidenceLinks a={a} t={t} />
      <dl className="kv kv--compact">
        <div>
          <dt>{t("ew.triggerMode")}</dt>
          <dd>
            <code>{a.trigger_mode}</code> · {t("ew.automated")}: {a.automated_trigger_allowed ? t("ew.yes") : t("ew.no")}
          </dd>
        </div>
        <div>
          <dt>{t("ew.firstSeen")}</dt>
          <dd>
            {fmtDateTime(a.first_seen_at, locale)} · {t("ew.lastEvaluated")} {fmtDateTime(a.last_evaluated_at, locale)}
          </dd>
        </div>
        {a.review_note ? (
          <div>
            <dt>{t("ew.reviewNote")}</dt>
            <dd>{a.review_note}</dd>
          </div>
        ) : null}
        {a.linked_question_id ? (
          <div>
            <dt>{t("ew.linkedQuestion")}</dt>
            <dd>
              <Link href="/decisions">{linked ? linked.question : <code>{a.linked_question_id.slice(0, 8)}</code>}</Link>
            </dd>
          </div>
        ) : null}
      </dl>
      <LazyDetails summary={`${t("m5.history")} (${a.history.length})`}>
        <HistoryTimeline entries={a.history} t={t} locale={locale} />
      </LazyDetails>
      <OutcomeBox outcome={notice} />
      {a.status === "retired" ? (
        <p className="small muted">{t("ew.retiredNote")}</p>
      ) : (
        <ReviewForm
          alert={a}
          token={token}
          questions={questions}
          onDone={(next, outcome) => {
            if (next) setA(next);
            setNotice(outcome);
          }}
        />
      )}
    </article>
  );
}

function num(v: unknown): number | null {
  return typeof v === "number" && Number.isFinite(v) ? v : null;
}
function pct(v: unknown, locale: Locale): string {
  const n = num(v);
  return n === null ? na(locale) : `${fmtNumber(n, locale, 1)}%`;
}

function AlertValues({ a, locale, t }: { a: WatchAlert; locale: Locale; t: Translator }) {
  const v = a.values ?? {};
  if (a.rule_id === "W-PRICE-01" && v.kind === "commodity") {
    const markets = Array.isArray(v.markets) ? (v.markets as Record<string, unknown>[]) : [];
    return (
      <>
        <dl className="kv kv--compact">
          <div>
            <dt>{t("ew.marketsFlagged")}</dt>
            <dd>{fmtInt(num(v.markets_flagged), locale)}</dd>
          </div>
          <div>
            <dt>{t("ew.maxAnomaly")}</dt>
            <dd>{pct(v.max_anomaly_pct, locale)}</dd>
          </div>
          <div>
            <dt>{t("ew.countryMedian")}</dt>
            <dd>{pct(v.country_median_anomaly_pct, locale)}</dd>
          </div>
          <div>
            <dt>{t("ew.excessPts")}</dt>
            <dd>{num(v.excess_over_country_median_pts) === null ? na(locale) : `${fmtNumber(num(v.excess_over_country_median_pts), locale, 1)} ${t("ew.pts")}`}</dd>
          </div>
        </dl>
        {markets.length ? (
          <div className="table-wrap" tabIndex={0} role="group" aria-labelledby={`alert-${a.id}-tbl alert-${a.id}`}>
            <table className="data data--compact">
              <caption id={`alert-${a.id}-tbl`} className="visually-hidden">{t("ew.markets")}</caption>
              <thead>
                <tr>
                  <th scope="col">{t("common.market")}</th>
                  <th scope="col">{t("common.priceType")}</th>
                  <th scope="col" className="num">
                    {t("ew.latestPrice")}
                  </th>
                  <th scope="col" className="num">
                    {t("ew.baselineMean")}
                  </th>
                  <th scope="col" className="num">
                    {t("ew.baselineYears")}
                  </th>
                  <th scope="col" className="num">
                    {t("ew.anomaly")}
                  </th>
                </tr>
              </thead>
              <tbody>
                {markets.map((m, i) => (
                  <tr key={String(m.market_id ?? i)}>
                    <th scope="row">{String(m.market ?? m.market_id ?? na(locale))}</th>
                    <td>{String(m.price_type ?? na(locale))}</td>
                    <td className="num">
                      {fmtNumber(num(m.value), locale)} {String(m.unit ?? "")}
                    </td>
                    <td className="num">
                      {fmtNumber(num(m.baseline_mean), locale)} {String(m.unit ?? "")}
                    </td>
                    <td className="num">{fmtInt(num(m.baseline_years), locale)}</td>
                    <td className="num">{pct(m.anomaly_pct, locale)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </>
    );
  }
  if (a.rule_id === "W-PRICE-01" && v.kind === "broad") {
    return (
      <dl className="kv kv--compact">
        <div>
          <dt>{t("ew.countryMedian")}</dt>
          <dd>{pct(v.median_anomaly_pct, locale)}</dd>
        </div>
        <div>
          <dt>{t("ew.seriesCompared")}</dt>
          <dd>{fmtInt(num(v.series), locale)}</dd>
        </div>
      </dl>
    );
  }
  if (a.rule_id === "W-ASI-01") {
    const regions = Array.isArray(v.regions) ? (v.regions as { region: string; asi_pct: number | null }[]) : [];
    return (
      <>
        <p className="small">
          {t("ew.regionsFlagged")}: {fmtInt(num(v.regions_flagged), locale)} / {fmtInt(num(v.regions_reporting), locale)}
          {num(v.dekads) === null ? "" : ` · ${t("ew.dekadsHit")}: ${fmtInt(num(v.dekads), locale)}`}
        </p>
        {regions.length ? (
          <div className="table-wrap" tabIndex={0} role="group" aria-labelledby={`alert-${a.id}-tbl alert-${a.id}`}>
            <table className="data data--compact">
              <caption id={`alert-${a.id}-tbl`} className="visually-hidden">{t("ew.regions")}</caption>
              <thead>
                <tr>
                  <th scope="col">{t("climate.region")}</th>
                  <th scope="col" className="num">
                    {t("climate.asiPct")}
                  </th>
                </tr>
              </thead>
              <tbody>
                {regions.map((r) => (
                  <tr key={r.region}>
                    <th scope="row">{r.region}</th>
                    <td className="num">{pct(r.asi_pct, locale)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </>
    );
  }
  if (a.rule_id === "W-RAIN-01") {
    const units = Array.isArray(v.units_in_deficit) ? (v.units_in_deficit as string[]) : [];
    return (
      <dl className="kv kv--compact">
        <div>
          <dt>{t(num(v.dekads) === null ? "climate.weighted" : "ew.dekadsHit")}</dt>
          <dd>{num(v.dekads) === null ? pct(v.weighted_anomaly_pct, locale) : fmtInt(num(v.dekads), locale)}</dd>
        </div>
        <div>
          <dt>{t("climate.deficitShare")}</dt>
          <dd>{pct(v.area_share_deficit_pct, locale)}</dd>
        </div>
        <div>
          <dt>{t("climate.coverage")}</dt>
          <dd>{num(v.coverage) === null ? na(locale) : `${fmtNumber((num(v.coverage) as number) * 100, locale, 0)}%`}</dd>
        </div>
        {units.length ? (
          <div>
            <dt>{t("climate.unitsDeficit")}</dt>
            <dd>{units.join(", ")}</dd>
          </div>
        ) : null}
      </dl>
    );
  }
  if (a.rule_id === "W-TRADE-01") {
    return (
      <dl className="kv kv--compact">
        <div>
          <dt>{t("ew.importDependence")}</dt>
          <dd>{pct(v.import_dependence_pct, locale)}</dd>
        </div>
        <div>
          <dt>HHI</dt>
          <dd>{fmtNumber(num(v.hhi), locale, 3)}</dd>
        </div>
        {v.assumptions ? (
          <div>
            <dt>{t("ew.assumptions")}</dt>
            <dd>{Array.isArray(v.assumptions) ? (v.assumptions as unknown[]).map(String).join("; ") : JSON.stringify(v.assumptions)}</dd>
          </div>
        ) : null}
      </dl>
    );
  }
  // Unknown rule shape: show the raw values rather than guessing their meaning.
  return Object.keys(v).length ? (
    <dl className="kv kv--compact">
      {Object.entries(v).map(([k, x]) => (
        <div key={k}>
          <dt>
            <code>{k}</code>
          </dt>
          <dd>{typeof x === "object" ? JSON.stringify(x) : String(x)}</dd>
        </div>
      ))}
    </dl>
  ) : null;
}

function EvidenceLinks({ a, t }: { a: WatchAlert; t: Translator }) {
  const groups: [string, string[]][] = [
    [t("ew.evidenceObs"), a.evidence?.observation_ids ?? []],
    [t("ew.evidenceBaseline"), a.evidence?.baseline_observation_ids ?? []],
  ];
  const runs = a.evidence?.run_ids ?? [];
  if (!groups.some(([, ids]) => ids.length) && !runs.length) return <p className="small muted">{t("ew.noEvidence")}</p>;
  return (
    <div className="evidence-links">
      {groups.map(([label, ids]) =>
        ids.length ? (
          <div key={label}>
            <p className="small" style={{ marginBottom: "0.25rem" }}>
              <strong>{label}</strong> ({ids.length})
            </p>
            <ul className="id-list">
              {ids.slice(0, EVIDENCE_SHOWN).map((id) => (
                <li key={id}>
                  <Link href={`/evidence/${id}`}>
                    <span className="visually-hidden">{t("ew.openObservation")} </span>
                    <code>{id.slice(0, 8)}</code>
                  </Link>
                </li>
              ))}
            </ul>
            {ids.length > EVIDENCE_SHOWN ? (
              <LazyDetails summary={`${t("ew.moreEvidence")} (${ids.length - EVIDENCE_SHOWN})`}>
                <ul className="id-list">
                  {ids.slice(EVIDENCE_SHOWN).map((id) => (
                    <li key={id}>
                      <Link href={`/evidence/${id}`}>
                        <span className="visually-hidden">{t("ew.openObservation")} </span>
                        <code>{id.slice(0, 8)}</code>
                      </Link>
                    </li>
                  ))}
                </ul>
              </LazyDetails>
            ) : null}
          </div>
        ) : null,
      )}
      {runs.length ? (
        <p className="small">
          <strong>{t("ew.evidenceRuns")}</strong>: {runs.map((r) => <code key={r}>{r.slice(0, 8)} </code>)}
        </p>
      ) : null}
    </div>
  );
}

// ------------------------------------------------------------------ review form
function ReviewForm({
  alert: a,
  token,
  questions,
  onDone,
}: {
  alert: WatchAlert;
  token: string;
  questions: DecisionQuestion[];
  onDone: (next: WatchAlert | null, outcome: Outcome) => void;
}) {
  const { locale, t } = useI18n();
  const [status, setStatus] = useState<string>(a.status === "open" ? "escalated" : "open");
  const [note, setNote] = useState("");
  const [questionId, setQuestionId] = useState("");
  const [busy, setBusy] = useState(false);
  const base = `rv-${a.id}`;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (note.trim().length < 3) return;
    setBusy(true);
    const res = await apiRequest<WatchAlert>(`/api/v1/watch/alerts/${a.id}/review`, {
      method: "POST",
      token,
      body: { status, note: note.trim(), question_id: questionId || undefined },
    });
    setBusy(false);
    if (res.ok) {
      setNote("");
      setQuestionId("");
      setStatus(res.data.status === "open" ? "escalated" : "open");
      onDone(res.data, { ok: true, message: `${t("ew.reviewed")} ${statusLabel(locale, res.data.status)}` });
    } else {
      onDone(null, { ok: false, status: res.status, message: res.message });
    }
  };

  return (
    <LazyDetails summary={t("ew.review")}>
      <form className="form-grid" onSubmit={submit} aria-describedby={`${base}-hint`}>
        <p id={`${base}-hint`} className="small muted">
          {t("ew.reviewHint")}
        </p>
        <div className="field">
          <label htmlFor={`${base}-status`}>{t("reg.newStatus")}</label>
          <select id={`${base}-status`} value={status} onChange={(e) => setStatus(e.target.value)}>
            {REVIEW_STATUSES.map((s) => (
              <option key={s} value={s}>
                {statusLabel(locale, s)}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor={`${base}-note`}>
            {t("ew.note")} <span className="small muted">({t("ew.required")})</span>
          </label>
          <textarea id={`${base}-note`} required minLength={3} rows={3} value={note} onChange={(e) => setNote(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor={`${base}-q`}>{t("ew.linkQuestion")}</label>
          <select id={`${base}-q`} value={questionId} onChange={(e) => setQuestionId(e.target.value)}>
            <option value="">{t("ew.noQuestion")}</option>
            {questions.map((q) => (
              <option key={q.id} value={q.id}>
                {q.question.length > 90 ? `${q.question.slice(0, 90)}…` : q.question}
              </option>
            ))}
          </select>
        </div>
        <div>
          <button className="btn" type="submit" disabled={busy || note.trim().length < 3} aria-describedby={note.trim().length < 3 ? `${base}-need` : undefined}>
            {busy ? t("ew.saving") : t("ew.saveReview")}
          </button>
          {note.trim().length < 3 ? (
            <p id={`${base}-need`} className="small muted">
              <span aria-hidden="true">○ </span>
              {t("ew.noteNeeded")}
            </p>
          ) : null}
        </div>
      </form>
    </LazyDetails>
  );
}

// ------------------------------------------------------------------ evaluation
function EvaluateBox({
  token,
  rules,
  countries,
  iso3,
  ruleId,
  onDone,
}: {
  token: string;
  rules: RuleOption[];
  countries: CountryOption[];
  iso3: string;
  ruleId: string;
  onDone: () => void;
}) {
  const { locale, t } = useI18n();
  const active = rules.filter((r) => r.active);
  const [rule, setRule] = useState(active.some((r) => r.id === ruleId) ? ruleId : "");
  const [country, setCountry] = useState(iso3);
  const [busy, setBusy] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [stats, setStats] = useState<WatchEvaluateStats | null>(null);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(
    () => () => {
      if (timer.current) clearInterval(timer.current);
    },
    [],
  );

  const run = async () => {
    setBusy(true);
    setStats(null);
    setOutcome(null);
    setElapsed(0);
    const started = Date.now();
    timer.current = setInterval(() => setElapsed(Math.round((Date.now() - started) / 1000)), 1000);
    const res = await apiRequest<WatchEvaluateStats>("/api/v1/watch/evaluate", {
      method: "POST",
      token,
      body: { rule_ids: rule ? [rule] : undefined, countries: country ? [country] : undefined },
    });
    if (timer.current) clearInterval(timer.current);
    timer.current = null;
    setBusy(false);
    if (res.ok) {
      setStats(res.data);
      setOutcome({ ok: true, message: `${t("ew.evaluated")} (${fmtInt(Math.round((Date.now() - started) / 1000), locale)} s)` });
      onDone();
    } else {
      setOutcome({ ok: false, status: res.status, message: res.message });
    }
  };

  return (
    <section className="card" aria-labelledby="ew-eval-h">
      <h2 id="ew-eval-h" style={{ marginTop: 0 }}>
        {t("ew.evaluate")}
      </h2>
      <p className="small muted">{t("ew.evaluateIntro")}</p>
      <div className="filters filters--plain">
        <div className="field">
          <label htmlFor="ew-eval-rule">{t("ew.rule")}</label>
          <select id="ew-eval-rule" value={rule} onChange={(e) => setRule(e.target.value)} disabled={busy}>
            <option value="">{t("ew.allActiveRules")}</option>
            {active.map((r) => (
              <option key={r.id} value={r.id}>
                {r.id} · {r.title}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="ew-eval-country">{t("common.country")}</label>
          <select id="ew-eval-country" value={country} onChange={(e) => setCountry(e.target.value)} disabled={busy}>
            <option value="">{t("ew.allCountries")}</option>
            {countries.map((c) => (
              <option key={c.iso3} value={c.iso3}>
                {c.name} ({c.iso3})
              </option>
            ))}
          </select>
        </div>
        <button className="btn" type="button" onClick={run} disabled={busy}>
          {busy ? t("ew.evaluating") : t("ew.runEvaluate")}
        </button>
      </div>
      {busy ? (
        <div className="state state--loading">
          <span className="spinner" aria-hidden="true" />
          <span role="status">{t("ew.evaluatingLong")}</span>
          <span className="small muted" aria-hidden="true">
            {" "}
            {fmtInt(elapsed, locale)} s
          </span>
        </div>
      ) : null}
      <OutcomeBox outcome={outcome} />
      {stats ? (
        <dl className="kv kv--compact" aria-label={t("ew.stats")}>
          <div>
            <dt>{t("ew.rulesRun")}</dt>
            <dd>{stats.rules.join(", ")}</dd>
          </div>
          <div>
            <dt>{t("ew.countriesRun")}</dt>
            <dd>{fmtInt(stats.countries, locale)}</dd>
          </div>
          <div>
            <dt>{t("ew.candidates")}</dt>
            <dd>{fmtInt(stats.candidates, locale)}</dd>
          </div>
          <div>
            <dt>{t("ew.created")}</dt>
            <dd>{fmtInt(stats.created, locale)}</dd>
          </div>
          <div>
            <dt>{t("ew.updated")}</dt>
            <dd>{fmtInt(stats.updated, locale)}</dd>
          </div>
          <div>
            <dt>{t("ew.retired")}</dt>
            <dd>{fmtInt(stats.retired, locale)}</dd>
          </div>
        </dl>
      ) : null}
    </section>
  );
}
