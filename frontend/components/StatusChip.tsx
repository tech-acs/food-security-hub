import { statusLabel, type Locale } from "@/lib/i18n";

export type Tone = "good" | "warning" | "serious" | "critical" | "neutral";
export type StatusKind =
  | "availability"
  | "freshness"
  | "validation"
  | "adapter"
  | "implemented"
  | "run"
  | "eligibility"
  | "check"
  | "reporting"
  | "brief"
  | "review"
  | "verification"
  | "action"
  | "decision"
  | "publication"
  | "flag"
  | "severity"
  | "alert"
  | "question"
  | "ops"
  | "connection"
  | "stage"
  | "missing";

// Glyph shapes differ per tone so the state never depends on colour alone.
const GLYPH: Record<Tone, string> = {
  good: "✓",
  warning: "!",
  serious: "▲",
  critical: "✕",
  neutral: "○",
};

const TONES: Record<StatusKind, Record<string, Tone>> = {
  availability: { available: "good", restricted: "warning", missing: "serious", not_applicable: "neutral" },
  // projection: the period lies ahead by design. future_dated: reference period after today, basis unconfirmed; never presented as current.
  freshness: { current: "good", stale: "warning", expired: "serious", unknown: "neutral", projection: "neutral", future_dated: "warning" },
  validation: { reviewed: "good", provisional: "warning", not_assessed: "neutral" },
  adapter: { operational: "good", "sample-verified": "warning", blocked: "critical", planned: "neutral" },
  implemented: { implemented: "good", not_implemented: "neutral" },
  run: { success: "good", succeeded: "good", no_change: "good", accepted: "good", running: "warning", requested: "warning", partial: "warning", skipped: "neutral", failed: "critical", ineligible: "critical" },
  eligibility: { eligible: "good", ineligible: "critical" },
  check: { passed: "good", failed: "critical" },
  // Trade reporting: three distinct states (a reporting gap is not the same as data the Hub has not acquired).
  reporting: {
    reported: "good",
    gap: "serious",
    no_record_at_retrieval: "serious",
    not_reported_to_comtrade: "serious",
    not_yet_acquired_by_hub: "neutral",
  },
  // Brief workflow state (M5). Published and corrected are live releases; superseded is retired.
  brief: {
    draft: "warning",
    in_review: "warning",
    changes_requested: "serious",
    approved: "good",
    published: "good",
    corrected: "good",
    superseded: "neutral",
  },
  review: { pending: "warning", approved: "good", changes_requested: "serious", invalidated: "neutral" },
  verification: { open: "warning", confirmed: "good", disputed: "serious", withdrawn: "neutral" },
  action: { planned: "neutral", in_progress: "warning", done: "good", blocked: "critical", cancelled: "neutral" },
  decision: { recorded: "good", revised: "warning", rescinded: "neutral" },
  // A publication marked corrected/superseded has been replaced by a later release.
  publication: { current: "good", corrected: "warning", superseded: "neutral" },
  flag: { overdue: "critical", follow_up_due: "warning", blocking: "serious", non_blocking: "neutral" },
  // Watch-rule alert severity (M7): both are analyst-review prompts, never published.
  severity: { watch: "warning", warning: "serious" },
  alert: { open: "warning", escalated: "serious", dismissed: "neutral", resolved: "good", retired: "neutral" },
  question: { open: "warning", answered: "good", closed: "neutral" },
  // Operations monitoring: overall state, issue severity and source lag.
  // Source family, summarised from named components: blocked is kept distinct from planned.
  connection: { connected: "good", partial: "warning", "sample-verified": "warning", blocked: "critical", planned: "neutral" },
  stage: { published: "good", eligible_result: "good", inputs_available: "warning", method_implemented: "neutral", not_implemented: "neutral" },
  missing: { no_value_returned: "serious", failed_retrieval: "critical", not_acquired: "neutral", blocked: "critical", no_source: "neutral" },
  ops: { ok: "good", warning: "warning", critical: "critical", late: "warning", behind: "warning", overdue: "critical", never: "serious", unknown: "neutral" },
};

export function toneFor(kind: StatusKind, value: string): Tone {
  return TONES[kind][value] ?? "neutral";
}

export function StatusChip({
  kind,
  value,
  locale,
  label,
  prefix,
}: {
  kind: StatusKind;
  value: string;
  locale: Locale;
  /** Override the displayed label (defaults to the translated status value). */
  label?: string;
  /** Visually hidden prefix for screen readers, e.g. "Freshness:". */
  prefix?: string;
}) {
  const tone = toneFor(kind, value);
  return (
    <span className={`chip chip--${tone}`} data-status={value}>
      <span className="chip__icon" aria-hidden="true">
        {GLYPH[tone]}
      </span>
      {prefix ? <span className="visually-hidden">{prefix} </span> : null}
      <span className="chip__label">{label ?? statusLabel(locale, value)}</span>
    </span>
  );
}

/** A plain neutral tag for non-status metadata (e.g. evidence type, quality flag). */
export function Tag({ children, flag }: { children: React.ReactNode; flag?: boolean }) {
  return (
    <span className={flag ? "tag tag--flag" : "tag"}>
      {flag ? (
        <span className="tag__icon" aria-hidden="true">
          ◌
        </span>
      ) : null}
      {children}
    </span>
  );
}
