import { placeName, type Locale, type MessageKey, type Translator } from "@/lib/i18n";
import { fmtDate, fmtDateTime, fmtInt } from "@/lib/format";
import type { FamilyConnection, ProductReadiness, SourceFamily } from "@/lib/types";
import { StatusChip } from "@/components/StatusChip";

/**
 * Product readiness as four ordered steps. Each step is shown as reached or not reached, with the evidence behind
 * it, so "method implemented" can never be read as "result available" or "reviewed".
 */
export function ReadinessSteps({ r, locale, t }: { r: ProductReadiness; locale: Locale; t: Translator }) {
  const inputsOk = r.countries_with_inputs.length > 0;
  const ev = r.evaluation;
  // Countries that meet a resource input only with a market wage: wage terms of trade, not household affordability
  const wageOnly = Object.values(r.input_basis_by_country ?? {}).filter((b) => b === "wage_rate").length;
  const steps: { key: string; done: boolean; label: string; detail: string }[] = [
    {
      key: "method",
      done: r.method_implemented,
      label: t("ready.method"),
      detail: `v${r.version}`,
    },
    {
      key: "inputs",
      done: inputsOk,
      label: t("ready.inputs"),
      detail: r.input_status
        ? t("ready.inputsRaster")
        : inputsOk
          ? `${fmtInt(r.countries_with_inputs.length, locale)} ${t("ready.countries")}` +
            (wageOnly ? ` (${fmtInt(wageOnly, locale)} ${t("ready.wageOnly")})` : "")
          : r.inputs_missing_everywhere.length
            ? `${t("ready.noData")}: ${r.inputs_missing_everywhere.join(", ")}`
            : t("ready.noCountryAll"),
    },
    {
      key: "result",
      done: r.eligible_results > 0,
      label: t("ready.result"),
      detail:
        ev?.mode === "on_request"
          ? `${fmtInt(ev.eligible, locale)} ${t("ready.eligibleN")} · ${fmtInt(ev.ineligible, locale)} ${t("ready.ineligibleN")} (${t("ready.onRequest")})`
          : r.eligible_results > 0
            ? `${fmtInt(r.eligible_results, locale)} ${t("ready.runs")}${ev?.ineligible ? ` · ${fmtInt(ev.ineligible, locale)} ${t("ready.ineligibleRuns")}` : ""}`
            : t("ready.none"),
    },
    {
      key: "published",
      done: r.published_briefs > 0,
      label: t("ready.published"),
      detail: r.workflow
        ? r.published_briefs > 0
          ? `${fmtInt(r.published_briefs, locale)} ${t("ready.briefs")}`
          : t("ready.noneBrief")
        : t("ready.notBriefProduct"),
    },
  ];
  const failed = Object.entries(ev?.failed_checks ?? {});
  const details = ev ? (
    <details className="ready-eval small">
      <summary>{t("ready.evalTitle")}</summary>
      <dl className="kv kv--compact">
        <div>
          <dt>{t("ready.lastCalc")}</dt>
          <dd>
            {ev.last_calculated ? fmtDateTime(ev.last_calculated, locale) : t("ready.none")}
            {ev.mode === "on_request" ? ` · ${t("ready.onRequestNote")}` : ""}
          </dd>
        </div>
        <div>
          <dt>{t("ready.countriesEval")}</dt>
          <dd>
            {ev.mode === "on_request"
              ? `${fmtInt(ev.eligible, locale)} ${t("ready.eligibleN")} · ${fmtInt(ev.ineligible, locale)} ${t("ready.ineligibleN")} · ${fmtInt(ev.countries_evaluated ?? 0, locale)} ${t("ready.evaluated")}`
              : Object.entries(ev.runs_by_status ?? {})
                  .map(([s, n]) => `${s}: ${fmtInt(n, locale)}`)
                  .join(" · ")}
          </dd>
        </div>
        <div>
          <dt>{t("ready.failedChecks")}</dt>
          <dd>{failed.length ? failed.map(([c, n]) => `${c} (${fmtInt(n, locale)})`).join(" · ") : t("ready.noFailed")}</dd>
        </div>
        {ev.ineligible_countries?.length ? (
          <div>
            <dt>{t("ready.whyIneligible")}</dt>
            <dd>
              <ul className="ready-eval__list">
                {ev.ineligible_countries.map((c) => (
                  <li key={c.iso3}>
                    <strong>{c.iso3}</strong>: {[...c.failed_checks.map((x) => x.detail), ...c.gaps.map((g) => `${g.requirement} (${g.status})`)].join("; ") || "–"}
                  </li>
                ))}
              </ul>
            </dd>
          </div>
        ) : null}
        <div>
          <dt>{t("ready.methodVersion")}</dt>
          <dd>
            {ev.method_version ? `v${ev.method_version}` : (ev.method_versions ?? []).map((v) => `v${v}`).join(", ") || `v${r.version}`}
            {ev.validity_policy ? ` · ${ev.validity_policy}` : ""}
          </dd>
        </div>
        {ev.input_versions?.length ? (
          <div>
            <dt>{t("ready.inputVersions")}</dt>
            <dd>
              {ev.input_versions.map((v) => (
                <span key={v.dataset_id} className="ready-eval__ds">
                  <code>{v.dataset_id}</code> · {fmtInt(v.releases, locale)} {t("ready.releases")}
                  {v.latest_retrieved_at ? `, ${t("ready.latestRetrieved")} ${fmtDate(v.latest_retrieved_at, locale)}` : ""}
                </span>
              ))}
            </dd>
          </div>
        ) : null}
        <div>
          <dt>{t("ready.review")}</dt>
          <dd>{statusText(ev.review_status, t)}</dd>
        </div>
        <div>
          <dt>{t("ready.publication")}</dt>
          <dd>{statusText(ev.publication_status, t)}</dd>
        </div>
      </dl>
    </details>
  ) : null;
  return (
    <>
    <ol className="ready-steps" aria-label={t("ready.label")}>
      {steps.map((s) => (
        <li key={s.key} className={s.done ? "ready-steps__item is-done" : "ready-steps__item"}>
          <span className="ready-steps__mark" aria-hidden="true">
            {s.done ? "✓" : "○"}
          </span>
          <span>
            <span className="visually-hidden">{s.done ? t("ready.reached") : t("ready.notReached")}: </span>
            <strong>{s.label}</strong>
            <span className="small muted"> · {s.detail}</span>
          </span>
        </li>
      ))}
    </ol>
    {details}
    </>
  );
}

