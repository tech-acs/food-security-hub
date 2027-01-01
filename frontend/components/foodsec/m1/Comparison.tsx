"use client";

import { useId } from "react";
import { useI18n } from "@/components/Providers";
import { fmtCoverage, fmtDate, fmtInt, fmtMonth } from "@/lib/format";
import type { Locale, MessageKey } from "@/lib/i18n";
import { COMPARE_WINDOWS, comparable, compareGroup, earlierPoint, fill, isAcute, monthsBefore, type Cell, type CompareWindow, type GroupComparison, type LeftOut } from "@/lib/m1";
import { Dumbbell, RankedBars, type PairRow, type RankRow } from "./CompareCharts";
import type { PatternProps } from "./Patterns";

export const periodText = (c: Cell, locale: Locale) => {
  if (!c.p.includes("/")) return c.p;
  const [s, e] = c.p.split("/");
  return `${fmtMonth(s, locale)} – ${fmtMonth(e, locale)}`;
};

/** Why a country is left out, in words. */
function useReason() {
  const { locale, t } = useI18n();
  return (o: Pick<LeftOut, "reason" | "cell">) =>
    fill(t(`m1.cw.r.${o.reason}` as MessageKey), { date: o.cell?.p.includes("/") ? fmtDate(o.cell.p.split("/")[1], locale) : "", period: o.cell ? periodText(o.cell, locale) : "" });
}

/** The countries of a group on one measure: ranking, median of the comparable values, change over about five years, and the
 * countries left out, each with its reason. CH/IPC analyses count while their reference period ended within the window. */
export function Comparison({ ov, measure: m, members, names, selected, groupName, hrefFor, situation, withPartial, months, fmtFor, year, onMonths, inM1 = false }: PatternProps & { year: number | null; onMonths: (m: CompareWindow) => void; /** Beside the other sections of Module 1, whose figures do not follow the period. */ inM1?: boolean }) {
  const { locale, t } = useI18n();
  const uid = useId().replace(/:/g, "");
  const reason = useReason();
  const acute = isAcute(m.id);
  const mName = t(`m1.m.${m.id}` as MessageKey);
  const cmp = compareGroup(ov, m.id, members, { year, situation, withPartial, months });
  const nameOf = (c: string) => names[c] ?? c;
  const covText = (c: Cell) =>
    c.coverage === undefined ? undefined : `${t(`m1.co.${c.coverage}` as MessageKey)}${c.analysedShareOfNational !== undefined ? ` ${fmtCoverage(c.analysedShareOfNational, locale)}` : ""}`;
  const rank: RankRow[] = Object.entries(cmp.cells).map(([c, x]) => ({
    iso3: c,
    name: nameOf(c),
    v: x.v,
    period: periodText(x, locale),
    flags: x.flags,
    href: hrefFor(c),
    coverage: covText(x),
    partial: !comparable(x),
    validity: x.validity ? t(`m1.va.${x.validity}` as MessageKey) : undefined,
  }));
  const pairs: PairRow[] = acute
    ? []
    : members.flatMap((c) => {
        const pts = ov.series[m.id]?.[c] ?? [];
        const b = pts.at(-1), a = earlierPoint(pts);
        return a && b ? [{ iso3: c, name: nameOf(c), a, b, href: hrefFor(c) }] : [];
      });
  const byName = (a: LeftOut, b: LeftOut) => nameOf(a.iso3).localeCompare(nameOf(b.iso3), locale);
  const absent = cmp.out.filter((o) => !o.shown).sort(byName);
  const uncounted = cmp.out.filter((o) => o.shown).sort(byName);
  return (
    <>
      {acute ? (
        <fieldset className="field m1-seg-field" disabled={year !== null} aria-describedby={`${uid}-w`}>
          <legend>{t("m1.cw.label")}</legend>
          <div className="seg" role="group" aria-label={t("m1.cw.label")}>
            {COMPARE_WINDOWS.map((w) => (
              <button key={w} type="button" className="seg__btn" aria-pressed={months === w} onClick={() => onMonths(w)}>
                {fill(t("m1.cw.months"), { n: w })}
              </button>
            ))}
          </div>
        </fieldset>
      ) : null}
      {acute ? (
        <p className="small muted" id={`${uid}-w`}>
          {year === null ? fill(t("m1.cw.note"), { n: months, date: fmtDate(monthsBefore(ov.as_of, months), locale) }) : t("m1.cw.year")}
        </p>
      ) : null}
      <p className="small muted" role="status">
        {acute ? t("m1.c.acuteNote") : t("m1.c.note")} {acute ? fill(t("m1.c.contrib"), { n: cmp.n }) : cmp.median !== null ? fill(t("m1.c.medianNote"), { n: cmp.n }) : null}{" "}
        {acute ? t(withPartial ? "m1.c.partialOn" : "m1.c.partialOff") : null}
      </p>
      {inM1 ? <p className="small muted">{t("m1.c.periodSync")}</p> : null}
      <div className="small-multiples">
        <RankedBars rows={rank} selected={selected} median={cmp.median} fmt={fmtFor(m.id)} title={year !== null ? fill(t("m1.c.rankedYear"), { measure: mName, group: groupName, year }) : fill(t("m1.c.ranked"), { measure: mName, group: groupName })} />
        {acute ? null : <Dumbbell rows={pairs} selected={selected} fmt={(v) => fmtFor(m.id)(v)} title={`${t("m1.c.dumbbell")} · ${groupName}`} worse={m.worse} />}
      </div>
      {[
        { key: "m1.cw.out" as const, rows: absent },
        { key: "m1.cw.uncounted" as const, rows: uncounted },
      ].map(({ key, rows }) =>
        rows.length ? (
          <details key={key} className="m1-twin">
            <summary className="small">{fill(t(key), { n: fmtInt(rows.length, locale), of: fmtInt(members.length, locale) })}</summary>
            <ul className="small">
              {rows.map((o) => (
                <li key={o.iso3}>
                  <strong>{nameOf(o.iso3)}</strong>: {reason(o)}
                </li>
              ))}
            </ul>
          </details>
        ) : null,
      )}
    </>
  );
}

