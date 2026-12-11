import type { Locale, Translator } from "@/lib/i18n";
import { fmtDate, fmtInt } from "@/lib/format";
import type { FamilyConnection, ProductReadiness, SourceFamily } from "@/lib/types";
import { StatusChip } from "@/components/StatusChip";

/**
 * Product readiness as four ordered steps. Each step is shown as reached or not reached, with the evidence behind
 * it, so "method implemented" can never be read as "result available" or "reviewed".
 */
export function ReadinessSteps({ r, locale, t }: { r: ProductReadiness; locale: Locale; t: Translator }) {
  const inputsOk = r.countries_with_inputs.length > 0;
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
      detail: r.eligible_results > 0 ? `${fmtInt(r.eligible_results, locale)} ${t("ready.runs")}` : t("ready.none"),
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
  return (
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
  );
}

/** Family connection status chip with the named connected components (never the bare family name). */
export function ConnectionChip({ c, locale, t }: { c: FamilyConnection; locale: Locale; t: Translator }) {
  const connected = c.components.filter((x) => x.status === "operational");
  const names = connected.map((x) => (locale === "fr" ? x.name_fr : x.name_en)).join("; ");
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