/** A review or publication status from the API ("code: explanation" or a code) in the reader's language. */
function statusText(s: string | undefined, t: Translator): string {
  if (!s) return "–";
  const code = s.split(":")[0].trim();
  const known: Record<string, MessageKey> = {
    not_reviewed: "ready.st.not_reviewed",
    no_brief_workflow: "ready.st.no_brief_workflow",
    not_published: "ready.st.not_published",
  };
  return known[code] ? t(known[code]) : s;
}

/** Family connection status chip with the named connected components (never the bare family name). */
export function ConnectionChip({ c, locale, t }: { c: FamilyConnection; locale: Locale; t: Translator }) {
  const connected = c.components.filter((x) => x.status === "operational");
  const names = connected.map((x) => placeName(locale, x.name_en, x.name_fr)).join("; ");
  const label =
    c.status === "connected"
      ? t("conn.connected")
      : c.status === "partial"
        ? `${t("conn.partial")}: ${names}`
        : t(`conn.${c.status === "sample-verified" ? "sample" : c.status}` as "conn.planned");
  return <StatusChip kind="connection" value={c.status} locale={locale} label={label} />;
}

/** Plain-language acquisition line: running only when a run is in progress, else the last successful refresh. */
export function AcquisitionLine({ f, locale, t }: { f: SourceFamily; locale: Locale; t: Translator }) {
  const c = f.connection;
  if (!c) return null;
  if (c.running.length) {
    return (
      <span className="small">
        <StatusChip kind="run" value="running" locale={locale} label={t("conn.running")} /> {c.running.join(", ")}
      </span>
    );
  }
  return (
    <span className="small muted">
      {c.last_success_at ? `${t("conn.lastSuccess")}: ${fmtDate(c.last_success_at, locale)}` : t("conn.neverSucceeded")}
      {c.stalled.length ? ` · ${t("conn.stalled")}: ${c.stalled.join(", ")}` : ""}
    </span>
  );
}
