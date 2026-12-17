"use client";

import Link from "next/link";
import { useEffect, useId, useMemo, useState, type ReactNode } from "react";
import { useI18n } from "@/components/Providers";
import { StatusChip } from "@/components/StatusChip";
import { fmtCoverage, fmtDate, fmtInt, fmtMonth, fmtNumber, fmtShare } from "@/lib/format";
import type { MessageKey } from "@/lib/i18n";
import { bandLabels } from "@/lib/map-layers";
import {
  acuteCell,
  cellFor,
  changeOf,
  changeThresholds,
  classIndex,
  COVERAGE_CLASSES,
  coverageOf,
  divergingIndex,
  fill,
  inForce,
  isAcute,
  LAYERS,
  PHASE_KEYS,
  PHASE_SHARE_BREAKS,
  phaseValue,
  toCsv,
  yearsOf,
  type Cell,
  type LayerDef,
  type M1Measure,
  type M1Overview,
  type PhaseKey,
  type Situation,
} from "@/lib/m1";
import { CsvButton, TableTwin } from "./chartKit";
import { M1Map, SYMBOL_MAX_R, type MapLegendItem } from "./M1Map";

const DIVERGING = ["map-dn2", "map-dn1", "map-mid", "map-up1", "map-up2"];
const ACUTE_DATASETS = ["fsnwg-cadre-harmonise"];

/** What one layer shows for one period: a value per country, how it is drawn, and how it is explained. */
interface View {
  title: string;
  cells: Record<string, Cell | null>;
  cls: (iso3: string) => string | null;
  symbols?: Record<string, number>;
  legendTitle: string;
  legend: MapLegendItem[];
  notes: string[];
  fmt: (c: Cell) => string;
  datasets: string[];
  periodNote: string;
  validityNote: string;
}

