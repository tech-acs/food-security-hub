"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useId, useMemo, useRef, useState, useTransition, type ReactNode } from "react";
import { useI18n } from "@/components/Providers";
import { CountryGroupOptions } from "@/components/CountryGroupOptions";
import { StatusChip, Tag } from "@/components/StatusChip";
import { findGroup, type GroupCategoryOption } from "@/lib/country-groups";
import { fmtCoverage, fmtDate, fmtInt, fmtMonth, fmtNumber, fmtShare } from "@/lib/format";
import { placeName, type MessageKey } from "@/lib/i18n";
import { bandLabels } from "@/lib/map-layers";
import {
  cellFor,
  changeSignificance,
  comparable,
  coverageCode,
  DEFAULT_MEASURE,
  earlierPoint,
  ended,
  acuteHeadline,
  acuteLead,
  fill,
  inForce,
  similarKey,
  isAcute,
  m1Href,
  median,
  periodDays,
  tone,
  toCsv,
  yearsOf,
  type Cell,
  type M1Finding,
  type M1Overview,
  type M1Pt,
  type PhaseKey,
  type Situation,
} from "@/lib/m1";
import type { ConflictViolenceType, FoodSecuritySummary, FsAnalysis } from "@/lib/types";
import { AcuteColumns, Dumbbell, RankedBars, type PairRow, type RankRow } from "./CompareCharts";
import { CsvButton, TableTwin } from "./chartKit";
import { AcuteBreakdown } from "./AcuteBreakdown";
import { ConflictChart } from "./ConflictChart";
import { M1BriefBox } from "./M1BriefBox";
import { AcuteCounts } from "./AcuteCounts";
import { M1MapSection } from "./M1MapSection";
import { GroupEstimateNote, Heatmap, RegionalTrends, Scatter, SmallMaps, type PatternProps } from "./Patterns";
import { PhaseChanges, PhaseHistory } from "./PhaseHistory";
import { FewsNet, fewsRangeText } from "./FewsNet";
import { HouseholdSurveys } from "./HouseholdSurveys";
import { NutritionGroups } from "./NutritionGroups";
import { SdgProgress } from "./SdgProgress";
import { SubnationalMap } from "./SubnationalMap";
import { SourceNotices, useSourceNotices } from "./SourceNotices";
import { InfoTip, Sparkline } from "./Sparkline";
import { TrendChart } from "./TrendChart";

const SECTIONS = ["summary", "map", "acute", "conflict", "access", "nutrition", "diets", "compare", "patterns", "sdg", "interp", "methods"] as const;
const SIG_ICON = { significant: "◆", within_uncertainty: "≈", not_tested: "–" } as const;
const VIOLENCE_TYPES: ConflictViolenceType[] = ["state_based", "non_state", "one_sided"];
type SectionId = (typeof SECTIONS)[number];
const TILES = ["undernourishment_prevalence", "fies_moderate_severe_prevalence", "stunting_prevalence_modelled", "wasting_prevalence", "healthy_diet_unaffordable_pct"];
const TIMELINE_COLUMNS = 16;
/** A change smaller than this (percentage points) reads "little change" in the tiles; the findings use 2 points. */
const TILE_MIN_PP = 1;

