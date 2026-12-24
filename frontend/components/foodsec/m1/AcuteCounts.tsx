"use client";

import { useI18n } from "@/components/Providers";
import { fmtDate, fmtInt } from "@/lib/format";
import { acuteEvidenceCounts, fill, type M1Overview } from "@/lib/m1";

/** How many countries have CH/IPC history, how many the map shows by default and how many have an assessment in
 * force on the as-of date: usable history is never presented as a current situation, and an expired assessment is
 * never a zero. */
export function AcuteCounts({ ov, members, scope, withPartial, year = null }: { ov: M1Overview; members: string[]; scope: string; withPartial: boolean; year?: number | null }) {
  const { locale, t } = useI18n();
  const c = acuteEvidenceCounts(ov, members, withPartial, year);
  const date = fmtDate(ov.as_of, locale);
  return (
    <p className={`small m1-acute-counts${c.active ? "" : " m1-warn"}`} role="note">
      {fill(t("m1.k.acuteCounts"), {
        date,
        scope,
        n: fmtInt(c.withEvidence, locale),
        shown: fmtInt(c.shown, locale),
        active: fmtInt(c.active, locale),
        upcoming: c.upcoming ? fill(t("m1.k.acuteUpcoming"), { n: fmtInt(c.upcoming, locale) }) : "",
      })}
      {year !== null ? ` ${fill(t("m1.k.acuteYear"), { y: year, n: fmtInt(c.inYear, locale), broad: fmtInt(c.broadInYear, locale), min: ov.validity_policy.acute.full_coverage_min_pct })}` : ""}
    </p>
  );
}
