import type { Locale, Translator } from "@/lib/i18n";
import { fmtDateTime } from "@/lib/format";
import type { ClaimCheck } from "@/lib/types";
import { StatusChip } from "../StatusChip";

function problemText(p: unknown): string {
  if (typeof p === "string") return p;
  if (p && typeof p === "object" && "problem" in p) {
    const o = p as { claim?: unknown; problem: unknown };
    return `${o.claim ? `${String(o.claim)}: ` : ""}${String(o.problem)}`;
  }
  return JSON.stringify(p);
}

/** Automated claim-check result. Always states that it does not complete human review. */
export function ClaimCheckBox({
  check,
  t,
  locale,
  headingLevel = 2,
  explain = false,
}: {
  check: ClaimCheck | null | undefined;
  t: Translator;
  locale: Locale;
  headingLevel?: 2 | 3 | 4;
  explain?: boolean;
}) {
  const H = `h${headingLevel}` as "h2";
  const problems = check?.problems ?? [];
  return (
    <section className={`card claim-check claim-check--${check?.passed ? "pass" : "fail"}`}>
      <H style={{ marginTop: 0, fontSize: "1.05rem" }}>{t("brief.claimCheck")}</H>
      <p>
        <StatusChip kind="check" value={check?.passed ? "passed" : "failed"} locale={locale} />
      </p>
      <p className="small">{check?.note}</p>
      <p className="small muted">
        {check?.kind} · {fmtDateTime(check?.checked_at, locale)}
      </p>
      <p className="small">
        <strong>{t("brief.problems")}:</strong> {problems.length === 0 ? t("common.none") : null}
      </p>
      {problems.length ? (
        <ul className="small">
          {problems.map((p, i) => (
            <li key={i}>{problemText(p)}</li>
          ))}
        </ul>
      ) : null}
      {explain ? <p className="small muted">{t("m5.claimCheckExplain")}</p> : null}
    </section>
  );
}
