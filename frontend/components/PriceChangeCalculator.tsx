"use client";

import { useId, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { apiRequest } from "@/lib/api";
import type { ProductRun } from "@/lib/types";
import { fmtDateTime, fmtMonth, fmtNumber, fmtPercent, na } from "@/lib/format";
import { useAuth, useI18n } from "./Providers";
import { StatusChip, Tag } from "./StatusChip";
import { EvidencePanel } from "./EvidencePanel";

type Ranges = Record<string, { first: string; last: string }>;

function toMonth(iso: string): string {
  return iso.slice(0, 7);
}
function minusMonths(ym: string, n: number): string {
  const y = Number(ym.slice(0, 4));
  const m = Number(ym.slice(5, 7)) - 1 - n;
  const yy = y + Math.floor(m / 12);
  const mm = ((m % 12) + 12) % 12;
  return `${yy}-${String(mm + 1).padStart(2, "0")}`;
}

export function PriceChangeCalculator({
  iso3,
  marketId,
  commodityId,
  ranges,
  defaultPriceType,
}: {
  iso3: string;
  marketId: string;
  commodityId: string;
  ranges: Ranges;
  defaultPriceType: string;
}) {
  const { locale, t } = useI18n();
  const { auth } = useAuth();
  const search = useSearchParams();
  const router = useRouter();
  const priceTypes = Object.keys(ranges);
  const initial = ranges[defaultPriceType] ?? ranges[priceTypes[0]];
  // Selections made before signing in come back through the return URL (calc_* parameters).
  const month = (v: string | null) => (v && /^\d{4}-\d{2}$/.test(v) ? v : null);
  const kept = { pt: search.get("calc_pt"), cur: month(search.get("calc_cur")), ref: month(search.get("calc_ref")), rpt: search.get("calc_rpt") };
  const [ptype, setPtype] = useState(kept.pt && kept.pt in ranges ? kept.pt : defaultPriceType in ranges ? defaultPriceType : priceTypes[0]);
  const [current, setCurrent] = useState(kept.cur ?? (initial ? toMonth(initial.last) : ""));
  const [reference, setReference] = useState(kept.ref ?? (initial ? minusMonths(toMonth(initial.last), 12) : ""));
  const [refPtype, setRefPtype] = useState(kept.rpt && ["retail", "wholesale", ...priceTypes].includes(kept.rpt) ? kept.rpt : "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ status: number | null; message: string } | null>(null);
  const [run, setRun] = useState<ProductRun | null>(null);
  const resultId = useId();

  const range = ranges[ptype];

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!current || !reference) return;
    if (!auth) {
      // A calculation is saved as an analysis, which needs an analyst account: go to sign-in first and come back
      // to the same market, commodity and months instead of letting the API answer 401.
      const back = new URL(window.location.href);
      back.searchParams.set("calc_pt", ptype);
      back.searchParams.set("calc_cur", current);
      back.searchParams.set("calc_ref", reference);
      if (refPtype) back.searchParams.set("calc_rpt", refPtype);
      else back.searchParams.delete("calc_rpt");
      back.hash = "mpp-h";
      router.push(`/signin?next=${encodeURIComponent(back.pathname + back.search + back.hash)}`);
      return;
    }
    setBusy(true);
    setError(null);
    setRun(null);
    const res = await apiRequest<ProductRun>("/api/v1/products/price_change/run", {
      method: "POST",
      token: auth?.token,
      body: {
        iso3,
        market_id: marketId,
        commodity_id: commodityId,
        price_type: ptype,
        current_period: `${current}-01`,
        reference_period: `${reference}-01`,
        reference_price_type: refPtype || null,
      },
    });
    setBusy(false);
    if (res.ok) setRun(res.data);
    else setError({ status: res.status, message: res.message });
  }

  const eligible = !!run && run.eligibility.eligible && run.outputs !== null;
  const failed = run ? run.eligibility.checks.filter((c) => !c.passed) : [];

  return (
    <section className="card" aria-labelledby={`${resultId}-h`}>
      <h3 id={`${resultId}-h`}>{t("calc.title")}</h3>
      <p className="muted small">{t("calc.intro")}</p>
      {!auth ? (
        <p className="callout callout--info small" role="note">
          <span className="callout__icon" aria-hidden="true">
            ○
          </span>
          <span>{t("calc.signinFirst")}</span>
        </p>
      ) : null}
      <form className="filters" onSubmit={submit} style={{ boxShadow: "none" }}>
        <div className="field">
          <label htmlFor={`${resultId}-pt`}>{t("common.priceType")}</label>
          <select id={`${resultId}-pt`} value={ptype} onChange={(e) => setPtype(e.target.value)}>
            {priceTypes.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor={`${resultId}-cur`}>{t("calc.current")}</label>
          <input
            id={`${resultId}-cur`}
            type="month"
            required
            value={current}
            min={range ? toMonth(range.first) : undefined}
            max={range ? toMonth(range.last) : undefined}
            onChange={(e) => setCurrent(e.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor={`${resultId}-ref`}>{t("calc.reference")}</label>
          <input
            id={`${resultId}-ref`}
            type="month"
            required
            value={reference}
            min={range ? toMonth(range.first) : undefined}
            max={range ? toMonth(range.last) : undefined}
            onChange={(e) => setReference(e.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor={`${resultId}-rpt`}>{t("calc.refPriceType")}</label>
          <select id={`${resultId}-rpt`} value={refPtype} onChange={(e) => setRefPtype(e.target.value)}>
            <option value="">{t("calc.same")}</option>
            {["retail", "wholesale", ...priceTypes]
              .filter((p, i, arr) => arr.indexOf(p) === i)
              .map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
          </select>
        </div>
        <button className="btn" type="submit" disabled={busy}>
          {busy ? t("calc.running") : auth ? t("calc.run") : t("calc.signinToRun")}
        </button>
        {range ? (
          <p className="small muted" style={{ margin: 0, flexBasis: "100%" }}>
            {ptype}: {fmtMonth(range.first, locale)} – {fmtMonth(range.last, locale)}
          </p>
        ) : null}
      </form>

      <div aria-live="polite">
        {busy ? (
          <div className="state state--loading" role="status">
            <span className="spinner" aria-hidden="true" />
            {t("calc.running")}
          </div>
        ) : null}
        {error ? (
          <div className="state state--error" role="alert">
            <span className="state__icon" aria-hidden="true">
              ✕
            </span>
            <div>
              <p className="state__title">
                {t("state.error")}
                {error.status ? ` (HTTP ${error.status})` : ""}
              </p>
              {error.status === null ? <p>{t("state.apiDown")}</p> : null}
              {error.status === 401 || error.status === 403 ? (
                <p>
                  {t("calc.signinNeeded")} <a href="/signin">{t("auth.signIn")}</a>
                </p>
              ) : null}
              <p className="state__detail">{error.message}</p>
            </div>
          </div>
        ) : null}

        {run ? (
          <div className="with-panel" style={{ marginTop: "0.5rem" }}>
            <div>
              {eligible && run.outputs ? (
                <div className="callout callout--info">
                  <span className="callout__icon" aria-hidden="true">
                    ✓
                  </span>
                  <div>
                    <p className="callout__title">
                      {t("calc.result")} <StatusChip kind="eligibility" value="eligible" locale={locale} />
                    </p>
                    <p className="result-figure">{fmtPercent(run.outputs.percent_change, locale)}</p>
                    <p>
                      {fmtMonth(run.outputs.reference_period, locale)}: <strong>{fmtNumber(run.outputs.reference_value, locale, 2)} {run.outputs.unit}</strong>{" "}
                      → {fmtMonth(run.outputs.current_period, locale)}: <strong>{fmtNumber(run.outputs.current_value, locale, 2)} {run.outputs.unit}</strong>
                    </p>
                    <p>
                      {t("calc.formula")}: <code>{run.outputs.formula}</code>
                    </p>
                    <p className="small">
                      {t("calc.carried")}:{" "}
                      {run.outputs.carried_flags.length
                        ? run.outputs.carried_flags.map((f) => (
                            <Tag key={f} flag>
                              {f}
                            </Tag>
                          ))
                        : t("common.none")}
                    </p>
                  </div>
                </div>
              ) : (
                <div className="callout callout--critical" role="alert">
                  <span className="callout__icon" aria-hidden="true">
                    ✕
                  </span>
                  <div>
                    <p className="callout__title">
                      {t("calc.ineligible")} <StatusChip kind="eligibility" value="ineligible" locale={locale} />
                    </p>
                    <p className="small">
                      {t("calc.checks")} ({t("calc.failed")}):
                    </p>
                    <ul className="checklist">
                      {failed.map((c) => (
                        <li key={c.check}>
                          <StatusChip kind="check" value="failed" locale={locale} label={c.check} />
                          <span>{c.detail}</span>
                        </li>
                      ))}
                    </ul>
                    {run.eligibility.gaps.length ? (
                      <>
                        <p className="small">{t("calc.gaps")}:</p>
                        <ul className="checklist">
                          {run.eligibility.gaps.map((g, i) => (
                            <li key={i}>
                              <code>{g.requirement}</code>: {g.status}
                            </li>
                          ))}
                        </ul>
                      </>
                    ) : null}
                  </div>
                </div>
              )}
              <details className="disclosure">
                <summary>
                  {t("calc.checks")} ({run.eligibility.checks.length})
                </summary>
                <ul className="checklist">
                  {run.eligibility.checks.map((c) => (
                    <li key={c.check}>
                      <StatusChip kind="check" value={c.passed ? "passed" : "failed"} locale={locale} label={c.check} />
                      <span className="small">{c.detail}</span>
                    </li>
                  ))}
                </ul>
              </details>
            </div>
            <EvidencePanel
              t={t}
              unit={eligible ? (locale === "fr" ? "pour cent" : "percent") : na(locale)}
              period={`${reference} → ${current}`}
              source={
                run.inputs.length ? (
                  <ul style={{ margin: 0, paddingLeft: "1rem" }}>
                    {run.inputs.map((i) => (
                      <li key={i.observation_id}>
                        {i.role}: <a href={`/evidence/${i.observation_id}`}>{i.observation_id.slice(0, 10)}…</a>
                      </li>
                    ))}
                  </ul>
                ) : (
                  t("common.none")
                )
              }
              method={
                <>
                  {run.product_id} v{run.product_version} · {run.method}
                </>
              }
              status={
                <>
                  <StatusChip kind="run" value={run.status} locale={locale} />
                </>
              }
              extra={
                <p className="small muted" style={{ marginTop: "0.5rem" }}>
                  {t("calc.runId")}: <code>{run.id}</code> · {fmtDateTime(run.created_at, locale)}
                </p>
              }
            />
          </div>
        ) : null}
      </div>
    </section>
  );
}
