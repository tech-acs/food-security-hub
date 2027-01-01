"use client";

import { useRouter } from "next/navigation";
import { useEffect, useId, useMemo, useRef, useState, useTransition } from "react";
import { useI18n } from "@/components/Providers";
import { findGroup, type GroupCategoryOption } from "@/lib/country-groups";
import { fmtInt } from "@/lib/format";
import { placeName } from "@/lib/i18n";
import { DEFAULT_MEASURE, isAcute, m1Href, yearsOf, type CompareWindow, type M1Overview, type Situation } from "@/lib/m1";
import { valueFormat } from "./acuteText";
import { AgainstGroup, Comparison } from "./Comparison";
import { M1Filters } from "./M1Filters";
import { RegionalPatterns, type PatternProps } from "./Patterns";

/** Module 8: how countries compare on the food security and nutrition measures of Module 1. The values are those of the M1
 * overview; only the comparison is made here (lib/m1.ts, compareGroup). */
export function CompareDashboard({
  overview: ov,
  iso3,
  group,
  groups,
  init,
}: {
  overview: M1Overview;
  iso3: string;
  group: string;
  groups: GroupCategoryOption[] | null;
  init: { measure: string; year: number | null; situation: Situation; partial: boolean; months: CompareWindow };
}) {
  const { locale, t } = useI18n();
  const uid = useId().replace(/:/g, "");
  const router = useRouter();
  const [pending, start] = useTransition();
  const measures = ov.measures;
  const [measure, setMeasure] = useState(measures.some((m) => m.id === init.measure) ? init.measure : DEFAULT_MEASURE);
  const [situation, setSituation] = useState<Situation>(init.situation);
  const [year, setYear] = useState<number | null>(init.year);
  const [partial, setPartial] = useState(init.partial);
  const [months, setMonths] = useState<CompareWindow>(init.months);
  const m = measures.find((x) => x.id === measure) ?? measures[0];
  const years = useMemo(() => yearsOf(ov, m.id, situation), [ov, m.id, situation]);
  const yearShown = year !== null && years.includes(year) ? year : null;
  const names = useMemo(() => Object.fromEntries(ov.countries.map((c) => [c.iso3, placeName(locale, c.name_en, c.name_fr)])), [ov, locale]);
  const countries = useMemo(() => Object.entries(names).sort((a, b) => a[1].localeCompare(b[1], locale)), [names, locale]);
  const grp = findGroup(groups, group);
  const q = { country: iso3, group, measure, year: yearShown, situation, partial, months };
  const url = m1Href(q, "M8");
  // while another country or group is loading, the address is left to that navigation (as in Module 1)
  useEffect(() => {
    if (!pending) window.history.replaceState(null, "", url);
  }, [pending, url]);
  // a navigation takes the filters as they are when it runs
  const qRef = useRef(q);
  useEffect(() => {
    qRef.current = q;
  });
  const go = (next: Partial<typeof q>) => start(() => router.push(m1Href({ ...qRef.current, ...next }, "M8"), { scroll: false }));
  const p: PatternProps = {
    ov,
    measure: m,
    measures,
    members: grp?.members ?? Object.keys(names),
    names,
    selected: iso3,
    groupName: grp?.name ?? group,
    hrefFor: (c) => m1Href({ ...q, country: c }, "M8"),
    situation,
    withPartial: partial,
    months,
    fmtFor: valueFormat(measures, locale, t),
  };
  return (
    <div className="m1-dash">
      <M1Filters
        uid={uid}
        pending={pending}
        countries={countries}
        groups={groups}
        measures={measures}
        years={years}
        value={q}
        onGo={go}
        onMeasure={setMeasure}
        onYear={setYear}
        onSituation={setSituation}
        onPartial={setPartial}
      />
      <p className="small muted m1-filters__notes">
        <span id={`${uid}-gn`}>
          {grp ? (
            <>
              <strong>{grp.name}</strong> ({fmtInt(grp.count, locale)})
              {grp.note ? <span className="m1-warn"> {grp.note}</span> : null}
            </>
          ) : null}
        </span>{" "}
        {!isAcute(measure) ? t("m1.f.typeNote") : null} <span id={`${uid}-pn`}>{t(partial ? "m1.f.partialOn" : "m1.f.partialNote")}</span>
        {pending ? (
          <span role="status" className="m1-pending">
            {" "}
            {t("m1.f.loading")}
          </span>
        ) : null}
      </p>
      <h3 id="m8-compare">{t("m1.s.compare")}</h3>
      <Comparison {...p} year={yearShown} onMonths={setMonths} />
      <AgainstGroup {...p} />
      <h3 id="m8-patterns">{t("m1.s.patterns")}</h3>
      <RegionalPatterns {...p} />
    </div>
  );
}
