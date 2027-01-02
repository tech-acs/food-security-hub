"use client";

import { useEffect, useId, useMemo, useState } from "react";
import { useI18n } from "@/components/Providers";
import { apiGet } from "@/lib/api";
import { fmtCycle, fmtInt, fmtMonth, fmtShare } from "@/lib/format";
import type { MessageKey } from "@/lib/i18n";
import { fill, PHASE_KEYS, type PhaseKey } from "@/lib/m1";
import type { FsAnalysis } from "@/lib/types";
import { TableTwin } from "./chartKit";

interface Area {
  adm1: string | null;
  area: string | null;
  pcode: string | null;
  level: string | null;
  phase_class: number | null;
  population: number | null;
  phases: (number | null)[];
  phase3plus: number | null;
  phase4plus: number | null;
  share_phase3plus_pct: number | null;
}
interface AreasResponse {
  areas: Area[];
  classification_system: string | null;
  analysis_cycle: string | null;
  note: string;
}

const showOnMap = (phase: PhaseKey) => window.dispatchEvent(new CustomEvent("m1:layer", { detail: { layer: "acute_share", phase } }));

/**
 * The full classification of the current and projected analyses: people and shares in Phases 1 to 5, 3+ and 4+, a
 * 100% bar of the five household phases, and the areas by official area phase (Famine kept apart from
 * Catastrophe). Below it, the analysed areas of a chosen analysis as a table (the source publishes no boundaries).
 */
