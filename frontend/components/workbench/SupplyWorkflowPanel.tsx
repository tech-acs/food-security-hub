"use client";

import Link from "next/link";
import { useState } from "react";
import { apiRequest } from "@/lib/api";
import type { GenericRun, ImportBillOutputs, SupplyBriefing } from "@/lib/types";
import { fmtInt, fmtNumber, na } from "@/lib/format";
import { useAuth, useI18n } from "../Providers";
import { StatusChip } from "../StatusChip";
import { Busy, EligibilityBlock, RunErrorBox, type RunError } from "./common";
import { PackAndBrief, type SessionRun } from "./PackAndBrief";

const COMMODITIES = ["wheat", "maize", "sorghum", "rice"] as const;

type Scenario = { name: string; price_change_pct: string; quantity_change_pct: string; fx_change_pct: string };

export function SupplyWorkflowPanel({
  recs,
  countryNames,
  initial,
}: {
  recs: { code: string; name: string; members: string[] }[];
  countryNames: Record<string, string>;
  initial?: { rec?: string; commodity?: string; year?: string };
}) {
  const { locale, t } = useI18n();
  const { auth } = useAuth();
  const token = auth?.token ?? null;
  const [rec, setRec] = useState(
    (initial?.rec && recs.some((r) => r.code === initial.rec) ? initial.rec : null) ?? recs.find((r) => r.code === "ECCAS")?.code ?? recs[0]?.code ?? "",
  );
  const [commodity, setCommodity] = useState<string>(
    initial?.commodity && (COMMODITIES as readonly string[]).includes(initial.commodity) ? initial.commodity : "wheat",
  );
  const [year, setYear] = useState(initial?.year && /^\d{4}$/.test(initial.year) ? initial.year : "2023");
  const [assumeZero, setAssumeZero] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState<RunError | null>(null);
  const [briefing, setBriefing] = useState<SupplyBriefing | null>(null);
  const [usedAssume, setUsedAssume] = useState(false);
  const [runs, setRuns] = useState<SessionRun[]>([]);
  const name = (iso: string) => countryNames[iso] ?? iso;

  const collect = (items: SessionRun[]) => setRuns((prev) => [...prev, ...items.filter((c) => !prev.some((p) => p.id === c.id))]);

  async function runWorkflow(e: React.FormEvent) {
    e.preventDefault();
    setBusy("workflow");
    setError(null);
    const res = await apiRequest<SupplyBriefing>("/api/v1/workflows/supply-import-risk", {
      method: "POST",
      token,
      timeoutMs: 180000,
      body: { rec, commodity, year: Number(year), assume_zero_exports_when_unreported: assumeZero },
    });
    setBusy("");
    if (!res.ok) return setError({ status: res.status, message: res.message });
    setBriefing(res.data);
    setUsedAssume(assumeZero);
    collect(res.data.product_run_ids.map((id) => ({ id, label: `${res.data.rec} · ${res.data.commodity} · ${res.data.year}` })));
  }

  const b = briefing;
  return (
    <section className="card" aria-labelledby="wb-m4">
      <h2 id="wb-m4" style={{ marginTop: 0 }}>
        {t("wb.m4.title")}
      </h2>
      <p className="muted small">{t("wb.m4.intro")}</p>
      <form className="filters" style={{ boxShadow: "none" }} onSubmit={runWorkflow}>
        <div className="field">
          <label htmlFor="m4-rec">{t("wb.rec")}</label>
          <select id="m4-rec" value={rec} onChange={(e) => setRec(e.target.value)}>
            {recs.map((r) => (
              <option key={r.code} value={r.code}>
                {r.code} · {r.name}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="m4-commodity">{t("common.commodity")}</label>
          <select id="m4-commodity" value={commodity} onChange={(e) => setCommodity(e.target.value)}>
            {COMMODITIES.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="m4-year">{t("wb.year")}</label>
          <input id="m4-year" type="number" min={2000} max={2030} required value={year} onChange={(e) => setYear(e.target.value)} />
        </div>
        <div className="field field--check">
          <input id="m4-zero" type="checkbox" checked={assumeZero} onChange={(e) => setAssumeZero(e.target.checked)} />
          <label htmlFor="m4-zero">{t("wb.assumeZero")}</label>
        </div>
        <button type="submit" className="btn" disabled={busy !== ""}>
          {t("wb.runSupply")}
        </button>
      </form>

      {busy === "workflow" ? <Busy label={t("wb.running")} /> : null}
      {error ? <RunErrorBox error={error} /> : null}

      {b ? (
        <div aria-live="polite">
          <h3>
            {b.rec} · {b.commodity} (HS {b.hs}) · {b.year}
          </h3>
          {usedAssume ? (
            <p className="callout callout--warning small" role="note">
              <span className="callout__icon" aria-hidden="true">
                !
              </span>
              <span>
                {t("brief.assumptions")}: {t("wb.assumeZero")}
              </span>
            </p>
          ) : null}
          <div className="table-wrap" tabIndex={0} role="region" aria-label={`${b.rec} ${b.commodity} ${b.year}`}>
            <table className="data">
              <thead>
                <tr>
                  <th scope="col">{t("common.country")}</th>
                  <th scope="col">{t("wb.reporting")}</th>
                  <th scope="col" className="num">
                    {t("wb.importsT")}
                  </th>
                  <th scope="col">{t("wb.dependence")}</th>
                  <th scope="col">{t("wb.hhi")}</th>
                  <th scope="col">{t("wb.topPartners")}</th>
                </tr>
              </thead>
              <tbody>
                {b.rows.map((r) => (
                  <tr key={r.iso3}>
                    <th scope="row">
                      <Link href={`/countries/${r.iso3}`}>{name(r.iso3)}</Link> <code className="muted">{r.iso3}</code>
                    </th>
                    <td>
                      <StatusChip
                        kind="reporting"
                        value={r.reporting_status}
                        locale={locale}
                        label={
                          r.reporting_status === "reported" ||
                          r.reporting_status === "no_record_at_retrieval" ||
                          r.reporting_status === "not_reported_to_comtrade" ||
                          r.reporting_status === "not_yet_acquired_by_hub"
                            ? t(`wb.rs.${r.reporting_status}` as "wb.rs.reported")
                            : r.reporting_status
                        }
                      />
                    </td>
                    <td className="num">{r.imports_t !== null ? fmtNumber(r.imports_t, locale, 0) : na(locale)}</td>
                    <td>
                      {r.dependence_status === "accepted" && r.import_dependence_pct !== null ? (
                        <strong>{fmtNumber(r.import_dependence_pct, locale, 1)} %</strong>
                      ) : (
                        <>
                          <StatusChip kind="eligibility" value="ineligible" locale={locale} />
                          {r.gaps.length ? (
                            <ul className="gap-list">
                              {r.gaps.map((g, i) => (
                                <li key={i}>
                                  {g.requirement}: {g.status}
                                </li>
                              ))}
                            </ul>
                          ) : null}
                        </>
                      )}
                      <div className="small muted">
                        <code>{r.dependence_run.slice(0, 8)}</code>
                      </div>
                    </td>
                    <td>
                      {r.concentration_status === "accepted" && r.hhi !== null ? (
                        <>
                          <strong>{fmtNumber(r.hhi, locale, 0)}</strong> · {r.band}
                        </>
                      ) : (
                        <StatusChip kind="eligibility" value="ineligible" locale={locale} />
                      )}
                      <div className="small muted">
                        <code>{r.concentration_run.slice(0, 8)}</code>
                      </div>
                    </td>
                    <td className="small">
                      {r.top_partners.length
                        ? r.top_partners.map((p) => (
                            <span key={p.partner_iso3} style={{ display: "block" }}>
                              {p.partner_name} {fmtNumber(p.share_pct, locale, 1)} %{" "}
                              <Link href={`/evidence/${p.observation_id}`} aria-label={`${t("evidence.panel")} ${p.partner_name}`}>
                                ⓘ
                              </Link>
                            </span>
                          ))
                        : na(locale)}
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr>
                  <th scope="row">{t("wb.regional")}</th>
                  <td>
                    {t("wb.membersReporting")}: <strong>{b.regional.members_reporting_imports}/{b.regional.members_total}</strong>
                  </td>
                  <td className="num">
                    {b.regional.imports_t_reporting_members !== null ? fmtNumber(b.regional.imports_t_reporting_members, locale, 0) : na(locale)}
                    <div className="small muted">{t("wb.sumReporting")}</div>
                  </td>
                  <td colSpan={3} className="reason">
                    <strong>{b.regional.note}</strong>
                  </td>
                </tr>
              </tfoot>
            </table>
          </div>
          <p className="small" style={{ marginTop: "0.5rem" }}>
            {t("wb.reportingGaps")}: {b.reporting_gaps.length ? b.reporting_gaps.map(name).join(", ") : t("common.none")} ·{" "}
            {t("wb.notAcquired")}: {b.not_yet_acquired.length ? b.not_yet_acquired.map(name).join(", ") : t("common.none")}
          </p>

          <ImportBill
            members={b.members}
            name={name}
            commodity={b.commodity}
            year={b.year}
            onRun={(id, label) => collect([{ id, label }])}
          />
        </div>
      ) : null}

      <PackAndBrief
        workflow="supply_import_risk"
        runs={runs}
        defaultTitle={`${b?.rec ?? rec}: ${b?.commodity ?? commodity} supply and import-risk briefing, ${b?.year ?? year}`}
        geography={{ rec: b?.rec ?? rec }}
        period={{ year: b?.year ?? Number(year) }}
        onClear={() => setRuns([])}
      />
      <p className="small muted">
        {fmtInt(runs.length, locale)} · {t("wb.sessionRuns")}
      </p>
    </section>
  );
}

function ImportBill({
  members,
  name,
  commodity,
  year,
  onRun,
}: {
  members: string[];
  name: (iso: string) => string;
  commodity: string;
  year: number;
  onRun: (id: string, label: string) => void;
}) {
  const { locale, t } = useI18n();
  const { auth } = useAuth();
  const [iso3, setIso3] = useState(members[0] ?? "");
  const [scenarios, setScenarios] = useState<Scenario[]>([{ name: "price +20%", price_change_pct: "20", quantity_change_pct: "0", fx_change_pct: "0" }]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<RunError | null>(null);
  const [result, setResult] = useState<GenericRun<ImportBillOutputs> | null>(null);
  const set = (i: number, p: Partial<Scenario>) => setScenarios((prev) => prev.map((s, j) => (j === i ? { ...s, ...p } : s)));

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const res = await apiRequest<GenericRun<ImportBillOutputs>>("/api/v1/products/import_bill_sensitivity/run", {
      method: "POST",
      token: auth?.token,
      body: {
        iso3,
        commodity,
        year,
        scenarios: scenarios.map((s) => ({
          name: s.name,
          price_change_pct: Number(s.price_change_pct) || 0,
          quantity_change_pct: Number(s.quantity_change_pct) || 0,
          fx_change_pct: Number(s.fx_change_pct) || 0,
        })),
      },
    });
    setBusy(false);
    if (!res.ok) return setError({ status: res.status, message: res.message });
    setResult(res.data);
    onRun(res.data.id, `import_bill_sensitivity · ${iso3} · ${commodity} · ${year}`);
  }

  return (
    <section className="scenario-box" aria-labelledby="ib-h">
      <h4 id="ib-h" style={{ marginTop: 0 }}>
        {t("wb.ib.title")}
      </h4>
      <p className="scenario-label">
        <span aria-hidden="true">⚙ </span>
        {t("wb.ib.label")}
      </p>
      <form onSubmit={submit}>
        <div className="filters" style={{ boxShadow: "none" }}>
          <div className="field">
            <label htmlFor="ib-country">{t("wb.ib.country")}</label>
            <select id="ib-country" value={iso3} onChange={(e) => setIso3(e.target.value)}>
              {members.map((m) => (
                <option key={m} value={m}>
                  {name(m)} ({m})
                </option>
              ))}
            </select>
          </div>
        </div>
        {scenarios.map((s, i) => (
          <fieldset key={i} className="filters" style={{ boxShadow: "none" }}>
            <legend className="visually-hidden">
              {t("wb.ib.scenario")} {i + 1}
            </legend>
            <div className="field field--grow">
              <label htmlFor={`ib-n${i}`}>{t("wb.ib.scenario")}</label>
              <input id={`ib-n${i}`} type="text" required value={s.name} onChange={(e) => set(i, { name: e.target.value })} />
            </div>
            <div className="field">
              <label htmlFor={`ib-p${i}`}>{t("wb.ib.price")}</label>
              <input id={`ib-p${i}`} type="number" min={-90} max={500} step="any" size={6} value={s.price_change_pct} onChange={(e) => set(i, { price_change_pct: e.target.value })} />
            </div>
            <div className="field">
              <label htmlFor={`ib-q${i}`}>{t("wb.ib.qty")}</label>
              <input id={`ib-q${i}`} type="number" min={-100} max={500} step="any" size={6} value={s.quantity_change_pct} onChange={(e) => set(i, { quantity_change_pct: e.target.value })} />
            </div>
            <div className="field">
              <label htmlFor={`ib-f${i}`}>{t("wb.ib.fx")}</label>
              <input id={`ib-f${i}`} type="number" min={-90} max={500} step="any" size={6} value={s.fx_change_pct} onChange={(e) => set(i, { fx_change_pct: e.target.value })} />
            </div>
            <button type="button" className="btn btn--secondary" disabled={scenarios.length <= 1} onClick={() => setScenarios((p) => p.filter((_, j) => j !== i))}>
              {t("wb.removeItem")}
            </button>
          </fieldset>
        ))}
        <p className="chip-row">
          <button
            type="button"
            className="btn btn--secondary"
            disabled={scenarios.length >= 3}
            onClick={() => setScenarios((p) => [...p, { name: `scenario ${p.length + 1}`, price_change_pct: "0", quantity_change_pct: "0", fx_change_pct: "0" }])}
          >
            + {t("wb.ib.addScenario")}
          </button>
          <button type="submit" className="btn" disabled={busy}>
            {t("wb.ib.run")}
          </button>
        </p>
      </form>
      {busy ? <Busy label={t("wb.running")} /> : null}
      {error ? <RunErrorBox error={error} /> : null}
      {result ? (
        <div>
          <p className="small">
            <code>{result.id}</code>
          </p>
          {result.outputs ? (
            <>
              <p className="scenario-label">{result.outputs.label}</p>
              <div className="table-wrap" tabIndex={0} role="region" aria-label={t("wb.ib.title")}>
                <table className="data" aria-label={t("wb.ib.title")}>
                  <thead>
                    <tr>
                      <th scope="col">{t("wb.ib.scenario")}</th>
                      <th scope="col">{t("brief.assumptions")}</th>
                      <th scope="col" className="num">{t("wb.importsT")}</th>
                      <th scope="col" className="num">{t("wb.ib.unitValue")}</th>
                      <th scope="col" className="num">{t("wb.ib.bill")}</th>
                      <th scope="col" className="num">{t("wb.ib.change")}</th>
                      <th scope="col" className="num">{t("wb.ib.billLcu")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.outputs.rows.map((r, i) => (
                      <tr key={i}>
                        <th scope="row">{r.scenario}</th>
                        <td className="small">
                          {Object.entries(r.assumptions).length
                            ? Object.entries(r.assumptions)
                                .map(([k, v]) => `${k}: ${v}`)
                                .join(" · ")
                            : na(locale)}
                        </td>
                        <td className="num">{fmtNumber(r.quantity_t, locale, 0)}</td>
                        <td className="num">{fmtNumber(r.unit_value_usd_per_t, locale, 2)}</td>
                        <td className="num">{fmtNumber(r.bill_usd, locale, 0)}</td>
                        <td className="num">{r.change_vs_baseline_usd !== undefined ? fmtNumber(r.change_vs_baseline_usd, locale, 0) : na(locale)}</td>
                        <td className="num">{r.bill_lcu !== null ? fmtNumber(r.bill_lcu, locale, 0) : na(locale)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="small">
                {t("calc.formula")}: <code>{result.outputs.formula}</code>
              </p>
            </>
          ) : (
            <p className="callout__title">{t("calc.ineligible")}</p>
          )}
          <EligibilityBlock e={result.eligibility} />
        </div>
      ) : null}
    </section>
  );
}