export function M1MapSection({
  ov,
  measure: pageMeasure,
  measures,
  iso3,
  names,
  members,
  groupName,
  hrefFor,
  situation,
  setSituation,
  year: pageYear,
  init,
  onState,
  withPartial,
  fmtFor,
  focus,
}: {
  ov: M1Overview;
  /** The indicator chosen in the filter bar: the change layer maps its change. */
  measure: M1Measure;
  measures: M1Measure[];
  iso3: string;
  names: Record<string, string>;
  members: Set<string> | null;
  groupName: string;
  hrefFor: (iso3: string) => string;
  situation: Situation;
  setSituation: (s: Situation) => void;
  year: number | null;
  init: { layer: string | null; phase: string | null; cmp: number | null };
  /** Layer, phase and comparison year, for the page URL. */
  onState: (s: { layer: string; phase: PhaseKey; cmp: number | null }) => void;
  /** Include partial-coverage CH/IPC analyses (the page's switch; off by default). */
  withPartial: boolean;
  fmtFor: (id: string) => (v: number, flags?: string[]) => string;
  /** The selected country's panel beside the map (value, rank). */
  focus: (cell: Cell | null, fmt: (c: Cell) => string, sameAsIndicator: boolean, emptyNote?: string) => ReactNode;
}) {
  const { locale, t } = useI18n();
  const uid = useId().replace(/:/g, "");
  const [layerId, setLayerId] = useState(LAYERS.some((l) => l.id === init.layer) ? init.layer! : "acute_share");
  const [phase, setPhase] = useState<PhaseKey>(PHASE_KEYS.includes(init.phase as PhaseKey) ? (init.phase as PhaseKey) : "3+");
  const [cmp, setCmp] = useState<number | null>(init.cmp);
  const [year, setYear] = useState<number | null>(pageYear);
  const [side, setSide] = useState(false);
  // the filter bar's period moves the map too (the slider moves only the map)
  const [prevPageYear, setPrevPageYear] = useState(pageYear);
  if (prevPageYear !== pageYear) {
    setPrevPageYear(pageYear);
    setYear(pageYear);
  }
  useEffect(() => onState({ layer: layerId, phase, cmp }), [layerId, phase, cmp, onState]);
  // a request from elsewhere on the page ("show this phase on the map")
  useEffect(() => {
    const on = (e: Event) => {
      const d = (e as CustomEvent<{ layer: string; phase?: PhaseKey }>).detail;
      if (!d) return;
      setLayerId(d.layer);
      if (d.phase) setPhase(d.phase);
      document.getElementById("m1-map")?.scrollIntoView({ behavior: "smooth", block: "start" });
    };
    window.addEventListener("m1:layer", on);
    return () => window.removeEventListener("m1:layer", on);
  }, []);

  const layer: LayerDef = LAYERS.find((l) => l.id === layerId) ?? LAYERS[0];
  const acuteLayer = layer.group === "acute" || layer.kind === "coverage" || (layer.kind === "change" && isAcute(pageMeasure.id));
  const yearMeasure = layer.measure ?? (layer.kind === "change" ? pageMeasure.id : "acute_fi_phase3plus_share");
  const years = useMemo(() => [...yearsOf(ov, yearMeasure, layer.kind === "coverage" ? "current" : situation)].sort((a, b) => a - b), [ov, yearMeasure, situation, layer.kind]);
  const yearShown = year !== null && years.includes(year) ? year : null;
  const cmpYears = years.filter((y) => y !== yearShown);
  // the focus panel's rank is the indicator's, for the page's period: shown only when the map shows that same value
  const sameAsIndicator =
    yearShown === pageYear &&
    ((layer.kind === "choropleth" && layer.measure === pageMeasure.id) ||
      (layer.id === "acute_share" && phase === "3+" && pageMeasure.id === "acute_fi_phase3plus_share") ||
      (layer.id === "acute_people" && phase === "3+" && pageMeasure.id === "acute_fi_phase3plus"));
  const cmpShown = cmp !== null && cmpYears.includes(cmp) ? cmp : null;
  const mName = (id: string) => t(`m1.m.${id}` as MessageKey);
  const lName = (id: string) => t(`m1.ly.${id}` as MessageKey);
  const phName = (p: PhaseKey) => t(`m1.ph.${p}` as MessageKey);
  const yLabel = (y: number | null) => (y === null ? t("m1.ly.latest").toLowerCase() : String(y));
  const per = (c: Cell) => {
    if (!c.p.includes("/")) return c.p;
    const [s, e] = c.p.split("/");
    return `${fmtMonth(s, locale)} – ${fmtMonth(e, locale)}`;
  };
  const sitText = t(situation === "current" ? "m1.f.current" : "m1.f.projected").toLowerCase();

  const view = (y: number | null): View => {
    const all = Object.keys(names);
    const cells: Record<string, Cell | null> = {};
    const m = measures.find((x) => x.id === yearMeasure);
    const svNotes = {
      datasets: acuteLayer ? ACUTE_DATASETS : (m?.datasets ?? []),
      periodNote: acuteLayer ? t("m1.sv.acutePeriod") : t("m1.sv.measurePeriod"),
      validityNote: acuteLayer ? t("m1.sv.acuteValidity") : fill(t("m1.sv.measureValidity"), { stale: m?.stale_after_days ?? "–", expire: m?.expire_after_days ?? "–" }),
    };
    if (layer.kind === "phase") {
      for (const c of all) cells[c] = acuteCell(ov, c, y, situation, (a) => a.highest_area_phase, withPartial);
      return {
        title: `${lName("ch_area_phase")} (${sitText}), ${yLabel(y)} · ${t("m1.ly.contextOnly")}`,
        cells,
        cls: (c) => (cells[c] ? `m1-ipc${cells[c]!.v}` : null),
        legendTitle: lName("ch_area_phase"),
        legend: [
          ...(["1", "2", "3", "4"] as const).map((p) => ({ cls: `m1-ipc${p}`, label: phName(p) })),
          { cls: "m1-ipc5", label: t("m1.ph.area5") },
          { cls: "hatch", label: t("m1.ph.noAnalysis") },
        ],
        notes: [t("m1.ly.areaWarn"), t("m1.ph.areaNote")],
        fmt: (c) => (c.v === 5 ? t("m1.ph.area5") : phName(String(c.v) as PhaseKey)),
        ...svNotes,
      };
    }
    if (layer.kind === "symbols") {
      for (const c of all) cells[c] = acuteCell(ov, c, y, situation, (a) => phaseValue(a, phase, "people"), withPartial);
      const max = Math.max(0, ...all.map((c) => cells[c]?.v ?? 0));
      const r = (v: number) => (max > 0 && v > 0 ? Math.max(2.5, SYMBOL_MAX_R * Math.sqrt(v / max)) : 0);
      const symbols = Object.fromEntries(all.flatMap((c) => (cells[c] && cells[c]!.v > 0 ? [[c, r(cells[c]!.v)]] : [])));
      const refs = max > 0 ? [max, max / 4, max / 16].map(nice) : [];
      const legendScale = 22 / SYMBOL_MAX_R;
      return {
        title: `${phName(phase)}: ${t("m1.br.people").toLowerCase()} (${sitText}), ${yLabel(y)}`,
        cells,
        cls: (c) => (cells[c] ? "m1-has-analysis" : null),
        symbols,
        legendTitle: `${phName(phase)} · ${t("m1.br.people").toLowerCase()}`,
        legend: [
          ...refs.map((v) => ({ cls: "circle", label: fmtInt(v, locale), r: Math.max(3, r(v) * legendScale) })),
          { cls: "m1-has-analysis", label: t("m1.ph.hasAnalysis") },
          { cls: "hatch", label: t("m1.ph.noAnalysis") },
        ],
        notes: [t("m1.ph.sym"), t("m1.ph.rule")],
        fmt: (c) => fmtInt(c.v, locale),
        ...svNotes,
      };
    }
    if (layer.kind === "coverage") {
      const cls: Record<string, string> = {};
      for (const c of all) {
        const cv = coverageOf(ov, c, y);
        // the coverage layer shows every analysis, partial ones included: coverage is what it maps
        cells[c] = cv ? { ...acuteCell(ov, c, y, cv.analysis.situation, () => COVERAGE_CLASSES.indexOf(cv.cls), true)!, analysis: cv.analysis } : null;
        if (cv) cls[c] = `m1-cov-${cv.cls}`;
      }
      return {
        title: `${lName("coverage")}, ${yLabel(y)}`,
        cells,
        cls: (c) => cls[c] ?? null,
        legendTitle: lName("coverage"),
        legend: [...COVERAGE_CLASSES.map((k) => ({ cls: `m1-cov-${k}`, label: t(`m1.cv.${k}` as MessageKey) })), { cls: "hatch", label: t("m1.cv.none") }],
        notes: [t("m1.cv.note")],
        fmt: (c) => t(`m1.cv.${COVERAGE_CLASSES[c.v]}` as MessageKey),
        ...svNotes,
      };
    }
    if (layer.kind === "change") {
      const unit = pageMeasure.unit;
      const [small, large] = changeThresholds(unit);
      const base = cmpShown;
      for (const c of all) {
        const now = cellFor(ov, pageMeasure.id, c, y, situation, withPartial);
        const then = base === null ? null : cellFor(ov, pageMeasure.id, c, base, situation, withPartial);
        const d = changeOf(unit, now, then);
        cells[c] = d === null || !now ? null : { ...now, v: d, p: `${then!.p} → ${now.p}` };
      }
      const worse = pageMeasure.worse === "up";
      const unitText = unit === "persons" ? "%" : unit.startsWith("PPP$") ? "PPP$" : "pp";
      const f = (v: number) => `${v > 0 ? "+" : ""}${fmtNumber(v, locale, unit.startsWith("PPP$") ? 2 : 1)}${unitText === "PPP$" ? " PPP$" : unitText === "%" ? "%" : " pp"}`;
      const labels = worse
        ? ["m1.cg.legendBetter", "m1.cg.legendBetterSmall", "m1.cg.legendLittle", "m1.cg.legendWorseSmall", "m1.cg.legendWorse"]
        : ["m1.cg.legendFall", "m1.cg.legendFallSmall", "m1.cg.legendLittle", "m1.cg.legendRiseSmall", "m1.cg.legendRise"];
      return {
        title: base === null ? `${lName("change")}` : fill(t("m1.cg.title"), { measure: mName(pageMeasure.id), from: String(base), to: yLabel(y) }),
        cells,
        cls: (c) => (cells[c] ? DIVERGING[divergingIndex(cells[c]!.v, [small, large])] : null),
        legendTitle: `${mName(pageMeasure.id)} · ${unitText}`,
        legend: [...DIVERGING.map((cl, i) => ({ cls: cl, label: t(labels[i] as MessageKey) })), { cls: "hatch", label: t("m1.k.noValue") }],
        notes: [base === null ? t("m1.cg.needCmp") : fill(t("m1.cg.basis"), { unit: unitText, small: String(small), large: String(large) })],
        fmt: (c) => f(c.v),
        ...svNotes,
      };
    }
    // choropleths: a measure, or the share of the population analysed in a phase
    if (layer.id === "acute_share") {
      const breaks = phase === "3+" ? (measures.find((x) => x.id === "acute_fi_phase3plus_share")?.breaks ?? PHASE_SHARE_BREAKS["3+"]) : PHASE_SHARE_BREAKS[phase];
      for (const c of all) cells[c] = acuteCell(ov, c, y, situation, (a) => phaseValue(a, phase, "share"), withPartial);
      return {
        title: `${phName(phase)}: ${t("m1.br.share")} (${sitText}), ${yLabel(y)}`,
        cells,
        cls: (c) => (cells[c] ? `map-s${classIndex(cells[c]!.v, breaks) + 1}` : null),
        legendTitle: `${phName(phase)} · % ${t("fs.shareAnalysed")}`,
        legend: [...bandLabels(breaks, locale).map((b, k) => ({ cls: `map-s${k + 1}`, label: `${b}%` })), { cls: "hatch", label: t("m1.ph.noAnalysis") }],
        notes: [t("m1.basis.hub"), t("m1.ph.rule")],
        fmt: (c) => fmtShare(c.v, locale),
        ...svNotes,
      };
    }
    const mm = m!;
    for (const c of all) cells[c] = cellFor(ov, mm.id, c, y, situation, withPartial);
    const f = fmtFor(mm.id);
    return {
      title: `${lName(layer.id)}, ${yLabel(y)}`,
      cells,
      cls: (c) => (cells[c] ? `map-s${classIndex(cells[c]!.v, mm.breaks) + 1}` : null),
      legendTitle: `${mName(mm.id)} · ${mm.unit}`,
      legend: [...bandLabels(mm.breaks, locale).map((b, k) => ({ cls: `map-s${k + 1}`, label: b })), { cls: "hatch", label: t("m1.k.noValue") }],
      notes: [t(`m1.basis.${mm.basis}` as MessageKey)],
      fmt: (c) => f(c.v, c.flags),
      ...svNotes,
    };
  };

  const A = view(yearShown);
  // acute layers: countries whose only analysis covers part of the country are hidden unless included
  const partialOnly = (c: string) =>
    acuteLayer && layer.kind !== "coverage" && !withPartial && !A.cells[c] && !!acuteCell(ov, c, yearShown, situation, () => 1, true);
  const hiddenN = Object.keys(names).filter(partialOnly).length;
  const B = side && cmpShown !== null && layer.kind !== "change" ? view(cmpShown) : null;
  const withValue = Object.values(A.cells).filter(Boolean).length;
  const label = (v: View) => (c: string) => `${names[c] ?? c}: ${v.cells[c] ? `${v.fmt(v.cells[c]!)} (${per(v.cells[c]!)})` : v === A && partialOnly(c) ? t("m1.k.partialOnly") : t("m1.k.noValue")}`;
  function tipFor(v: View, c: string) {
    const cell = v.cells[c];
    if (!cell) return <div className="muted">{layer.kind === "coverage" ? t("m1.cv.none") : partialOnly(c) ? t("m1.k.partialOnly") : t("m1.k.noValue")}</div>;
    const a = cell.analysis;
    const fresh = !acuteLayer ? ov.freshness[yearMeasure]?.[c] : undefined;
    return (
      <>
        <div>
          <strong>{v.fmt(cell)}</strong> <span className="muted">· {per(cell)}</span>
        </div>
        {a && layer.kind !== "symbols" && a.phase3plus !== undefined ? (
          <div className="muted">
            {fmtInt(a.phase3plus, locale)} {t("m1.map.persons")}
            {a.share_phase3plus_pct !== undefined ? ` (${fmtShare(a.share_phase3plus_pct, locale)})` : ""}
          </div>
        ) : null}
        {a?.population_analysed !== undefined ? (
          <div className="muted">
            {fmtInt(a.population_analysed, locale)} {t("m1.map.analysed")}
            {a.analysed_share_of_national_pct !== undefined ? ` · ${fmtCoverage(a.analysed_share_of_national_pct, locale)} ${t("fs.ofNational")}` : ""}
          </div>
        ) : null}
        {a?.areas_by_phase && (layer.kind === "phase" || layer.kind === "coverage") ? (
          <div className="muted">
            {t("m1.ph.areas")}: {(["1", "2", "3", "4", "5"] as const).map((p) => `${p}: ${a.areas_by_phase?.[p] ?? 0}`).join(" · ")}
            <div>{a.famine_areas ? fill(t("m1.ph.famineAreas"), { n: a.famine_areas }) : t("m1.ph.noFamine")}</div>
          </div>
        ) : null}
        {a?.phases?.["5"] && layer.kind !== "coverage" ? <div className="muted">{fill(t("m1.ph.catastrophe"), { n: fmtInt(a.phases["5"], locale) })}</div> : null}
        {cell.system ? (
          <div className="muted">
            {cell.system}
            {a?.analysis_cycle ? ` · ${a.analysis_cycle}` : ""}
          </div>
        ) : null}
        <div className="small muted">
          {t("m1.sv.source")}: {v.datasets.join(", ")}
        </div>
        {fresh ? <div className="small muted">{t("m1.k.validity")}: {fresh}</div> : null}
        {cell.validity ? <div className={inForce(cell.validity) ? "small" : "small m1-warn"}>{t(`m1.va.${cell.validity}` as MessageKey)}</div> : null}
        {cell.coverage && cell.coverage !== "full" ? <div className="m1-warn">{t(`m1.co.${cell.coverage}` as MessageKey)}</div> : null}
        {layer.kind === "phase" ? <div className="small m1-warn">{t("m1.ly.contextOnly")}</div> : null}
        {cell.flags.includes("below_threshold") ? <div className="m1-warn">{t("fs.below")}</div> : null}
      </>
    );
  }
  const exportNotes = (v: View) => [
    // a context layer's warning is printed into every export, first
    ...(layer.kind === "phase" ? [`${t("m1.ly.contextOnly")}. ${t("m1.ly.areaWarn")}`] : []),
    ...v.notes,
    fill(t("m1.map.exportSource"), { source: v.datasets.join(", ") || "–", date: fmtDate(ov.as_of, locale) }),
    `${t("m1.sv.period")}: ${v.periodNote} ${t("m1.sv.validity")}: ${v.validityNote}`,
  ];
  const mapFor = (v: View, y: number | null, compact: boolean) => (
    <M1Map
      title={v.title}
      subtitle={members ? fill(t("m1.map.dim"), { group: groupName }) : undefined}
      fillClass={v.cls}
      symbols={v.symbols}
      names={names}
      selected={iso3}
      members={members}
      hrefFor={hrefFor}
      label={label(v)}
      tipBody={(c) => tipFor(v, c)}
      legendTitle={v.legendTitle}
      legend={v.legend}
      legendNotes={v.notes.map((n, i) => (
        <p key={i} className="small muted">
          {n}
        </p>
      ))}
      exportNotes={exportNotes(v)}
      exportName={`m1_${layer.id}${layer.phased ? `_phase${phase.replace("+", "plus")}` : ""}_${y ?? "latest"}`}
      disclaimer={t("map.disclaimer")}
      compact={compact}
      aside={compact ? undefined : focus(v.cells[iso3] ?? null, v.fmt, sameAsIndicator, v === A && partialOnly(iso3) ? t("m1.k.partialOnly") : undefined)}
    />
  );

  // slider: years ascending, then "latest" at the right end
  const stops: (number | null)[] = [...years, null];
  const at = Math.max(0, stops.indexOf(yearShown));
  const rows = Object.entries(A.cells)
    .filter((e): e is [string, Cell] => e[1] !== null)
    .sort((a, b) => b[1].v - a[1].v);
  const csv = () =>
    toCsv([
      ["iso3", "country", "layer", "phase", "value", "period", "validity", "coverage", "analysed_share_of_national_pct", "flags", "system", "datasets", "in_group", "note"],
      ...rows.map(([c, v]) => [c, names[c], layer.id, layer.phased ? phase : "", v.v, v.p, v.validity ?? "", v.coverage ?? "", v.analysedShareOfNational ?? "", v.flags.join(";"), v.system ?? "", A.datasets.join(";"), members?.has(c) ? groupName : "", layer.kind === "phase" ? t("m1.ly.contextOnly") : ""]),
    ]);

  return (
    <>
      <div className="m1-maptools" role="group" aria-label={t("m1.ly.label")}>
        <div className="field">
          <label htmlFor={`${uid}-ly`}>{t("m1.ly.label")}</label>
          <select id={`${uid}-ly`} value={layer.id} onChange={(e) => setLayerId(e.target.value)}>
            {(["acute", "food_access", "nutrition", "diet_cost", "context"] as const).map((g) => (
              <optgroup key={g} label={t(`m1.ly.group.${g}` as MessageKey)}>
                {LAYERS.filter((l) => l.group === g).map((l) => (
                  <option key={l.id} value={l.id}>
                    {lName(l.id)}
                  </option>
                ))}
              </optgroup>
            ))}
          </select>
        </div>
        {layer.phased ? (
          <div className="field">
            <label htmlFor={`${uid}-ph`}>{t("m1.ly.phase")}</label>
            <select id={`${uid}-ph`} value={phase} onChange={(e) => setPhase(e.target.value as PhaseKey)}>
              {PHASE_KEYS.map((p) => (
                <option key={p} value={p}>
                  {phName(p)}
                </option>
              ))}
            </select>
          </div>
        ) : null}
        {acuteLayer && layer.kind !== "coverage" ? (
          <fieldset className="field m1-seg-field">
            <legend>{t("m1.f.type")}</legend>
            <div className="seg" role="group">
              {(["current", "projected"] as const).map((s) => (
                <button key={s} type="button" className="seg__btn" aria-pressed={situation === s} onClick={() => setSituation(s)}>
                  {t(s === "current" ? "m1.f.current" : "m1.f.projected")}
                </button>
              ))}
            </div>
          </fieldset>
        ) : null}
        <div className="field m1-slider">
          <label htmlFor={`${uid}-yr`}>
            {t("m1.ly.year")}: <strong>{yearShown ?? t("m1.ly.latest")}</strong>
          </label>
          <input
            id={`${uid}-yr`}
            type="range"
            min={0}
            max={Math.max(0, stops.length - 1)}
            step={1}
            value={at}
            onChange={(e) => setYear(stops[Number(e.target.value)] ?? null)}
            aria-valuetext={yearShown === null ? t("m1.ly.latest") : String(yearShown)}
            aria-describedby={`${uid}-yh`}
            disabled={!years.length}
          />
          <span className="m1-slider__ends small muted" aria-hidden="true">
            <span>{years[0] ?? "–"}</span>
            <span>{t("m1.ly.latest")}</span>
          </span>
        </div>
        <div className="field">
          <label htmlFor={`${uid}-cmp`}>{t("m1.ly.cmp")}</label>
          <select id={`${uid}-cmp`} value={cmpShown ?? ""} onChange={(e) => setCmp(e.target.value ? Number(e.target.value) : null)}>
            <option value="">{t("m1.ly.cmpNone")}</option>
            {[...cmpYears].reverse().map((y) => (
              <option key={y} value={y}>
                {y}
              </option>
            ))}
          </select>
        </div>
        <label className="m1-check small">
          <input type="checkbox" checked={side} onChange={(e) => setSide(e.target.checked)} disabled={cmpShown === null || layer.kind === "change"} /> {t("m1.ly.side")}
        </label>
      </div>
      {acuteLayer ? <p className="small muted m1-layer-order">{t("m1.ly.order")}</p> : null}
      {layer.kind === "phase" ? (
        <p className="small m1-layer-warn" role="note">
          <strong>{t("m1.ly.contextOnly")}.</strong> {t("m1.ly.areaWarn")}
        </p>
      ) : null}
      <p className="small muted" id={`${uid}-yh`}>
        {t("m1.ly.sliderHint")} {t("m1.map.hint")} {members ? fill(t("m1.map.dim"), { group: groupName }) : null} {fill(t("m1.map.withValue"), { n: withValue })}.{hiddenN ? ` ${fill(t("m1.map.partialHidden"), { n: hiddenN })}` : ""}
        {side && (cmpShown === null || layer.kind === "change") ? ` ${t("m1.ly.sideOff")}` : ""}
      </p>
      {B ? (
        <div className="m1-maps-side">
          {mapFor(A, yearShown, true)}
          {mapFor(B, cmpShown, true)}
        </div>
      ) : (
        mapFor(A, yearShown, false)
      )}
      <div className="m1-sv small">
        <p>
          <strong>{t("m1.sv.title")}.</strong> {t("m1.sv.source")}:{" "}
          {A.datasets.length
            ? A.datasets.map((d) => (
                <code key={d} className="m1-code">
                  {d}
                </code>
              ))
            : "–"}{" "}
          · {t("m1.sv.period")}: {A.periodNote} · {t("m1.sv.validity")}: {A.validityNote}{" "}
          <Link href="/sources">{t("m1.mt.sourcesLink")}</Link>
        </p>
      </div>
      <TableTwin summary={t("m1.map.table")}>
        <table className="data data--compact">
          <caption className="visually-hidden">{A.title}</caption>
          <thead>
            <tr>
              <th scope="col">{t("m1.f.country")}</th>
              <th scope="col">{A.legendTitle}</th>
              <th scope="col">{t("fs.period")}</th>
              <th scope="col">{t("m1.k.validity")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(([c, v]) => (
              <tr key={c} className={c === iso3 ? "m1-row--sel" : undefined}>
                <th scope="row">
                  <Link href={hrefFor(c)} scroll={false}>
                    {names[c]}
                  </Link>
                  {members?.has(c) ? <span className="small muted"> · {groupName}</span> : null}
                </th>
                <td>{A.fmt(v)}</td>
                <td>{per(v)}</td>
                <td className="small">
                  {v.validity ? t(`m1.va.${v.validity}` as MessageKey) : null}
                  {v.coverage && v.coverage !== "full" ? ` · ${t(`m1.co.${v.coverage}` as MessageKey)}` : null}
                  {acuteLayer || !ov.freshness[yearMeasure]?.[c] ? null : <StatusChip kind="freshness" value={ov.freshness[yearMeasure][c]} locale={locale} />}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableTwin>
      <p>
        <CsvButton name={`m1_${layer.id}_${yearShown ?? "latest"}.csv`} csv={csv} label={t("m1.map.csv")} />
      </p>
    </>
  );
}

/** A round reference value for the symbol legend (1, 2 or 5 times a power of ten, at or below v). */
function nice(v: number): number {
  if (v <= 0) return 0;
  const p = 10 ** Math.floor(Math.log10(v));
  const m = v / p;
  return (m >= 5 ? 5 : m >= 2 ? 2 : 1) * p;
}