export function AcuteBreakdown({ iso3, current, projected, periods }: { iso3: string; current: FsAnalysis; projected: FsAnalysis | null; periods: FsAnalysis[] }) {
  const { locale, t } = useI18n();
  const uid = useId().replace(/:/g, "");
  const cols = [current, projected].filter((a): a is FsAnalysis => !!a);
  const phName = (p: PhaseKey) => t(`m1.ph.${p}` as MessageKey);
  const pct = (v: number | null | undefined) => (v === null || v === undefined ? "–" : fmtShare(v, locale));
  const head = (a: FsAnalysis) => `${t(a.situation === "current" ? "fs.current" : "fs.projected")} · ${fmtMonth(a.period_start, locale)} – ${fmtMonth(a.period_end, locale)}`;
  const has = cols.some((a) => a.phases);

  return (
    <div className="m1-breakdown">
      <h3>{t("m1.br.title")}</h3>
      {has ? (
        <>
          <p className="small muted">{t("m1.br.intro")}</p>
          <div className="table-wrap" tabIndex={0} role="region" aria-label={t("m1.br.title")}>
            <table className="data data--compact m1-breakdown__table" aria-label={t("m1.br.title")}>
              <thead>
                <tr>
                  <th scope="col" rowSpan={2}>
                    {t("m1.br.phase")}
                  </th>
                  {cols.map((a) => (
                    <th key={a.situation} scope="colgroup" colSpan={2}>
                      {head(a)}
                    </th>
                  ))}
                  <th scope="col" rowSpan={2}>
                    {t("m1.br.map")}
                  </th>
                </tr>
                <tr>
                  {cols.map((a) => (
                    <FragmentHead key={a.situation} people={t("m1.br.people")} share={t("m1.br.share")} />
                  ))}
                </tr>
              </thead>
              <tbody>
                {PHASE_KEYS.map((p) => (
                  <tr key={p} className={p.endsWith("+") ? "m1-breakdown__sum" : undefined}>
                    <th scope="row">
                      {p.length === 1 ? <span className={`m1-swatch m1-ipc${p}`} aria-hidden="true" /> : null}
                      {phName(p)}
                    </th>
                    {cols.map((a) => (
                      <FragmentCells key={a.situation} people={a.phases?.[p]} share={a.phase_share_pct?.[p]} fmtP={(v) => fmtInt(v, locale)} fmtS={pct} />
                    ))}
                    <td>
                      <button type="button" className="btn btn--secondary btn--small" onClick={() => showOnMap(p)}>
                        {t("m1.br.show")}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {cols.map((a) =>
            a.phases ? (
              <figure key={a.situation} className="m1-phasebar">
                <figcaption className="small">
                  {t("m1.br.chart")} · {head(a)}
                </figcaption>
                <div className="m1-phasebar__bar" role="img" aria-label={(["1", "2", "3", "4", "5"] as const).map((p) => `${phName(p)} ${pct(a.phase_share_pct?.[p])}`).join("; ")}>
                  {(["1", "2", "3", "4", "5"] as const).map((p) => {
                    const s = a.phase_share_pct?.[p] ?? 0;
                    return s > 0 ? <span key={p} className={`m1-phasebar__seg m1-ipc${p}`} style={{ width: `${s}%` }} title={`${phName(p)}: ${pct(s)}`} /> : null;
                  })}
                </div>
                <p className="small">
                  {a.areas_by_phase ? (
                    <>
                      <strong>{t("m1.ph.areas")}:</strong> {(["1", "2", "3", "4"] as const).map((p) => `${phName(p)} ${a.areas_by_phase?.[p] ?? 0}`).join(" · ")} · {t("m1.ph.area5")} {a.areas_by_phase?.["5"] ?? 0}
                      {a.areas_analysed ? ` (${fill(t("m1.ar.count"), { n: a.areas_analysed })})` : ""}.{" "}
                    </>
                  ) : null}
                  {a.famine_areas ? <strong className="m1-warn">{fill(t("m1.ph.famineAreas"), { n: a.famine_areas })}. </strong> : `${t("m1.ph.noFamine")}. `}
                  {a.phases["5"] !== null ? `${fill(t("m1.ph.catastrophe"), { n: fmtInt(a.phases["5"] ?? 0, locale) })}.` : null}
                  {a.phases["1"] === null || a.phases["5"] === null ? <strong className="m1-warn"> {t("m1.br.noDetail")}</strong> : null}
                </p>
              </figure>
            ) : null,
          )}
          <p className="small muted">
            {t("m1.ph.areaNote")} {t("m1.br.sumNote")}
          </p>
        </>
      ) : (
        <p className="small">{t("m1.br.none")}</p>
      )}
      <Areas uid={uid} iso3={iso3} periods={periods} initial={current} />
    </div>
  );
}

function FragmentHead({ people, share }: { people: string; share: string }) {
  return (
    <>
      <th scope="col">{people}</th>
      <th scope="col">{share}</th>
    </>
  );
}
function FragmentCells({ people, share, fmtP, fmtS }: { people?: number | null; share?: number | null; fmtP: (v: number) => string; fmtS: (v: number | null | undefined) => string }) {
  return (
    <>
      <td>{people === undefined || people === null ? "–" : fmtP(people)}</td>
      <td>{fmtS(share)}</td>
    </>
  );
}

/** The analysed areas of one analysis, with the official area phase; filter by first-level area. */
function Areas({ uid, iso3, periods, initial }: { uid: string; iso3: string; periods: FsAnalysis[]; initial: FsAnalysis }) {
  const { locale, t } = useI18n();
  const keyOf = (a: FsAnalysis) => `${a.situation}|${a.period_start}|${a.period_end}`;
  const options = useMemo(() => [...periods].reverse(), [periods]);
  const [key, setKey] = useState(keyOf(initial));
  const [adm1, setAdm1] = useState("");
  const [res, setRes] = useState<{ key: string; data: AreasResponse | null } | null>(null);
  const [situation, start, end] = key.split("|");

  useEffect(() => {
    const ctl = new AbortController();
    apiGet<AreasResponse>(`/api/v1/food-security/${iso3}/areas`, { situation, period_start: start, period_end: end }, null, ctl.signal).then((r) => {
      if (!ctl.signal.aborted) setRes({ key, data: r.ok ? r.data : null });
    });
    return () => ctl.abort();
  }, [iso3, key, situation, start, end]);

  const data = res?.key === key ? res.data : undefined;
  const regions = [...new Set((data?.areas ?? []).map((a) => a.adm1 ?? "–"))].sort((a, b) => a.localeCompare(b, locale));
  const shown = (data?.areas ?? []).filter((a) => !adm1 || (a.adm1 ?? "–") === adm1);
  const label = (a: FsAnalysis) => `${t(a.situation === "current" ? "fs.current" : "fs.projected")} · ${fmtMonth(a.period_start, locale)} – ${fmtMonth(a.period_end, locale)}`;

  return (
    <div className="m1-areas">
      <h3>{t("m1.ar.title")}</h3>
      <p className="small muted">{t("m1.ar.intro")}</p>
      <div className="filters m1-areas__filters">
        <div className="field">
          <label htmlFor={`${uid}-an`}>{t("m1.ar.analysis")}</label>
          <select id={`${uid}-an`} value={key} onChange={(e) => (setKey(e.target.value), setAdm1(""))}>
            {options.map((a) => (
              <option key={keyOf(a)} value={keyOf(a)}>
                {label(a)}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor={`${uid}-a1`}>{t("m1.ar.adm1")}</label>
          <select id={`${uid}-a1`} value={adm1} onChange={(e) => setAdm1(e.target.value)} disabled={!regions.length}>
            <option value="">{t("m1.ar.all")}</option>
            {regions.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
        </div>
      </div>
      {data === undefined ? (
        <p className="small" role="status">
          {t("m1.ar.loading")}
        </p>
      ) : !data || !data.areas.length ? (
        <p className="small">{t("m1.ar.none")}</p>
      ) : (
        <TableTwin summary={`${fill(t("m1.ar.count"), { n: shown.length })} · ${data.classification_system ?? ""} ${fmtCycle(data.analysis_cycle, locale)}`} open>
          <table className="data data--compact">
            <caption className="visually-hidden">{t("m1.ar.title")}</caption>
            <thead>
              <tr>
                <th scope="col">{t("m1.ar.area")}</th>
                <th scope="col">{t("m1.ar.adm1")}</th>
                <th scope="col">{t("m1.ar.class")}</th>
                <th scope="col">{t("fs.analysed")}</th>
                <th scope="col">{t("fs.phase3")}</th>
                <th scope="col">{t("m1.br.share")}</th>
                <th scope="col">{t("m1.ph.4+")}</th>
                <th scope="col">{t("m1.ph.5")}</th>
                <th scope="col">{t("m1.ar.pcode")}</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((a, i) => (
                <tr key={`${a.pcode ?? a.area}-${i}`}>
                  <th scope="row">{a.area ?? "–"}</th>
                  <td>{a.adm1 ?? "–"}</td>
                  <td className="m1-areas__phase">
                    {a.phase_class ? (
                      <>
                        <span className={`m1-swatch m1-ipc${a.phase_class}`} aria-hidden="true" /> {a.phase_class === 5 ? t("m1.ph.area5") : t(`m1.ph.${a.phase_class}` as MessageKey)}
                      </>
                    ) : (
                      "–"
                    )}
                  </td>
                  <td>{a.population === null ? "–" : fmtInt(a.population, locale)}</td>
                  <td>{a.phase3plus === null ? "–" : fmtInt(a.phase3plus, locale)}</td>
                  <td>{fmtShare(a.share_phase3plus_pct, locale)}</td>
                  <td>{a.phase4plus === null ? "–" : fmtInt(a.phase4plus, locale)}</td>
                  <td>{a.phases?.[4] === null || a.phases?.[4] === undefined ? "–" : fmtInt(a.phases[4], locale)}</td>
                  <td className="small">
                    <code>{a.pcode ?? "–"}</code>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableTwin>
      )}
    </div>
  );
}
