"use client";

import Link from "next/link";
import { useI18n } from "@/components/Providers";
import { fmtInt, fmtNumber } from "@/lib/format";
import type { MessageKey } from "@/lib/i18n";
import { fill, peopleAt, sexGap, type FiesBySex, type M1Pt, type PeopleNumber, type SexValue } from "@/lib/m1";

const ROWS = ["undernourishment_prevalence", "fies_moderate_severe_prevalence", "fies_severe_prevalence"];

/** Hunger and food insecurity as a share and as a number of people, latest period, each with its published interval. The
 * number is the source's own: one of another period than the share is not set beside it. */
export function PeopleTable({ series, people, name }: { series: (id: string) => M1Pt[]; people: Record<string, PeopleNumber> | undefined; name: string }) {
  const { locale, t } = useI18n();
  const rows = ROWS.flatMap((id) => {
    const last = series(id).at(-1);
    return last ? [{ id, last, n: peopleAt(people, id, last.p) }] : [];
  });
  if (!rows.length) return null;
  const title = fill(t("m1.pe.title"), { country: name });
  const below = (p: M1Pt) => (p.f?.includes("below_threshold") ? `${t("fs.below")} ` : "");
  const ci = (p: M1Pt | null, f: (v: number) => string) => (p && typeof p.lo === "number" && typeof p.hi === "number" ? `${f(p.lo)}–${f(p.hi)}` : "–");
  const pct = (v: number) => `${fmtNumber(v, locale, 1)}%`;
  const int = (v: number) => fmtInt(v, locale);
  return (
    <>
      <h3>{title}</h3>
      <div className="table-wrap" tabIndex={0} role="region" aria-label={title}>
        <table className="data data--compact" aria-label={title}>
          <thead>
            <tr>
              <th scope="col">{t("fs.measure")}</th>
              <th scope="col">{t("fs.period")}</th>
              <th scope="col" className="num">{t("m1.pe.share")}</th>
              <th scope="col" className="num">{t("m1.pe.ci")}</th>
              <th scope="col" className="num">{t("m1.pe.people")}</th>
              <th scope="col" className="num">{t("m1.pe.ci")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(({ id, last, n }) => (
              <tr key={id}>
                <th scope="row">{t(`m1.m.${id}` as MessageKey)}</th>
                <td className="nowrap">{last.p}</td>
                <td className="num">
                  {below(last)}
                  {pct(last.v)}
                </td>
                <td className="num">{ci(last, pct)}</td>
                <td className="num">
                  {n ? (
                    <Link href={`/evidence/${n.id}`}>
                      {below(n)}
                      {int(n.v)}
                    </Link>
                  ) : (
                    "–"
                  )}
                </td>
                <td className="num">{ci(n, int)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">{t("m1.pe.note")}</p>
    </>
  );
}

/** Food insecurity among adult women and adult men (FAO, FIES), latest period. Whether the two differ is read from their
 * intervals, never from the two values alone. */
export function FiesSexTable({ data, name }: { data: FiesBySex[] | undefined; name: string }) {
  const { locale, t } = useI18n();
  const title = fill(t("m1.sx.title"), { country: name });
  const one = (v: number) => `${fmtNumber(v, locale, 1)}%`;
  const int = (v: number) => fmtInt(v, locale);
  const val = (v: SexValue | null, f: (x: number) => string) => (v && v.value !== null ? <Link href={`/evidence/${v.observation_id}`}>{f(v.value)}</Link> : "–");
  const ci = (v: SexValue | null, f: (x: number) => string) => (v && v.lower !== null && v.upper !== null ? `${f(v.lower)}–${f(v.upper)}` : "–");
  return (
    <>
      <h3 id="m1-fies-sex" className="m1-anchor">{title}</h3>
      {!data?.length ? (
        <p className="small m1-gap-note">{fill(t("m1.sx.none"), { country: name })}</p>
      ) : (
        <>
          <div className="table-wrap" tabIndex={0} role="region" aria-label={title}>
            <table className="data data--compact" aria-label={title}>
              <thead>
                <tr>
                  <th scope="col">{t("fs.measure")}</th>
                  <th scope="col">{t("m1.ng.group")}</th>
                  <th scope="col" className="num">{t("m1.sx.share")}</th>
                  <th scope="col" className="num">{t("m1.pe.ci")}</th>
                  <th scope="col" className="num">{t("m1.sx.adults")}</th>
                  <th scope="col" className="num">{t("m1.pe.ci")}</th>
                </tr>
              </thead>
              {data.map((d) => (
                <tbody key={d.measure}>
                  {(["women", "men"] as const).map((g, i) => (
                    <tr key={g}>
                      {i === 0 ? (
                        <th scope="rowgroup" rowSpan={2}>
                          {t(`m1.m.${d.measure}` as MessageKey)}
                          <div className="small muted">{d.period}</div>
                        </th>
                      ) : null}
                      <th scope="row">{t(`m1.sx.${g}` as MessageKey)}</th>
                      <td className="num">{val(d[g].share, one)}</td>
                      <td className="num">{ci(d[g].share, one)}</td>
                      <td className="num">{val(d[g].people, int)}</td>
                      <td className="num">{ci(d[g].people, int)}</td>
                    </tr>
                  ))}
                </tbody>
              ))}
            </table>
          </div>
          <ul className="small">
            {data.map((d) => (
              <li key={d.measure}>
                {fill(t(`m1.sx.gap.${sexGap(d.women.share, d.men.share)}` as MessageKey), { measure: t(`m1.m.${d.measure}` as MessageKey) })}
              </li>
            ))}
          </ul>
          <p className="small muted">{t("m1.sx.note")}</p>
        </>
      )}
    </>
  );
}
