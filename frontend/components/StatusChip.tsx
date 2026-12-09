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
  | "brief";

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
  freshness: { current: "good", stale: "warning", expired: "serious", unknown: "neutral" },
  validation: { reviewed: "good", provisional: "warning", not_assessed: "neutral" },
  adapter: { operational: "good", "sample-verified": "warning", blocked: "critical", planned: "neutral" },
  implemented: { implemented: "good", not_implemented: "neutral" },
  run: { success: "good", succeeded: "good", no_change: "good", accepted: "good", running: "warning", partial: "warning", failed: "critical", ineligible: "critical" },
  eligibility: { eligible: "good", ineligible: "critical" },
  check: { passed: "good", failed: "critical" },
  // Trade reporting: three distinct states (a reporting gap is not the same as data the Hub has not acquired).
  reporting: { reported: "good", gap: "serious", not_reported_to_comtrade: "serious", not_yet_acquired_by_hub: "neutral" },
  brief: { draft: "warning", in_review: "warning", published: "good" },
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
