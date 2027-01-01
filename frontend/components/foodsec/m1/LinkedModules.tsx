"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { useI18n } from "@/components/Providers";
import { fmtInt, fmtMonth, fmtNumber } from "@/lib/format";
import type { MessageKey } from "@/lib/i18n";
import { fill } from "@/lib/m1";
import type { FoodSecuritySummary } from "@/lib/types";
import { spanOf } from "./acuteText";

/** What Module 1 keeps of the panels that moved to other modules: one figure and a link each. The figures are those of the
 * answer the other module reads. The ids are the old sections', so links to them still land on what replaced them. */
export function LinkedModules({ iso3, summary: sm, compared, compareHref }: { iso3: string; summary: FoodSecuritySummary | null; /** Countries the comparison can use, of those in the group. */ compared: { n: number; of: number; group: string; measure: string } | null; compareHref: string }) {
  const { locale, t } = useI18n();
  const cf = sm?.conflict;
  const l12 = cf?.available ? cf.last12 : null;
  const cost = sm?.series?.healthy_diet_cost_ppp?.at(-1);
  const proj = sm?.acute_fi_situation.eligible ? sm.acute_fi_situation.outputs?.projected : null;
  const line = (id: string, text: ReactNode, href: string, link: MessageKey, title: MessageKey) => (
    <li id={id} className="m1-anchor">
      <strong>{t(title)}.</strong> {text} <Link href={href}>{t(link)}</Link>
    </li>
  );
  return (
    <>
      <h3>{t("m1.lk.title")}</h3>
      <p className="small muted">{t("m1.lk.intro")}</p>
      <ul className="m1-linked">
        {line(
          "m1-conflict",
          l12
            ? `${fill(t("m1.lk.conflict"), { deaths: fmtInt(l12.deaths, locale), low: fmtInt(l12.deaths_low, locale), high: fmtInt(l12.deaths_high, locale), period: spanOf({ period_start: l12.start, period_end: l12.end }, locale) })}${l12.months_candidate ? ` ${fill(t("m1.cf.candidateNote"), { n: l12.months_candidate })}` : ""}`
            : t(cf?.available ? "m1.cf.noWindow" : cf?.reloading ? "m1.cf.reloading" : "m1.cf.none"),
          `/modules/M6?country=${iso3}#m6-conflict`,
          "m1.lk.toM6",
          "m6.conflict.title",
        )}
        {line(
          "m1-diet-cost",
          cost ? fill(t("m1.lk.cost"), { v: fmtNumber(cost.v, locale, 2), p: cost.p }) : t("m1.lk.costNone"),
          `/modules/M3?country=${iso3}#m3-diet`,
          "m1.lk.toM3",
          "m1.m.healthy_diet_cost_ppp",
        )}
        {line(
          "m1-outlooks",
          proj ? fill(t("m1.lk.outlook"), { people: fmtInt(proj.phase3plus, locale), period: spanOf(proj, locale), validity: proj.validity ? t(`m1.va.${proj.validity}` as MessageKey).toLowerCase() : fmtMonth(proj.period_end, locale) }) : t("m7.proj.none"),
          `/modules/M7?country=${iso3}#m7-projections`,
          "m1.lk.toM7",
          "m7.section",
        )}
        {compared
          ? line(
              "m1-compare",
              <>
                <span id="m1-patterns" className="m1-anchor" />
                {fill(t("m1.lk.compare"), { n: compared.n, of: compared.of, group: compared.group, measure: compared.measure })}
              </>,
              `${compareHref}#m8-compare`,
              "m1.lk.toM8",
              "m1.s.compare",
            )
          : null}
      </ul>
    </>
  );
}