export function M1Dashboard({
  overview: ov,
  summary: sm,
  iso3,
  group,
  groups,
  init,
  errors,
  children,
}: {
  overview: M1Overview | null;
  summary: FoodSecuritySummary | null;
  iso3: string;
  group: string;
  groups: GroupCategoryOption[] | null;
  init: { measure: string; year: number | null; situation: Situation; partial: boolean; layer: string | null; phase: string | null; cmp: number | null; layer2?: string | null };
  errors: ReactNode;
  /** Server-rendered technical detail for section 10 (product outputs, coverage, module documentation). */
  children: ReactNode;
}) {
  const { locale, t } = useI18n();
  const uid = useId().replace(/:/g, "");
  const router = useRouter();
  const [pending, start] = useTransition();
  const measures = useMemo(() => ov?.measures ?? [], [ov]);
  const [measure, setMeasure] = useState(measures.some((m) => m.id === init.measure) ? init.measure : DEFAULT_MEASURE);
  const [situation, setSituation] = useState<Situation>(init.situation);
  const [year, setYear] = useState<number | null>(init.year);
  // partial-coverage CH/IPC analyses stay out of the map and the comparisons unless the reader includes them
  const [withPartial, setWithPartial] = useState(init.partial);
  const m = measures.find((x) => x.id === measure) ?? measures[0];
  const years = useMemo(() => (ov && m ? yearsOf(ov, m.id, situation) : []), [ov, m, situation]);
  const yearShown = year !== null && years.includes(year) ? year : null;
  type MapState = { layer: string; phase: PhaseKey; cmp: number | null; layer2: string | null };
  const [mapState, setMapState] = useState<MapState>({ layer: init.layer ?? "acute_share", phase: (init.phase as PhaseKey) ?? "3+", cmp: init.cmp, layer2: init.layer2 ?? null });
  const onMapState = useCallback((s: MapState) => setMapState(s), []);
  // a summary card selects its indicator: the filter bar, the map layer and the comparison follow
  const [picked, setPicked] = useState<string | null>(null);
  const pick = (id: string) => {
    setMeasure(id);
    setPicked(id);
    window.dispatchEvent(new CustomEvent("m1:layer", { detail: id === "acute_fi_phase3plus_share" ? { layer: "acute_share", phase: "3+", scroll: false } : { layer: id, scroll: false } }));
  };
  const q = { country: iso3, group, measure, year: yearShown, situation, partial: withPartial, ...mapState };

  // While a country or group change is loading, the URL is left to that navigation: replacing it now would cancel
  // the navigation (the new group was lost when the year changed straight after it). Once it lands, this runs
  // again with the new group and the year chosen meanwhile.
  useEffect(() => {
    if (pending) return;
    window.history.replaceState(null, "", m1Href({ country: iso3, group, measure, year: yearShown, situation, partial: withPartial, ...mapState }));
  }, [pending, iso3, group, measure, yearShown, situation, withPartial, mapState]);

  const names = useMemo(() => Object.fromEntries((ov?.countries ?? []).map((c) => [c.iso3, placeName(locale, c.name_en, c.name_fr)])), [ov, locale]);
  const countryList = useMemo(() => Object.entries(names).sort((a, b) => a[1].localeCompare(b[1], locale)), [names, locale]);
  const grp = findGroup(groups, group);
  const groupName = grp?.name ?? group;
  const members = useMemo(() => (grp && group !== "africa" ? new Set(grp.members) : null), [grp, group]);
  const memberList = grp?.members ?? Object.keys(names);
  const name = names[iso3] ?? iso3;
  const [notices, updateNotice] = useSourceNotices(iso3, sm?.notices);
  const mName = (id: string) => t(`m1.m.${id}` as MessageKey);
  // the URL of a navigation is built from the filters as they are when it runs, so a year or switch changed while
  // a country or group change is still loading is not lost (the effect above then writes the URL again)
  const qRef = useRef(q);
  useEffect(() => {
    qRef.current = q;
  });
  const go = (next: Partial<typeof q>) => start(() => router.push(m1Href({ ...qRef.current, ...next }), { scroll: false }));
  const hrefFor = (c: string) => m1Href({ ...q, country: c });

  /** A value in its unit; FAO "<2.5" (flag below_threshold) reads "below 2.5". */
  const fmtFor =
    (id: string) =>
    (v: number, flags?: string[]): string => {
      const unit = measures.find((x) => x.id === id)?.unit ?? "%";
      const below = flags?.includes("below_threshold") ? `${t("fs.below")} ` : "";
      if (unit === "persons") return `${below}${fmtInt(v, locale)}`;
      if (id === "acute_fi_phase3plus_share") return `${below}${fmtShare(v, locale)}`;
      if (unit.startsWith("PPP$")) return `${below}${fmtNumber(v, locale, 2)} PPP$`;
      return `${below}${fmtNumber(v, locale, 1)}%`;
    };
  const periodText = (c: Cell) => {
    if (!c.p.includes("/")) return c.p;
    const [s, e] = c.p.split("/");
    return `${fmtMonth(s, locale)} – ${fmtMonth(e, locale)}`;
  };
  const cells = useMemo(() => {
    const out: Record<string, Cell | null> = {};
    if (ov && m) for (const c of Object.keys(names)) out[c] = cellFor(ov, m.id, c, yearShown, situation, withPartial);
    return out;
  }, [ov, m, names, yearShown, situation, withPartial]);
  const ranked = (grp?.members ?? Object.keys(names)).filter((c) => cells[c]).sort((a, b) => cells[b]!.v - cells[a]!.v);
  const rankOf = ranked.indexOf(iso3);
  const series = (id: string): M1Pt[] => sm?.series?.[id] ?? [];

  // ------------------------------------------------------------------ 1. filters
  const filters = (
    <div className="filters m1-filters" role="search" aria-label={t("m1.f.label")} aria-busy={pending}>
      <div className="field">
        <label htmlFor={`${uid}-c`}>{t("m1.f.country")}</label>
        <select id={`${uid}-c`} value={iso3} onChange={(e) => go({ country: e.target.value })}>
          {countryList.map(([c, n]) => (
            <option key={c} value={c}>
              {n}
            </option>
          ))}
        </select>
      </div>
      <div className="field">
        <label htmlFor={`${uid}-g`}>{t("m1.f.group")}</label>
        <select id={`${uid}-g`} value={group} onChange={(e) => go({ group: e.target.value })} disabled={!groups} aria-describedby={`${uid}-gn`}>
          {groups ? <CountryGroupOptions cats={groups} /> : <option value="africa">{t("grp.unavailable")}</option>}
        </select>
      </div>
      <div className="field">
        <label htmlFor={`${uid}-l`}>{t("m1.f.level")}</label>
        <select
          id={`${uid}-l`}
          value="national"
          aria-describedby={`${uid}-ln`}
          onChange={(e) => {
            // the admin-1 view is the subnational map in section 4: the filter takes the reader there
            if (e.target.value === "admin1") document.getElementById("m1-subnational")?.scrollIntoView({ behavior: "smooth", block: "start" });
          }}
        >
          <option value="national">{t("m1.f.national")}</option>
          <option value="admin1">{t("m1.f.admin1")}</option>
        </select>
      </div>
      <div className="field">
        <label htmlFor={`${uid}-m`}>{t("m1.f.indicator")}</label>
        <select id={`${uid}-m`} value={measure} onChange={(e) => setMeasure(e.target.value)}>
          {(["acute", "food_access", "nutrition", "diet_cost"] as const).map((d) => (
            <optgroup key={d} label={t(`m1.domain.${d}` as MessageKey)}>
              {measures
                .filter((x) => x.domain === d)
                .map((x) => (
                  <option key={x.id} value={x.id}>
                    {mName(x.id)}
                  </option>
                ))}
            </optgroup>
          ))}
        </select>
      </div>
      <div className="field">
        <label htmlFor={`${uid}-y`}>{t("m1.f.period")}</label>
        <select id={`${uid}-y`} value={yearShown ?? ""} onChange={(e) => setYear(e.target.value ? Number(e.target.value) : null)}>
          <option value="">{t("m1.f.latest")}</option>
          {years.map((y) => (
            <option key={y} value={y}>
              {y}
            </option>
          ))}
        </select>
      </div>
      <fieldset className="field m1-seg-field" disabled={!isAcute(measure)}>
        <legend>{t("m1.f.type")}</legend>
        <div className="seg" role="group">
          {(["current", "projected"] as const).map((s) => (
            <button key={s} type="button" className="seg__btn" aria-pressed={situation === s} onClick={() => setSituation(s)} disabled={!isAcute(measure)}>
              {t(s === "current" ? "m1.f.current" : "m1.f.projected")}
            </button>
          ))}
        </div>
      </fieldset>
      <label className="m1-check small m1-filters__check">
        <input type="checkbox" checked={withPartial} onChange={(e) => setWithPartial(e.target.checked)} aria-describedby={`${uid}-pn`} /> {t("m1.f.partial")}
      </label>
    </div>
  );
  const filterNotes = (
      <p className="small muted m1-filters__notes">
        <span id={`${uid}-gn`}>
          {grp ? (
            <>
              <strong>{grp.name}</strong> ({fmtInt(grp.count, locale)}) · {t("m1.f.groupNote")}
              {grp.note ? <span className="m1-warn"> {grp.note}</span> : null}
            </>
          ) : null}
        </span>{" "}
        <span id={`${uid}-ln`}>{t("m1.f.levelNote")}</span> {!isAcute(measure) ? t("m1.f.typeNote") : null} <span id={`${uid}-pn`}>{t(withPartial ? "m1.f.partialOn" : "m1.f.partialNote")}</span>
        {pending ? (
          <span role="status" className="m1-pending">
            {" "}
            {t("m1.f.loading")}
          </span>
        ) : null}
      </p>
  );

  // ------------------------------------------------------------------ 2. executive summary
  const acute = sm?.acute_fi_situation;
  const ao = acute?.eligible ? acute.outputs : null;
  const freshness = (id: string) => ov?.freshness?.[id]?.[iso3];
  const findings = sm?.findings;
  const missing = (findings?.items.find((i) => i.code === "missing")?.params.measures as string[] | undefined) ?? [];
  // why a measure has no value for this country, from what the Hub holds
  const whyMissing = (id: string): string => {
    const dom = measures.find((x) => x.id === id)?.domain;
    if (dom === "acute") return t(ov?.acute[iso3]?.analyses.length ? "m1.k.why.acutePartial" : "m1.k.why.acuteNone");
    return t(`m1.k.why.${dom === "food_access" || dom === "nutrition" || dom === "diet_cost" ? dom : "other"}` as MessageKey);
  };
  const span2 = (a: { period_start: string; period_end: string }) => `${fmtMonth(a.period_start, locale)} – ${fmtMonth(a.period_end, locale)}`;
  // The three attributes of an assessment, kept apart: what it is, whether its reference period applies today,
  // and how much of the country it covers.
  const attrs = (a: FsAnalysis) => (
    <>
      <Tag>{t(`m1.at.${a.assessment_type ?? (a.situation === "current" ? "current_analysis" : "projection")}` as MessageKey)}</Tag>{" "}
      {a.validity ? (
        <StatusChip kind="freshness" value={inForce(a.validity) ? "current" : ended(a.validity) ? "stale" : "unknown"} locale={locale} label={t(`m1.va.${a.validity}` as MessageKey)} />
      ) : null}{" "}
      {a.coverage ? (
        <Tag flag={a.coverage !== "full"}>
          {t(`m1.co.${a.coverage}` as MessageKey)}
          {a.analysed_share_of_national_pct !== undefined ? ` · ${fmtCoverage(a.analysed_share_of_national_pct, locale)}` : ""}
        </Tag>
      ) : null}
    </>
  );
  const validLine = (() => {
    if (!ao || !ao.status) return null; // an API older than the validity policy says nothing about validity
    const people = (a: FsAnalysis) => fmtInt(a.phase3plus, locale);
    if (ao.status === "valid" && ao.valid_now) {
      const v = ao.valid_now;
      return fill(t("m1.k.inForce"), { type: t(`m1.at.${v.assessment_type ?? "current_analysis"}` as MessageKey).toLowerCase(), period: span2(v), people: people(v), share: fmtShare(v.share_phase3plus_pct, locale) });
    }
    const parts = [fill(t(ao.partial_now ? "m1.k.noValidUsual" : ao.current.coverage === "partial" ? "m1.k.noValidPart" : "m1.k.noValid"), { people: people(ao.current), period: span2(ao.current) })];
    if (ao.projected) {
      parts.push(fill(t("m1.k.noValidProj"), { people: people(ao.projected), period: span2(ao.projected) }));
      parts.push(t(ended(ao.projected.validity) ? "m1.k.bothEnded" : inForce(ao.projected.validity) ? "m1.k.projRunning" : "m1.k.projAhead"));
    } else parts.push(t("m1.k.oneEnded"));
    const pn = ao.partial_now;
    if (pn) parts.push(fill(t("m1.k.partNow"), { type: t(`m1.at.${pn.assessment_type ?? "projection"}` as MessageKey).toLowerCase(), period: span2(pn), people: people(pn), analysed: fmtInt(pn.population_analysed, locale) }));
    return parts.join(" ");
  })();
  // the reference period's status in words: running until, starting on, or ended (how long ago)
  const asOf = (ov?.as_of ?? new Date().toISOString()).slice(0, 10);
  const expiry = (a: Pick<FsAnalysis, "period_start" | "period_end" | "situation" | "assessment_type">) => {
    const d = periodDays(a, asOf);
    const proj = (a.assessment_type ?? (a.situation === "current" ? "current_analysis" : "projection")) === "projection";
    if (d.toStart > 0) return { cls: "m1-exp--ahead", text: fill(t("m1.ex.starts"), { date: fmtDate(a.period_start, locale), n: fmtInt(d.toStart, locale) }) };
    if (d.toEnd >= 0) return { cls: "m1-exp--live", text: fill(t("m1.ex.until"), { date: fmtDate(a.period_end, locale), n: fmtInt(d.toEnd, locale) }) };
    return { cls: "m1-exp--ended", text: fill(t(proj ? "m1.ex.expired" : "m1.ex.ended"), { date: fmtDate(a.period_end, locale), n: fmtInt(-d.toEnd, locale) }) };
  };
  const expiryEl = (a: FsAnalysis) => {
    const e = expiry(a);
    return <span className={`m1-exp ${e.cls}`}>{e.text}</span>;
  };
  const acutePts = (sm?.assessment_timeline.outputs?.periods ?? []).filter((a) => a.situation === "current" && a.phase3plus !== null && a.coverage !== "partial").map((a) => ({ y: Number(a.period_start.slice(0, 4)) + Number(a.period_start.slice(5, 7)) / 12, v: a.phase3plus! }));
  const pickButton = (id: string, label: string) => (
    <button type="button" className="m1-tile__pick" aria-pressed={measure === id} onClick={() => pick(id)} title={t("m1.k.pickHint")}>
      {label}
    </button>
  );
  // no CH/IPC assessment in force: FEWS NET's own assessment leads the card, and the CH/IPC history stays beneath it
  const fews = sm?.fews_net ?? null;
  const lead = acuteLead(ao?.status, !!ao, fews);
  // a projection in force heads the card once the latest current analysis has ended
  const head = ao ? acuteHeadline(ao) : null;
  const fewsEnds = fews ? expiry({ ...fews, situation: "current" }) : null;
  // the phase is an area's: Phase 5 of an area is Famine, never Catastrophe, which is said of people
  const areaPhase = (p: unknown) => t((p === 5 ? "m1.ph.area5" : `m1.ph.${p}`) as MessageKey);
  const monthSpan = (a: string, b: string) => (fmtMonth(a, locale) === fmtMonth(b, locale) ? fmtMonth(a, locale) : `${fmtMonth(a, locale)} – ${fmtMonth(b, locale)}`);
  const fewsLead =
    lead === "fews_net" && fews && fewsEnds ? (
      <div className="m1-fwlead">
        <p className="stat__label">{t("m1.fw.lead")}</p>
        <p className="stat__meta">
          <Tag flag>{t("m1.fw.leadTag")}</Tag>
        </p>
        <p className="m1-ref">
          <span className="m1-ref__k">{t("m1.k.refPeriod")}</span> {monthSpan(fews.period_start, fews.period_end)}
        </p>
        <p className={`stat__value${fews.highest_phase === null ? " m1-fwlead__range" : ""}`}>{fews.highest_phase === null && fews.people ? fewsRangeText(fews.people, locale, t) : areaPhase(fews.highest_phase)}</p>
        <p className="stat__meta">{t(fews.highest_phase === null ? "m1.fw.leadRange" : "m1.fw.leadPhase")}</p>
        <p className="stat__meta small">
          <span className={`m1-exp ${fewsEnds.cls}`}>{fewsEnds.text}</span>
        </p>
        <p className="stat__meta">
          {fews.highest_phase === null
            ? t("m1.fw.leadNoMap")
            : fews.people
              ? fill(t("m1.fw.leadPeople"), { month: fmtMonth(fews.people.month, locale), range: fewsRangeText(fews.people, locale, t) })
              : t("m1.fw.noPeople")}
        </p>
        <p className="stat__meta small">
          <a href="#m1-fews-net">{t("m1.fw.leadMore")}</a>
        </p>
      </div>
    ) : null;
  const summary = (
    <Section id="summary">
      <p className="small muted">{t("m1.k.pickNote")}</p>
      <p className="visually-hidden" aria-live="polite">
        {picked ? fill(t("m1.k.picked"), { measure: mName(picked) }) : ""}
      </p>
      <div className="stat-grid m1-tiles">
        <div className={`stat m1-tile${measure === "acute_fi_phase3plus_share" ? " m1-tile--sel" : ""}`}>
          {fewsLead}
          {fewsLead ? <p className="stat__meta">{t(ao ? "m1.fw.history" : "m1.fw.noHistory")}</p> : null}
          <p className="stat__label">{pickButton("acute_fi_phase3plus_share", fewsLead ? mName("acute_fi_phase3plus") : t("fs.phase3"))}</p>
          {ao && head ? (
            <>
              <p className="m1-ref">
                <span className="m1-ref__k">{t("m1.k.refPeriod")}</span> {span2(head.main)}
              </p>
              <p className="stat__value">
                {fmtInt(head.main.phase3plus, locale)} <InfoTip label={t("m1.k.ciLabel")}>{t("m1.k.ciAcute")}</InfoTip>
              </p>
              <p className="stat__meta">{fill(t("m1.k.ofAnalysed"), { v: fmtShare(head.main.share_phase3plus_pct, locale) })}</p>
              <Sparkline pts={acutePts} label={acutePts.length > 1 ? fill(t("m1.k.sparkAcute"), { n: acutePts.length }) : ""} />
              <p className="stat__meta">{attrs(head.main)}</p>
              <p className="stat__meta small">{expiryEl(head.main)}</p>
              {head.previous ? (
                <>
                  {head.change !== null ? (
                    <Delta d={head.change} text={`${head.change > 0 ? "+" : ""}${fmtInt(head.change, locale)}`} sub={fill(t("m1.k.changeFrom"), { p: span2(head.previous) })} tn={tone("up", head.change, 0.05 * (head.previous.phase3plus ?? 0))} />
                  ) : null}
                  <p className="stat__meta">{fill(t("m1.k.lastCurrent"), { people: fmtInt(head.previous.phase3plus, locale), period: span2(head.previous) })}</p>
                </>
              ) : ao.projected && ao.change_phase3plus !== null && !ended(ao.projected.validity) ? (
                <Delta d={ao.change_phase3plus} text={`${ao.change_phase3plus > 0 ? "+" : ""}${fmtInt(ao.change_phase3plus, locale)}`} sub={fill(t("m1.k.projectedTo"), { p: span2(ao.projected) })} tn={tone("up", ao.change_phase3plus, 0.05 * (ao.current.phase3plus ?? 0))} />
              ) : ao.projected ? (
                // an expired projection forecasts nothing: its figure is history, with no direction
                <p className="stat__meta">{fill(t("m1.k.projExpired"), { people: fmtInt(ao.projected.phase3plus, locale), period: span2(ao.projected) })}</p>
              ) : null}
              <p className="stat__meta small muted">{t("m1.k.latestEvidence")}</p>
            </>
          ) : (
            <>
              <p className="stat__meta">{t("m1.k.noValue")}</p>
              <p className="stat__meta">{t("fs.noAcute")}</p>
            </>
          )}
        </div>
        {TILES.map((id) => {
          const pts = series(id);
          const last = pts.at(-1);
          const prev = earlierPoint(pts);
          const f = fmtFor(id);
          const meas = measures.find((x) => x.id === id);
          const d = last && prev ? last.v - prev.v : null;
          const sig = changeSignificance(prev, last);
          const hasCi = last?.lo !== undefined && last?.hi !== undefined;
          return (
            <div key={id} className={`stat m1-tile${measure === id ? " m1-tile--sel" : ""}`}>
              <p className="stat__label">{pickButton(id, mName(id))}</p>
              {last ? (
                <>
                  <p className="m1-ref">
                    <span className="m1-ref__k">{t("m1.k.refPeriod")}</span> {last.p}
                  </p>
                  <p className="stat__value">
                    {f(last.v, last.f)}{" "}
                    <InfoTip label={t("m1.k.ciLabel")}>
                      {hasCi ? fill(t("m1.k.ci"), { lo: f(last.lo!), hi: f(last.hi!), p: last.p }) : t("m1.k.noCi")}
                    </InfoTip>
                  </p>
                  <Sparkline pts={pts} label={pts.length > 1 ? fill(t("m1.k.spark"), { from: f(pts[0].v, pts[0].f), fp: pts[0].p, to: f(last.v, last.f), tp: last.p }) : ""} />
                  {d !== null && prev ? (
                    <>
                      <Delta d={d} text={`${d > 0 ? "+" : ""}${fmtNumber(d, locale, 1)} pp`} sub={fill(t("m1.k.since"), { p: prev.p })} tn={tone(meas?.worse ?? null, d, TILE_MIN_PP)} />
                      <p className={`stat__meta small m1-sig m1-sig--${sig}`}>
                        <span aria-hidden="true">{SIG_ICON[sig]}</span> {t(`m1.sig.${sig}` as MessageKey)}
                      </p>
                    </>
                  ) : null}
                  <p className="stat__meta">{freshness(id) ? <StatusChip kind="freshness" value={freshness(id)!} locale={locale} /> : null}</p>
                </>
              ) : (
                <p className="stat__meta">{t("m1.k.noValue")}</p>
              )}
            </div>
          );
        })}
      </div>
      {validLine ? (
        <p className={`m1-validity${ao?.status === "valid" ? "" : " m1-validity--none"}`} role="note">
          {validLine}
        </p>
      ) : null}
      {sm?.availability ? (
        <p className="small muted">
          {sm.availability.latest_period
            ? fill(t("m1.av.line"), {
                published: sm.availability.source_published_at ? fmtDate(sm.availability.source_published_at, locale) : "–",
                imported: sm.availability.last_import_at ? fmtDate(sm.availability.last_import_at, locale) : "–",
                checked: sm.availability.last_checked_at ? fmtDate(sm.availability.last_checked_at, locale) : "–",
                period: `${fmtMonth(sm.availability.latest_period.start, locale)} – ${fmtMonth(sm.availability.latest_period.end, locale)}`,
              })
            : t("m1.av.none")}
        </p>
      ) : null}
      <SourceNotices notices={notices} kinds={["acute_food_insecurity"]} onChange={updateNotice} />
      {ov ? <AcuteCounts ov={ov} members={memberList} scope={groupName} withPartial={withPartial} year={yearShown} /> : null}
      {findings ? (
        <div className="m1-counts">
          {(["concern", "finding", "limitation"] as const).map((k) => (
            <a key={k} href="#m1-interp" className={`m1-count m1-count--${k}`}>
              <span className="m1-count__n">{fmtInt(findings.counts[k], locale)}</span> {t(k === "concern" ? "m1.k.concerns" : k === "finding" ? "m1.k.findings" : "m1.k.limitations")}
            </a>
          ))}
        </div>
      ) : null}
      {/* built from the data shown: each measure without a value gets its reason; "not loaded" lists only what the
          Hub does not hold for this country */}
      <div className="m1-gaps small">
        <p className="m1-gaps__line">
          <strong>{t("m1.k.gaps")}:</strong> {missing.length ? null : t("m1.k.gapsNone")}
        </p>
        {missing.length ? (
          <ul>
            {missing.map((id) => (
              <li key={id}>
                <strong>{mName(id)}</strong>: {whyMissing(id)}
              </li>
            ))}
          </ul>
        ) : null}
        <p className="m1-gaps__line">{t("m1.k.notLoaded")}</p>
        <ul>
          {!ov?.acute[iso3] ? <li>{t("m1.k.ipcNotLoaded")}</li> : null}
          <li>{t("m1.x.gap")}</li>
          <li>{t("m1.k.adm2NotLoaded")}</li>
        </ul>
        <p className="m1-gaps__line muted">{t("m1.f.levelNote")}</p>
      </div>
    </Section>
  );

  // ------------------------------------------------------------------ 3. map
  // The rank belongs to the indicator chosen above; it is shown only when the map layer shows that same value.
  const focus = (c: Cell | null, f: (c: Cell) => string, sameAsIndicator: boolean, emptyNote?: string) => (
    <div className="m1-map__focus">
      <p className="m1-map__focus-name">{name}</p>
      {c ? (
        <>
          <p className="m1-map__focus-value">{f(c)}</p>
          <p className="small muted">{periodText(c)}</p>
          {sameAsIndicator && rankOf >= 0 && m && cells[iso3] ? <p className="small">{fill(t("m1.map.rank"), { rank: rankOf + 1, n: ranked.length, group: groupName })} · {mName(m.id)}</p> : null}
          {c.validity ? <p className={`small${ended(c.validity) ? " m1-warn" : ""}`}>{t(`m1.va.${c.validity}` as MessageKey)}</p> : null}
          {c.coverage && c.coverage !== "full" ? <p className="small m1-warn">{t(`m1.co.${c.coverage}` as MessageKey)}</p> : null}
        </>
      ) : (
        <p className="small">{emptyNote ?? t("m1.k.noValue")}</p>
      )}
    </div>
  );
  const map =
    ov && m ? (
      <Section id="map">
        <M1MapSection
          ov={ov}
          measure={m}
          measures={measures}
          iso3={iso3}
          names={names}
          members={members}
          groupName={groupName}
          hrefFor={hrefFor}
          situation={situation}
          setSituation={setSituation}
          year={yearShown}
          init={{ layer: init.layer, phase: init.phase, cmp: init.cmp, layer2: init.layer2 ?? null }}
          onState={onMapState}
          withPartial={withPartial}
          fmtFor={fmtFor}
          focus={focus}
        />
      </Section>
    ) : null;

  // ------------------------------------------------------------------ 4. acute
  const periods: FsAnalysis[] = sm?.assessment_timeline.outputs?.periods ?? [];
  const acuteSection = (
    <Section id="acute">
      {ao ? (
        <>
          <div className="climate__grid">
            {[ao.current, ao.projected].map((a, i) =>
              a ? (
                <div key={i} className="climate__card">
                  <p className="small muted">
                    {span2(a)} · {a.classification_system}
                  </p>
                  <p className="small">{attrs(a)}</p>
                  <p className="small">{expiryEl(a)}</p>
                  <p className="climate__headline">
                    <span className="climate__big">{fmtInt(a.phase3plus, locale)}</span> <span className="small">{t("fs.phase3")}</span>
                  </p>
                  <p className="small">
                    {a.share_phase3plus_pct !== null ? `${fmtShare(a.share_phase3plus_pct, locale)} ${t("fs.shareAnalysed")}` : null} · {t("fs.analysed")} {fmtInt(a.population_analysed, locale)}
                    {a.analysed_share_of_national_pct !== undefined ? ` (${fmtCoverage(a.analysed_share_of_national_pct, locale)} ${t("fs.ofNational")})` : ""}
                  </p>
                </div>
              ) : (
                <div key={i} className="climate__card">
                  <p className="small">{t("fs.noProjection")}</p>
                </div>
              ),
            )}
          </div>
          {validLine ? <p className={`small${ao.status === "valid" ? "" : " m1-warn"}`}>{validLine}</p> : null}
          <p className="small muted">
            {t("fs.acuteRule")} {t("m1.k.latestEvidence")}
          </p>
          <AcuteBreakdown iso3={iso3} current={ao.current} projected={ao.projected} periods={periods} />
          <h3 id="m1-subnational" className="m1-anchor">{t("m1.sn.title")}</h3>
          <SubnationalMap iso3={iso3} name={name} preferred={ao.current} />
          <PhaseHistory periods={periods} name={name} />
          <PhaseChanges periods={periods} />
          <AcuteColumns periods={periods.slice(-TIMELINE_COLUMNS)} title={`${t("m1.a.chart")} · ${name}`} />
          <p className="small muted">
            {periods.length > TIMELINE_COLUMNS ? `${fill(t("m1.a.lastN"), { n: TIMELINE_COLUMNS })} ` : null}
            {t("m1.a.phaseNote")}
          </p>
          <TableTwin summary={t("fs.allPeriods")}>
            <table className="data data--compact">
              <caption className="visually-hidden">{t("fs.allPeriods")}</caption>
              <thead>
                <tr>
                  <th scope="col">{t("fs.period")}</th>
                  <th scope="col">{t("fs.situation")}</th>
                  <th scope="col">{t("m1.a.status")}</th>
                  <th scope="col">{t("m1.ex.col")}</th>
                  <th scope="col">{t("m1.pc.check")}</th>
                  <th scope="col">{t("fs.phase3")}</th>
                  <th scope="col">{t("fs.shareAnalysed")}</th>
                  <th scope="col">{t("fs.analysed")}</th>
                  <th scope="col">{t("fs.cycle")}</th>
                </tr>
              </thead>
              <tbody>
                {[...periods].reverse().map((a, i) => (
                  <tr key={i}>
                    <th scope="row">
                      {fmtDate(a.period_start, locale)} – {fmtDate(a.period_end, locale)}
                    </th>
                    <td>{t(`m1.at.${a.assessment_type ?? (a.situation === "current" ? "current_analysis" : "projection")}` as MessageKey)}</td>
                    <td className="small">
                      {a.validity ? t(`m1.va.${a.validity}` as MessageKey) : "–"}
                      {a.coverage ? (
                        <span className={a.coverage === "full" ? undefined : "m1-warn"}>
                          {" "}
                          · {t(`m1.co.${a.coverage}` as MessageKey)}
                          {a.analysed_share_of_national_pct !== undefined ? ` (${fmtCoverage(a.analysed_share_of_national_pct, locale)})` : ""}
                        </span>
                      ) : null}
                    </td>
                    <td className="small">{expiryEl(a)}</td>
                    <td className="small">
                      {a.comparability ? (a.comparability.reasons.includes("first_period") ? "–" : a.comparability.comparable ? t("m1.pc.comparable") : <span className="m1-warn">{t("m1.pc.notComparable")}</span>) : "–"}
                    </td>
                    <td>{fmtInt(a.phase3plus, locale)}</td>
                    <td>{fmtShare(a.share_phase3plus_pct, locale)}</td>
                    <td>{fmtInt(a.population_analysed, locale)}</td>
                    <td className="small">{a.analysis_cycle}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableTwin>
        </>
      ) : (
        <p className="small">{t("fs.noAcute")}</p>
      )}
      <FewsNet iso3={iso3} name={name} />
      <SourceNotices notices={notices} kinds={["outlook"]} onChange={updateNotice} />
    </Section>
  );

  // ------------------------------------------------------------------ 5. conflict context (UCDP)
  const cf = sm?.conflict;
  const l12 = cf?.available ? cf.last12 : null;
  const p12 = cf?.available ? cf.prev12 : null;
  const span = (s: string, e: string) => `${fmtMonth(s, locale)} – ${fmtMonth(e, locale)}`;
  const share = (part: number, whole: number) => (whole ? `${fmtNumber((100 * part) / whole, locale, 0)}%` : "–");
  const conflict = (
    <Section id="conflict">
      <p className="small m1-cf-context">{t("m1.cf.context")}</p>
      {!cf?.available ? (
        <p className="small">{cf?.reloading ? t("m1.cf.reloading") : t("m1.cf.none")}</p>
      ) : (
        <>
          <p className="small muted">
            {l12
              ? // a calendar year is named as one: "January–December 2025: the latest year available"
                fill(t(l12.start.slice(5, 7) === "01" && l12.end.slice(5, 7) === "12" && l12.start.slice(0, 4) === l12.end.slice(0, 4) ? "m1.cf.latestYear" : "m1.cf.latest12"), { period: span(l12.start, l12.end) })
              : fmtMonth(cf.month!, locale)}{" "}
            · {t("m1.cf.release")} {cf.release}
            {l12?.months_candidate ? (
              <>
                {" "}
                · <Tag flag>{t("m1.cf.candidateShort")}</Tag> {fill(t("m1.cf.candidateNote"), { n: l12.months_candidate })}
              </>
            ) : null}
          </p>
          {l12 ? (
            <div className="stat-grid m1-tiles">
              <div className="stat m1-tile">
                <p className="stat__label">{t("m1.cf.deaths12")}</p>
                <p className="stat__value">{fmtInt(l12.deaths, locale)}</p>
                <p className="stat__meta">
                  {t("m1.cf.range")} {fmtInt(l12.deaths_low, locale)}–{fmtInt(l12.deaths_high, locale)}
                </p>
                {p12 ? (
                  // Context, not a food security measure: the change is shown by its sign, never called worse or better.
                  <p className="stat__meta">
                    <span aria-hidden="true">{l12.deaths > p12.deaths ? "▲" : l12.deaths < p12.deaths ? "▼" : "■"}</span>{" "}
                    <strong>
                      {cf.change_deaths_pct === null || cf.change_deaths_pct === undefined
                        ? `${l12.deaths - p12.deaths > 0 ? "+" : ""}${fmtInt(l12.deaths - p12.deaths, locale)}`
                        : `${cf.change_deaths_pct > 0 ? "+" : ""}${fmtNumber(cf.change_deaths_pct, locale, 0)}%`}
                    </strong>{" "}
                    {fill(t("m1.cf.vsPrev"), { v: fmtInt(p12.deaths, locale), p: span(p12.start, p12.end) })}
                  </p>
                ) : null}
              </div>
              <div className="stat m1-tile">
                <p className="stat__label">{t("m1.cf.events12")}</p>
                <p className="stat__value">{fmtInt(l12.events, locale)}</p>
                {p12 ? <p className="stat__meta">{fill(t("m1.cf.vsPrev"), { v: fmtInt(p12.events, locale), p: span(p12.start, p12.end) })}</p> : null}
              </div>
              <div className="stat m1-tile">
                <p className="stat__label">{t("m1.cf.civilians12")}</p>
                <p className="stat__value">{fmtInt(l12.deaths_civilians, locale)}</p>
                <p className="stat__meta">{fill(t("m1.cf.ofDeaths"), { v: share(l12.deaths_civilians, l12.deaths) })}</p>
              </div>
            </div>
          ) : (
            <p className="small">{t("m1.cf.noWindow")}</p>
          )}
          <div className="small-multiples">
            <ConflictChart points={cf.series ?? []} title={`${t("m1.cf.chart")} · ${name}`} />
            {l12 ? (
              <div className="m1-cf-tables">
                <h3 className="chart__title">{t("m1.cf.byType")}</h3>
                <div className="table-wrap" tabIndex={0} role="region" aria-label={t("m1.cf.byType")}>
                  <table className="data data--compact" aria-label={t("m1.cf.byType")}>
                    <thead>
                      <tr>
                        <th scope="col">{t("m1.cf.type")}</th>
                        <th scope="col" className="num">{t("m1.cf.deathsCol")}</th>
                        <th scope="col" className="num">{t("m1.cf.shareCol")}</th>
                        <th scope="col" className="num">{t("m1.cf.eventsCol")}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {VIOLENCE_TYPES.map((k) => (
                        <tr key={k}>
                          <th scope="row">{t(`m1.cf.t.${k}` as MessageKey)}</th>
                          <td className="num">{fmtInt(l12.by_type[k]?.deaths ?? 0, locale)}</td>
                          <td className="num">{share(l12.by_type[k]?.deaths ?? 0, l12.deaths)}</td>
                          <td className="num">{fmtInt(l12.by_type[k]?.events ?? 0, locale)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <h3 className="chart__title">{t("m1.cf.areas")}</h3>
                {cf.areas?.length ? (
                  <div className="table-wrap" tabIndex={0} role="region" aria-label={t("m1.cf.areas")}>
                    <table className="data data--compact" aria-label={t("m1.cf.areas")}>
                      <thead>
                        <tr>
                          <th scope="col">{t("era5.unit")}</th>
                          <th scope="col" className="num">{t("m1.cf.deathsCol")}</th>
                          <th scope="col" className="num">{t("m1.cf.eventsCol")}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {cf.areas.map((a) => (
                          <tr key={a.code}>
                            <th scope="row">{a.name}</th>
                            <td className="num">{fmtInt(a.deaths, locale)}</td>
                            <td className="num">{fmtInt(a.events, locale)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="small muted">{t("m1.cf.noAreas")}</p>
                )}
                <p className="small muted">
                  {t("m1.cf.areasNote")}
                  {l12.events_country_level ? ` ${fill(t("m1.cf.countryLevel"), { n: fmtInt(l12.events_country_level, locale) })}` : ""}
                </p>
              </div>
            ) : null}
          </div>
          <p className="small muted">
            {t("m1.cf.zero")} {cf.excluded_no_country_area ? `${t("m1.cf.excluded")} ${Object.entries(cf.excluded_no_country_area).map(([a, k]) => `${a}: ${fmtInt(k, locale)}`).join(" · ")}.` : t("m1.cf.excludedRule")}
          </p>
          <p className="small muted">
            {t("m1.cf.source")} {cf.citation} {t("m1.cf.licence")}
            {cf.observation_ids?.length ? (
              <>
                {" "}
                ({t("m1.i.evidence")}:{" "}
                {cf.observation_ids.slice(0, 2).map((id, j) => (
                  <span key={id}>
                    {j ? ", " : null}
                    <Link href={`/evidence/${id}`} aria-label={`${t("m1.i.evidence")} ${j + 1}`}>
                      {j + 1}
                    </Link>
                  </span>
                ))}
                )
              </>
            ) : null}
          </p>
        </>
      )}
    </Section>
  );

  // ------------------------------------------------------------------ 6-8. country trends
  const pct = (v: number, p?: M1Pt) => `${p?.f?.includes("below_threshold") ? `${t("fs.below")} ` : ""}${fmtNumber(v, locale, 1)}%`;
  const access = (
    <Section id="access">
      <div className="small-multiples">
        <TrendChart
          title={`${t("m1.x.fies")} · ${name}`}
          fmt={pct}
          series={[
            { key: "ms", label: mName("fies_moderate_severe_prevalence"), kind: "line", slot: 1, pts: series("fies_moderate_severe_prevalence") },
            { key: "s", label: mName("fies_severe_prevalence"), kind: "line", slot: 2, pts: series("fies_severe_prevalence") },
          ]}
          note={t("m1.x.window")}
        />
        <TrendChart title={`${t("m1.x.pou")} · ${name}`} fmt={pct} series={[{ key: "pou", label: mName("undernourishment_prevalence"), kind: "line", slot: 1, pts: series("undernourishment_prevalence") }]} note={t("m1.x.window")} />
      </div>
      <HouseholdSurveys iso3={iso3} name={name} />
      <p className="small m1-gap-note">{t("m1.x.gap")}</p>
    </Section>
  );
  const who = (high: number, vhigh: number) => [
    { v: high, label: `${t("m1.n.high")} ${high}%` },
    { v: vhigh, label: `${t("m1.n.veryHigh")} ${vhigh}%` },
  ];
  const whoNote = t("m1.n.thresholds");
  const nutrition = (
    <Section id="nutrition">
      <p className="small muted">{t("m1.n.rule")}</p>
      <div className="small-multiples">
        <TrendChart
          title={`${t("m1.n.stunting")} · ${name}`}
          fmt={pct}
          thresholds={who(20, 30)}
          note={whoNote}
          series={[
            { key: "mod", label: t("m1.n.modelled"), kind: "line", slot: 1, pts: series("stunting_prevalence_modelled") },
            { key: "srv", label: t("m1.n.survey"), kind: "points", slot: 3, pts: series("stunting_prevalence") },
          ]}
        />
        <TrendChart title={`${t("m1.n.wasting")} · ${name}`} fmt={pct} thresholds={who(10, 15)} note={whoNote} series={[{ key: "srv", label: t("m1.n.survey"), kind: "points", slot: 3, pts: series("wasting_prevalence") }]} />
        <TrendChart
          title={`${t("m1.n.overweight")} · ${name}`}
          fmt={pct}
          thresholds={who(10, 15)}
          note={whoNote}
          series={[
            { key: "mod", label: t("m1.n.modelled"), kind: "line", slot: 1, pts: series("overweight_prevalence_modelled") },
            { key: "srv", label: t("m1.n.survey"), kind: "points", slot: 3, pts: series("overweight_prevalence") },
          ]}
        />
      </div>
      <SourceNotices notices={notices} kinds={["survey"]} onChange={updateNotice} />
      <NutritionGroups iso3={iso3} name={name} />
      <h3>{t("m1.am.title")}</h3>
      <p className="small muted">{t("m1.am.rule")}</p>
      {notices.some((n) => n.kind === "acute_malnutrition") ? null : <p className="small">{t("m1.am.none")}</p>}
      <SourceNotices notices={notices} kinds={["acute_malnutrition"]} onChange={updateNotice} />
    </Section>
  );
  const diets = (
    <Section id="diets">
      <div className="small-multiples">
        <TrendChart title={`${t("m1.d.cost")} · ${name}`} fmt={(v) => `${fmtNumber(v, locale, 2)}`} series={[{ key: "c", label: mName("healthy_diet_cost_ppp"), kind: "line", slot: 1, pts: series("healthy_diet_cost_ppp") }]} note={t("m1.d.costNote")} />
        <TrendChart title={`${t("m1.d.unaff")} · ${name}`} fmt={pct} series={[{ key: "u", label: mName("healthy_diet_unaffordable_pct"), kind: "line", slot: 1, pts: series("healthy_diet_unaffordable_pct") }]} />
      </div>
    </Section>
  );

  // ------------------------------------------------------------------ 8. comparison
  const covText = (c: Cell) =>
    c.coverage === undefined ? undefined : `${t(`m1.co.${c.coverage}` as MessageKey)}${c.analysedShareOfNational !== undefined ? ` ${fmtCoverage(c.analysedShareOfNational, locale)}` : ""}`;
  const rank: RankRow[] = memberList
    .filter((c) => cells[c])
    .map((c) => ({ iso3: c, name: names[c] ?? c, v: cells[c]!.v, period: periodText(cells[c]!), flags: cells[c]!.flags, href: hrefFor(c), coverage: covText(cells[c]!), partial: !comparable(cells[c]!), validity: cells[c]!.validity ? t(`m1.va.${cells[c]!.validity}` as MessageKey) : undefined }));
  const newest = Math.max(...memberList.map((c) => cells[c]?.y ?? -Infinity));
  // a median counts comparable values only: an acute value must have broad coverage
  const inWindow = memberList.map((c) => cells[c]).filter((c): c is Cell => !!c && (yearShown !== null || c.y >= newest - 5));
  const medVals = inWindow.filter(comparable).map((c) => c.v);
  const leftOut = inWindow.length - medVals.length;
  const med = medVals.length >= 3 ? median(medVals) : null;
  // countries whose only analysis for the period covers part of the country: hidden unless included
  const hiddenPartial = ov && m && isAcute(m.id) && !withPartial ? memberList.filter((c) => !cells[c] && cellFor(ov, m.id, c, yearShown, situation, true)).length : 0;
  const pairs: PairRow[] =
    ov && m && !isAcute(m.id)
      ? memberList.flatMap((c) => {
          const pts = ov.series[m.id]?.[c] ?? [];
          const b = pts.at(-1);
          const a = earlierPoint(pts);
          return a && b ? [{ iso3: c, name: names[c] ?? c, a, b, href: hrefFor(c) }] : [];
        })
      : [];
  const compare =
    ov && m ? (
      <Section id="compare">
        <p className="small muted">
          {isAcute(m.id) ? t("m1.c.acuteNote") : t("m1.c.note")} {isAcute(m.id) ? fill(t("m1.c.contrib"), { n: medVals.length }) : med !== null ? fill(t("m1.c.medianNote"), { n: medVals.length }) : null}{" "}
          {isAcute(m.id) && leftOut ? fill(t("m1.c.leftOut"), { n: leftOut }) : null} {hiddenPartial ? fill(t("m1.c.hidden"), { n: hiddenPartial }) : null}{" "}
          {isAcute(m.id) ? t(withPartial ? "m1.c.partialOn" : "m1.c.partialOff") : null}
        </p>
        <p className="small muted">{t("m1.c.periodSync")}</p>
        <div className="small-multiples">
          <RankedBars rows={rank} selected={iso3} median={med} fmt={fmtFor(m.id)} title={yearShown !== null ? fill(t("m1.c.rankedYear"), { measure: mName(m.id), group: groupName, year: yearShown }) : fill(t("m1.c.ranked"), { measure: mName(m.id), group: groupName })} />
          {isAcute(m.id) ? null : <Dumbbell rows={pairs} selected={iso3} fmt={(v) => fmtFor(m.id)(v)} title={`${t("m1.c.dumbbell")} · ${groupName}`} worse={m.worse} />}
        </div>
      </Section>
    ) : null;

  // ------------------------------------------------------------------ 10-11. regional patterns, SDG progress
  const pp: PatternProps | null = ov && m ? { ov, measure: m, measures, members: memberList, names, selected: iso3, groupName, hrefFor, situation, withPartial, fmtFor } : null;
  const patterns = pp ? (
    <Section id="patterns">
      <p className="small muted">{fill(t("m1.pt.intro"), { measure: mName(pp.measure.id), group: groupName })}</p>
      <GroupEstimateNote {...pp} />
      <RegionalTrends {...pp} />
      <Heatmap {...pp} />
      <Scatter {...pp} />
      <h3>{t("m1.pt.miniTitle")}</h3>
      <SmallMaps {...pp} />
    </Section>
  ) : null;
  const sdg = ov ? (
    <Section id="sdg">
      <SdgProgress ov={ov} series={series} members={memberList} names={names} selected={iso3} hrefFor={hrefFor} groupName={groupName} />
    </Section>
  ) : null;

  // ------------------------------------------------------------------ 12. interpretation
  const say = (it: M1Finding): string => {
    const p = it.params as Record<string, unknown>;
    const num = (v: unknown, d = 1) => (typeof v === "number" ? fmtNumber(v, locale, d) : String(v ?? ""));
    const f = it.measure ? fmtFor(it.measure) : (v: number) => num(v);
    const per = (s: unknown, e: unknown) => `${fmtMonth(String(s), locale)} – ${fmtMonth(String(e), locale)}`;
    const base: Record<string, string | number> = { measure: it.measure ? mName(it.measure) : "", group: groupName };
    switch (it.code) {
      case "acute_current":
      case "acute_latest":
        Object.assign(base, { people: fmtInt(p.people as number, locale), share: p.share === null ? "–" : fmtShare(p.share as number, locale), period: per(p.period_start, p.period_end), system: String(p.system) });
        break;
      case "acute_projection_expired":
        Object.assign(base, { projected: fmtInt(p.projected as number, locale), period: per(p.period_start, p.period_end) });
        break;
      case "acute_projected_rise":
      case "acute_projected_fall":
      case "acute_projected_similar":
        Object.assign(base, { projected: fmtInt(p.projected as number, locale), pct: `${num(Math.abs(p.pct as number))}%`, period: per(p.period_start, p.period_end) });
        if (it.code === "acute_projected_similar") base.change = fill(t(similarKey(p.pct as number)), base);
        break;
      case "acute_none_valid":
        base.date = fmtDate(String(p.period_end), locale);
        base.next = p.upcoming_start ? fill(t("m1.t.nextStarts"), { month: fmtMonth(String(p.upcoming_start), locale) }) : "";
        break;
      case "fews_net_current":
        Object.assign(base, {
          phase: areaPhase(p.phase),
          period: monthSpan(String(p.period_start), String(p.period_end)),
          people: typeof p.low === "number" && p.month ? fill(t("m1.t.fewsPeople"), { month: fmtMonth(String(p.month), locale), range: fewsRangeText({ low: p.low, high: (p.high as number | null) ?? null }, locale, t) }) : "",
        });
        break;
      case "fews_net_range":
        base.month = fmtMonth(String(p.month), locale);
        base.range = fewsRangeText({ low: p.low as number, high: (p.high as number | null) ?? null }, locale, t);
        break;
      case "fews_net_ended":
        base.date = fmtDate(String(p.period_end), locale);
        break;
      case "acute_partial_coverage":
        base.pct = `${num(p.analysed_share_of_national_pct, 0)}%`;
        break;
      case "acute_partial_later":
        base.n = num(p.n, 0);
        break;
      case "worsening":
      case "improving":
      case "change":
        Object.assign(base, {
          earlier: f(p.earlier as number),
          latest: f(p.latest as number),
          earlier_period: String(p.earlier_period),
          latest_period: String(p.latest_period),
          change: it.code === "change" ? `${(p.change_pct as number) > 0 ? "+" : ""}${num(p.change_pct)}%` : num(p.change_pp),
        });
        break;
      case "who_class":
        Object.assign(base, { value: f(p.value as number), period: String(p.period), level: t(`m1.level.${p.level}` as MessageKey), threshold: num(p.threshold, 0) });
        break;
      case "above_median":
      case "below_median":
        Object.assign(base, { value: f(p.value as number), period: String(p.period), diff: num(Math.abs(p.diff_pp as number)), median: f(p.median as number), n: num(p.n, 0) });
        break;
      case "survey_old":
        base.year = String(p.year);
        break;
      case "conflict_12m":
        Object.assign(base, {
          events: fmtInt(p.events as number, locale),
          deaths: fmtInt(p.deaths as number, locale),
          low: fmtInt(p.deaths_low as number, locale),
          high: fmtInt(p.deaths_high as number, locale),
          period: per(p.start, p.end),
          prev: p.prev_deaths === null || p.prev_deaths === undefined ? "–" : fmtInt(p.prev_deaths as number, locale),
          change: p.change_pct === null || p.change_pct === undefined ? "–" : `${(p.change_pct as number) > 0 ? "+" : ""}${num(p.change_pct, 0)}%`,
        });
        break;
      case "conflict_none":
        base.period = per(p.start, p.end);
        break;
      case "conflict_candidate":
        base.n = num(p.n, 0);
        break;
      case "below_threshold":
      case "missing":
        base.measures = ((p.measures as string[]) ?? []).map(mName).join(", ");
        break;
    }
    return fill(t(`m1.t.${it.code}` as MessageKey), base);
  };
  const interp = (
    <Section id="interp">
      {findings ? (
        <>
          <div className="m1-findings">
            {(["concern", "finding", "limitation"] as const).map((k) => {
              const items = findings.items.filter((i) => i.kind === k);
              return (
                <div key={k} className={`m1-findings__col m1-findings__col--${k}`}>
                  <h3>{t(k === "concern" ? "m1.i.concerns" : k === "finding" ? "m1.i.findings" : "m1.i.limits")}</h3>
                  {items.length ? (
                    <ul>
                      {items.map((it, i) => (
                        <li key={i}>
                          {say(it)}
                          {it.observation_ids.length ? (
                            <span className="small">
                              {" "}
                              ({t("m1.i.evidence")}:{" "}
                              {it.observation_ids.slice(0, 2).map((id, j) => (
                                <span key={id}>
                                  {j ? ", " : null}
                                  <Link href={`/evidence/${id}`} aria-label={`${t("m1.i.evidence")} ${j + 1}`}>
                                    {j + 1}
                                  </Link>
                                </span>
                              ))}
                              )
                            </span>
                          ) : null}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="small muted">{t("m1.i.none")}</p>
                  )}
                </div>
              );
            })}
          </div>
          <details className="m1-twin">
            <summary className="small">{t("m1.i.rules")}</summary>
            <p className="small">{locale === "en" ? findings.rules : t("m1.i.rulesText")}</p>
          </details>
        </>
      ) : null}
      <M1BriefBox iso3={iso3} name={name} published={sm?.brief ?? null} />
    </Section>
  );

  // ------------------------------------------------------------------ 10. data and methodology
  const unitOf = (id: string) => measures.find((x) => x.id === id)?.unit ?? "";
  const countryCsv = () =>
    toCsv([
      ["iso3", "measure", "year_shown", "period", "period_start", "period_end", "value", "lower_bound", "upper_bound", "flags", "dataset", "evidence_type", "observation_id", "validity", "coverage", "population_analysed", "share_of_population_analysed_pct", "unit", "denominator", "availability", "validation_status", "missing_reason", "as_of"],
      ...Object.entries(sm?.series ?? {}).flatMap(([mid, pts]) => pts.map((p) => [iso3, mid, p.y, p.p, p.s, p.e, p.v, p.lo, p.hi, (p.f ?? []).join(";"), p.d, p.t, p.id, "", "", "", "", unitOf(mid), "", "available", p.vs ?? "", "", asOf])),
      // a measure without a value is written as missing, never left out or shown as zero
      ...measures.filter((x) => !isAcute(x.id) && !series(x.id).length).map((x) => [iso3, x.id, "", "", "", "", "", "", "", "", x.datasets.join(";"), "", "", "", "", "", "", x.unit, "", "missing", "", whyMissing(x.id), asOf]),
      ...(ao ? [] : [[iso3, "acute_fi_phase3plus", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "persons", "", "missing", "", whyMissing("acute_fi_phase3plus"), asOf]]),
      ...(sm?.conflict?.series ?? []).flatMap((p) => [
        [iso3, "conflict_fatalities", p.month.slice(0, 4), p.month.slice(0, 7), p.month, null, p.deaths, p.deaths_low, p.deaths_high, p.candidate ? "candidate" : "", "ucdp-ged", "observation", null, "", "", "", "", "deaths", "", "available", "", "", asOf],
        [iso3, "conflict_events", p.month.slice(0, 4), p.month.slice(0, 7), p.month, null, p.events, null, null, p.candidate ? "candidate" : "", "ucdp-ged", "observation", null, "", "", "", "", "events", "", "available", "", "", asOf],
      ]),
      ...periods.map((a) => [iso3, `acute_fi_phase3plus (${a.situation})`, a.period_start.slice(0, 4), `${a.period_start}/${a.period_end}`, a.period_start, a.period_end, a.phase3plus, null, null, a.flags.join(";"), a.classification_system, a.situation === "current" ? "consensus_classification" : "projection", null, a.validity ?? "", coverageCode(a.coverage), a.population_analysed, a.share_phase3plus_pct, "persons", "population analysed", a.phase3plus === null ? "missing" : "available", "provisional", "", asOf]),
    ]);
  const methods = (
    <Section id="methods">
      <h3>{t("m1.mt.definitions")}</h3>
      <div className="table-wrap" tabIndex={0} role="region" aria-label={t("m1.mt.definitions")}>
        <table className="data data--compact" aria-label={t("m1.mt.definitions")}>
          <thead>
            <tr>
              <th scope="col">{t("fs.measure")}</th>
              <th scope="col">{t("m1.mt.unit")}</th>
              <th scope="col">{t("m1.mt.sources")}</th>
              <th scope="col">{t("m1.mt.classes")}</th>
              <th scope="col">{t("m1.mt.validity")}</th>
            </tr>
          </thead>
          <tbody>
            {measures.map((x) => (
              <tr key={x.id}>
                <th scope="row">
                  {mName(x.id)}
                  <div className="small muted">
                    <code>{x.id}</code>
                  </div>
                </th>
                <td className="small">{x.unit}</td>
                <td className="small">
                  {x.datasets.map((d) => (
                    <code key={d} className="m1-code">
                      {d}
                    </code>
                  ))}
                </td>
                <td className="small">
                  {bandLabels(x.breaks, locale).join(" · ")}
                  <div className="muted">{t(`m1.basis.${x.basis}` as MessageKey)}</div>
                </td>
                <td className="small">
                  {isAcute(x.id) ? (
                    // CH/IPC: the reference period decides applicability; the registry's day cutoffs do not apply
                    fill(t("m1.mt.refPeriod"), { v: ov?.validity_policy?.version ?? "m1-validity" })
                  ) : x.stale_after_days ? (
                    <>
                      {t("m1.mt.dataAge")}
                      {fill(t("m1.mt.staleAfter"), { n: x.stale_after_days })}
                      {x.expire_after_days ? `; ${fill(t("m1.mt.expireAfter"), { n: x.expire_after_days })}` : ""}
                    </>
                  ) : (
                    "–"
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">{t("fs.comparisonRule")}</p>
      <h3>{t("m1.mt.downloads")}</h3>
      <p className="small">{t("m1.mt.provenance")}</p>
      <p className="m1-actions">
        <CsvButton name={`m1_${iso3}_series.csv`} csv={countryCsv} label={t("m1.mt.csvCountry")} />
        <Link className="btn btn--secondary btn--small" href="/sources">
          {t("m1.mt.sourcesLink")}
        </Link>
      </p>
      <p className="small muted">{t("fs.sourceLine")}</p>
      {children}
    </Section>
  );

  return (
    <div className="m1-dash">
      <nav aria-label={t("m1.onThisPage")} className="jump-links small m1-jump">
        {SECTIONS.map((s, i) => (
          <a key={s} href={`#m1-${s}`}>
            {i + 2}. {t(`m1.s.${s}` as MessageKey)}
          </a>
        ))}
      </nav>
      {filters}
      {filterNotes}
      {errors}
      {summary}
      {map}
      {acuteSection}
      {conflict}
      {access}
      {nutrition}
      {diets}
      {compare}
      {patterns}
      {sdg}
      {interp}
      {methods}
    </div>
  );
}

/** One numbered section with its decision-maker question under the heading. */
function Section({ id, children }: { id: SectionId; children: ReactNode }) {
  const { t } = useI18n();
  return (
    <section className="m1-section" id={`m1-${id}`} aria-labelledby={`m1-${id}-h`}>
      <h2 id={`m1-${id}-h`}>
        <span className="m1-section__n">{SECTIONS.indexOf(id) + 2}</span> {t(`m1.s.${id}` as MessageKey)}
      </h2>
      <p className="m1-q">{t(`m1.q.${id}` as MessageKey)}</p>
      {children}
    </section>
  );
}

/** A change with its direction in words and a glyph, never colour alone. */
function Delta({ d, text, sub, tn }: { d: number; text: string; sub: string; tn: "worse" | "better" | "neutral" }) {
  const { t } = useI18n();
  const word = tn === "worse" ? t("m1.k.worse") : tn === "better" ? t("m1.k.better") : d !== 0 ? t("m1.k.little") : null;
  return (
    <p className={`stat__meta m1-delta m1-delta--${tn}`}>
      <span aria-hidden="true">{d > 0 ? "▲" : d < 0 ? "▼" : "■"}</span> <strong>{text}</strong> {sub}
      {word ? <span className="m1-delta__word"> · {word}</span> : null}
    </p>
  );
}
