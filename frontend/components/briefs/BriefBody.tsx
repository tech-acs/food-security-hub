import type { Locale } from "@/lib/i18n";
import { fmtNumber, na } from "@/lib/format";
import type { BriefClaim } from "@/lib/types";

export function claimText(c: BriefClaim, locale: Locale): string {
  const v = typeof c.value === "number" ? fmtNumber(c.value, locale, 4) : String(c.value ?? na(locale));
  const refs = c.refs.map((r) => `${r.run_id} · ${r.path}`).join("; ");
  return `${c.id}: ${v}${c.unit ? ` ${c.unit}` : ""}${c.label ? ` (${c.label})` : ""} · ${refs}`;
}

/** Short claim label for pickers: id, value, unit and label without references. */
export function claimShort(c: BriefClaim, locale: Locale): string {
  const v = typeof c.value === "number" ? fmtNumber(c.value, locale, 4) : String(c.value ?? na(locale));
  return `${c.id}: ${v}${c.unit ? ` ${c.unit}` : ""}${c.label ? ` (${c.label})` : ""}`;
}

/** Claim markers ([cN]) in order of first appearance. */
export function claimMarkers(text: string): string[] {
  return [...new Set([...text.matchAll(/\[(c\d+)\]/g)].map((m) => m[1]))];
}

/**
 * Render a section body, turning [cN] markers into links to the claim table (with a tooltip).
 * `linkClaims` false renders markers as plain text (e.g. outside the brief page, where no claim table exists).
 */
export function BriefBody({
  text,
  claims,
  locale,
  linkClaims = true,
}: {
  text: string;
  claims: Map<string, BriefClaim>;
  locale: Locale;
  linkClaims?: boolean;
}) {
  return (
    <>
      {text.split("\n").map((line, li) => (
        <p key={li}>
          {line.split(/(\[c\d+\])/g).map((part, pi) => {
            const m = /^\[(c\d+)\]$/.exec(part);
            if (!m) return <span key={pi}>{part}</span>;
            const c = claims.get(m[1]);
            const label = c ? claimText(c, locale) : `${m[1]}: not found in claims`;
            const cls = c ? "claim-marker" : "claim-marker claim-marker--missing";
            return linkClaims ? (
              <a key={pi} href={`#claim-${m[1]}`} className={cls} title={label} aria-label={c ? `Claim ${label}` : label}>
                [{m[1]}]
              </a>
            ) : (
              <abbr key={pi} className={cls} title={label}>
                [{m[1]}]
              </abbr>
            );
          })}
        </p>
      ))}
    </>
  );
}