/** The selected country against the median of its group on every measure, by the same comparison as the ranking. */
export function AgainstGroup({ ov, measures, members, names, selected, groupName, situation, withPartial, months, fmtFor }: Omit<PatternProps, "measure" | "hrefFor">) {
  const { locale, t } = useI18n();
  const reason = useReason();
  const country = names[selected] ?? selected;
  const title = fill(t("m1.vg.title"), { country, group: groupName });
  // the country's own row does not depend on its being a member of the group
  const rows = measures.map((m) => {
    const o = { situation, withPartial, months };
    const cmp: GroupComparison = compareGroup(ov, m.id, members, o);
    const own = compareGroup(ov, m.id, [selected], o);
    return { m, cmp, cell: own.cells[selected] ?? null, why: own.out.find((x) => !x.shown) ?? null, uncounted: own.out.find((x) => x.shown) ?? null };
  });
  const diff = (m: (typeof measures)[number], v: number, md: number) => {
    const d = v - md, size = fmtFor(m.id)(Math.abs(d));
    const s = `${size === fmtFor(m.id)(0) ? "" : d > 0 ? "+" : "−"}${size}`; // no sign on what rounds to zero
    return m.unit.startsWith("%") || m.id === "acute_fi_phase3plus_share" ? s.replace(/\s?%$/, ` ${t("m1.vg.points")}`) : s;
  };
  return (
    <figure className="chart m1-chart">
      <figcaption className="chart__title">{title}</figcaption>
      <div className="table-wrap" tabIndex={0} role="region" aria-label={title}>
        <table className="data data--compact" aria-label={title}>
          <thead>
            <tr>
              <th scope="col">{t("fs.measure")}</th>
              <th scope="col" className="num">{country}</th>
              <th scope="col">{t("fs.period")}</th>
              <th scope="col" className="num">{t("m1.c.median")}</th>
              <th scope="col" className="num">{t("m1.vg.n")}</th>
              <th scope="col" className="num">{t("m1.vg.diff")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(({ m, cmp, cell, why, uncounted }) => (
              <tr key={m.id}>
                <th scope="row">{t(`m1.m.${m.id}` as MessageKey)}</th>
                {cell ? (
                  <>
                    <td className="num">{fmtFor(m.id)(cell.v, cell.flags)}</td>
                    <td className="small">
                      {periodText(cell, locale)}
                      {uncounted ? <div className="m1-warn">{reason(uncounted)}</div> : null}
                    </td>
                  </>
                ) : (
                  <td colSpan={2} className="small muted">
                    {why ? reason(why) : t("m1.k.noValue")}
                  </td>
                )}
                <td className="num">{cmp.median === null ? "–" : fmtFor(m.id)(cmp.median)}</td>
                <td className="num">{fmtInt(cmp.n, locale)}</td>
                <td className="num">{cell && cmp.median !== null && comparable(cell) ? diff(m, cell.v, cmp.median) : "–"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">{t("m1.vg.note")}</p>
    </figure>
  );
}
