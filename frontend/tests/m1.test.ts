// Run: npm test
import { test } from "node:test";
import assert from "node:assert/strict";
import { acuteHeadline, acuteLead, cellFor, classIndex, comparable, earlierPoint, fewsRangeEnds, fill, m1Href, median, mergeFewsMaps, pickAnalysis, similarKey, tone, toCsv, yearsOf, type FewsSummary, type M1Analysis, type M1Overview } from "../lib/m1.ts";

const A = (situation: "current" | "projected", s: string, e: string, p3: number, pop: number, flags: string[] = []): M1Analysis => ({
  situation,
  period_start: s,
  period_end: e,
  phase3plus: p3,
  population_analysed: pop,
  share_phase3plus_pct: Math.round((1000 * p3) / pop) / 10,
  flags,
});

const ov: M1Overview = {
  as_of: "2026-12-16",
  countries: [{ iso3: "NGA", name_en: "Nigeria", name_fr: "Nigéria" }],
  measures: [],
  series: { undernourishment_prevalence: { NGA: [{ y: 2018, v: 15 }, { y: 2023, v: 20.8, f: ["x"] }].map((p) => ({ p: String(p.y), ...p })) } },
  acute: {
    NGA: {
      analyses: [
        A("current", "2024-10-01", "2024-12-31", 100, 1000),
        A("current", "2025-03-01", "2025-05-31", 300, 2000),
        A("current", "2025-06-01", "2025-08-31", 900, 1000, ["partial_area_coverage"]),
        A("projected", "2025-06-01", "2025-08-31", 400, 2000),
      ],
      national_population: 4000,
    },
  },
  validity_policy: { version: "t", acute: { applicability: "reference_period", full_coverage_min_pct: 80, partial_flag: "partial_area_coverage", validity: [], coverage: [] }, measures: { applicability: "indicator_freshness", rule: "" } },
  freshness: {},
  findings_rules: "",
};

test("a later partial analysis never stands for the country", () => {
  assert.equal(pickAnalysis(ov.acute.NGA.analyses, "current", null)?.period_start, "2025-03-01");
  assert.equal(pickAnalysis(ov.acute.NGA.analyses, "current", 2024)?.phase3plus, 100);
  assert.equal(pickAnalysis(ov.acute.NGA.analyses, "projected", 2024), null);
});

test("cells: acute share or persons, validity and coverage, and a strict year for other measures", () => {
  const c = cellFor(ov, "acute_fi_phase3plus_share", "NGA", null, "current");
  assert.equal(c?.v, 15);
  assert.equal(c?.persons, 300);
  assert.equal(c?.coverage, "unknown"); // no national share in the payload
  assert.equal(comparable(c!), false); // unknown coverage never enters a median
  // a 2025 partial analysis is left out by default, and shown (marked partial) only on request
  const shifted: M1Overview = { ...ov, acute: { NGA: { ...ov.acute.NGA, analyses: [A("current", "2025-06-01", "2025-08-31", 900, 1000, ["partial_area_coverage"])] } } };
  assert.equal(cellFor(shifted, "acute_fi_phase3plus_share", "NGA", 2025, "current"), null);
  const withP = cellFor(shifted, "acute_fi_phase3plus_share", "NGA", 2025, "current", true);
  assert.equal(withP?.v, 90);
  assert.equal(withP?.partial, true);
  assert.equal(comparable({ ...withP!, coverage: "full" }), true);
  assert.equal(cellFor(ov, "acute_fi_phase3plus", "NGA", null, "projected")?.v, 400);
  assert.equal(cellFor(ov, "undernourishment_prevalence", "NGA", null, "current")?.v, 20.8);
  assert.equal(cellFor(ov, "undernourishment_prevalence", "NGA", 2020, "current"), null);
  assert.deepEqual(yearsOf(ov, "acute_fi_phase3plus_share", "current"), [2025, 2024]);
  assert.deepEqual(yearsOf(ov, "undernourishment_prevalence", "current"), [2023, 2018]);
});

test("classes, earlier points, medians and tone", () => {
  assert.equal(classIndex(4.9, [5, 10, 20, 30]), 0);
  assert.equal(classIndex(5, [5, 10, 20, 30]), 1);
  assert.equal(classIndex(31, [5, 10, 20, 30]), 4);
  assert.equal(earlierPoint(ov.series.undernourishment_prevalence.NGA)?.y, 2018);
  assert.equal(earlierPoint([{ y: 2020, v: 1, p: "2020" }, { y: 2023, v: 1, p: "2023" }]), null);
  assert.equal(median([3, 1, 2]), 2);
  assert.equal(median([1, 2, 3, 4]), 2.5);
  assert.equal(median([]), null);
  assert.equal(tone("up", 3), "worse");
  assert.equal(tone("up", -3), "better");
  assert.equal(tone(null, 3), "neutral"); // a cost in current PPP dollars has no direction
  assert.equal(tone("up", 1, 2), "neutral");
});

test("csv quoting, templates and short links", () => {
  assert.equal(toCsv([["a", 'b "c"', null], [1, "x,y", 2]]), '﻿a,"b ""c""",\r\n1,"x,y",2\r\n');
  assert.equal(fill("{a} and {b} {c}", { a: 1, b: "two" }), "1 and two {c}");
  assert.equal(m1Href({ country: "ETH", group: "africa", measure: "acute_fi_phase3plus_share", year: null, situation: "current" }), "/modules/M1?country=ETH");
  assert.equal(
    m1Href({ country: "ETH", group: "igad", measure: "wasting_prevalence", year: 2019, situation: "projected" }),
    "/modules/M1?country=ETH&group=igad&measure=wasting_prevalence&year=2019&situation=projected",
  );
});

import { activeSdgTargets, changeSignificance, groupEstimates, periodDays, sdgReading, sdgSeries, type SdgTarget } from "../lib/m1.ts";

// as the API serves them (app/registry/nutrition_targets.py; backend/tests/test_m1_release_review.py pins the values)
const SDG_TARGETS: SdgTarget[] = [
  { measure: "undernourishment_prevalence", sdg: "2.1.1", kind: "absolute", value: 2.5, baselineYear: 2015, cmp: "lt" },
  { measure: "stunted_children_modelled", sdg: "2.2.1", kind: "relative", value: 0.6, baselineYear: 2012, unit: "number", cmp: "le", prevalence_measure: "stunting_prevalence_modelled" },
  { measure: "wasting_prevalence", sdg: "2.2.2", kind: "absolute", value: 5, baselineYear: 2012, cmp: "lt" },
  { measure: "overweight_prevalence_modelled", sdg: "2.2.2", kind: "absolute", value: 5, baselineYear: 2012, cmp: "lt" },
];
const sdg_targets = { version: "t", target_year: 2030, source: "", source_url: "", targets: SDG_TARGETS };

test("a change is significant only when the published intervals do not overlap", () => {
  const p = (v: number, lo?: number, hi?: number) => ({ y: 2020, v, p: "2020", lo, hi });
  assert.equal(changeSignificance(p(30, 28, 32), p(25, 23, 27)), "significant");
  assert.equal(changeSignificance(p(30, 28, 32), p(29, 27, 31)), "within_uncertainty");
  assert.equal(changeSignificance(p(30), p(20)), "not_tested");
  assert.equal(changeSignificance(null, p(20, 19, 21)), "not_tested");
});

test("a group estimate is population-weighted and needs 80% of the group's population", () => {
  const ov = {
    series: { undernourishment_prevalence: { AAA: [{ y: 2022, v: 10, p: "2021-2023" }], BBB: [{ y: 2022, v: 30, p: "2021-2023" }, { y: 2023, v: 32, p: "2022-2024" }] } },
    population: { AAA: { v: 100, y: 2023 }, BBB: { v: 300, y: 2023 }, CCC: { v: 50, y: 2023 } },
  } as unknown as M1Overview;
  const { points, skipped } = groupEstimates(ov, "undernourishment_prevalence", ["AAA", "BBB", "CCC"]);
  assert.equal(points.length, 1);
  assert.equal(points[0].y, 2022);
  assert.equal(points[0].v, 25); // (10*100 + 30*300) / 400
  assert.ok(Math.abs(points[0].coveragePct - (100 * 400) / 450) < 1e-9);
  assert.equal(skipped[0].y, 2023); // 300 of 450 = 67%: not estimated
  assert.equal(groupEstimates(ov, "stunting_prevalence_modelled", ["AAA"]).points.length, 0); // needs the under-five population
});

test("modelled child nutrition is weighted by the under-five population of the same year", () => {
  const s = (pts: [number, number][]) => pts.map(([y, v]) => ({ y, v, p: String(y) }));
  const ov = {
    series: {
      stunting_prevalence_modelled: { AAA: s([[2023, 20], [2024, 18], [2027, 15]]), BBB: s([[2023, 40], [2024, 38]]), CCC: s([[2023, 10]]) },
      wasting_prevalence: { AAA: s([[2023, 5]]), BBB: s([[2023, 9]]) },
    },
    population: { AAA: { v: 1000, y: 2025 }, BBB: { v: 1000, y: 2025 }, CCC: { v: 1000, y: 2025 } },
    population_under5: { AAA: { "2023": 100 }, BBB: { "2023": 300 }, CCC: { "2022": 50, "2023": 100 } },
  } as unknown as M1Overview;
  const { points } = groupEstimates(ov, "stunting_prevalence_modelled", ["AAA", "BBB", "CCC"]);
  assert.deepEqual(points.map((p) => p.y), [2023, 2024]); // 2027 is beyond the two-year weight lag: not estimated
  assert.equal(points[0].v, 30); // (20*100 + 40*300 + 10*100) / 500, not the total-population weights
  assert.equal(points[0].weightYear, undefined);
  assert.equal(points[1].v, 33); // (18*100 + 38*300) / 400, weighted by 2023
  assert.equal(points[1].weightYear, 2023);
  assert.equal(points[1].coveragePct, 80); // 400 of the group's 500 children under five
  assert.equal(groupEstimates(ov, "wasting_prevalence", ["AAA", "BBB"]).points.length, 0); // survey years differ: not weighted
});

test("SDG reading: path from the baseline to the 2030 target", () => {
  const pou = SDG_TARGETS.find((x) => x.measure === "undernourishment_prevalence")!;
  const s = (pts: [number, number][]) => pts.map(([y, v]) => ({ y, v, p: String(y) }));
  // baseline 2015 at 22.5; path reaches 2.5 in 2030: at 2023 the path is 22.5 - 20 * 8/15 = 11.83
  assert.equal(sdgReading(s([[2015, 22.5], [2023, 11]]), pou).status, "on_track");
  assert.equal(sdgReading(s([[2015, 22.5], [2023, 20]]), pou).status, "off_track");
  assert.equal(sdgReading(s([[2015, 22.5], [2023, 2.0]]), pou).status, "achieved");
  assert.equal(sdgReading(s([[2023, 20]]), pou).status, "insufficient");
});

test("SDG 2.2 targets are WHO's 2030 targets: 40% fewer stunted children, wasting and overweight strictly below 5%", () => {
  const s = (pts: [number, number, number?, number?][]) => pts.map(([y, v, lo, hi]) => ({ y, v, p: String(y), ...(lo !== undefined ? { lo, hi } : {}) }));
  const ow = SDG_TARGETS.find((x) => x.measure === "overweight_prevalence_modelled")!;
  const wa = SDG_TARGETS.find((x) => x.measure === "wasting_prevalence")!;
  const st = SDG_TARGETS.find((x) => x.measure === "stunted_children_modelled")!;
  assert.equal(st.unit, "number");
  assert.equal(sdgReading(s([[2012, 100_000], [2024, 70_000]]), st).target, 60_000); // a 40% reduction from 2012
  assert.equal(sdgReading(s([[2012, 100_000], [2024, 60_000]]), st).status, "achieved"); // reaching the reduced number meets it
  assert.equal(sdgReading(s([[2012, 8], [2024, 5]]), wa).target, 5);
  assert.notEqual(sdgReading(s([[2012, 8], [2024, 5]]), wa).status, "achieved"); // exactly 5% is not below 5%
  assert.equal(sdgReading(s([[2012, 8], [2024, 4.99]]), wa).status, "achieved");
  // Ethiopia's 2024 overweight: 3.3% [2.0-5.6]: below 5%, but the interval crosses it
  const eth = sdgReading(s([[2012, 4.4], [2024, 3.3, 2.0, 5.6]]), ow);
  assert.equal(eth.status, "achieved");
  assert.equal(eth.intervalCrosses, true);
  assert.equal(sdgReading(s([[2012, 4.4], [2024, 3.3, 2.0, 4.6]]), ow).intervalCrosses, false);
  assert.equal(SDG_TARGETS.some((x) => x.measure === "stunting_prevalence_modelled"), false); // no prevalence proxy
});

test("SDG 2.2.1 is read in numbers of stunted children; a country without them has insufficient data", () => {
  const s = (pts: [number, number][]) => pts.map(([y, v]) => ({ y, v, p: String(y) }));
  const prev = { sdg_targets, series: { stunting_prevalence_modelled: { NGA: s([[2012, 36.9], [2024, 33.8]]) } } } as unknown as M1Overview;
  const withNum = { ...prev, sdg_numbers: { stunted_children_modelled: { NGA: s([[2012, 11_515_621], [2024, 11_438_079]]) } } } as M1Overview;
  assert.deepEqual(activeSdgTargets(prev).map((t) => t.measure), []); // no numbers: no count target, never a prevalence stand-in
  const tgs = activeSdgTargets(withNum);
  assert.deepEqual(tgs.map((t) => t.measure), ["stunted_children_modelled"]);
  const r = sdgReading(sdgSeries(withNum, tgs[0], "NGA"), tgs[0]);
  assert.equal(r.target, 11_515_621 * 0.6);
  assert.equal(r.status, "off_track"); // the path for 2024 is 11.52 M - 4.61 M x 12/18 = 8.44 M
  assert.equal(sdgReading(sdgSeries(withNum, tgs[0], "KEN"), tgs[0]).status, "insufficient");
});

test("reference period status counts days from the as-of date", () => {
  assert.deepEqual(periodDays({ period_start: "2026-06-01", period_end: "2026-08-31" }, "2026-12-17"), { toEnd: -108, toStart: -199 });
  assert.equal(periodDays({ period_start: "2027-01-01", period_end: "2027-03-31" }, "2026-12-17").toStart, 15);
});

const fews: FewsSummary = {
  source: "FEWS NET",
  reporting_date: "2026-10-31",
  highest_phase: 3,
  period_start: "2026-10-01",
  period_end: "2026-10-31",
  ended: true,
  people: { month: "2026-01-01", low: 8_000_000, high: 8_999_999 },
  observation_ids: ["a", "b"],
};

test("the acute card: CH/IPC in force, else FEWS NET, else the latest CH/IPC analysis", () => {
  assert.equal(acuteLead("valid", true, fews), "in_force"); // CH/IPC in force always leads
  assert.equal(acuteLead("valid", true, null), "in_force");
  assert.equal(acuteLead("none_valid", true, fews), "fews_net");
  assert.equal(acuteLead("none_valid", true, null), "latest");
  assert.equal(acuteLead("none_valid", true, undefined), "latest"); // an API without the summary
  assert.equal(acuteLead(null, false, fews), "fews_net"); // no CH/IPC analysis at all
  assert.equal(acuteLead("none_valid", true, { ...fews, highest_phase: null }), "fews_net"); // a recent range without a map
  assert.equal(acuteLead(null, false, null), "none");
  assert.equal(acuteLead(undefined, true, fews), "latest"); // an API without a status: nothing is known to have ended
});

test("the acute card is headed by the projection in force once the current analysis has ended", () => {
  const cur = { ...A("current", "2026-07-01", "2026-10-31", 3_086_659, 18_341_612), validity: "historical" as const };
  const proj = { ...A("projected", "2026-11-01", "2027-01-31", 2_548_552, 18_341_612), validity: "active" as const };
  assert.deepEqual(acuteHeadline({ current: cur, valid_now: proj }), { main: proj, previous: cur, change: -538_107 });
  // a current analysis still in force keeps the card, whatever projection follows or overlaps it
  const running = { ...cur, validity: "active" as const };
  assert.deepEqual(acuteHeadline({ current: running, valid_now: running }), { main: running, previous: null, change: null });
  assert.equal(acuteHeadline({ current: running, valid_now: proj }).main, running);
  // nothing in force, or an API without validity: the latest current analysis, as before
  assert.equal(acuteHeadline({ current: cur, valid_now: null }).main, cur);
  assert.equal(acuteHeadline({ current: A("current", "2026-07-01", "2026-10-31", 1, 2) }).previous, null);
  // populations that are not alike: both figures, no change between them
  assert.equal(acuteHeadline({ current: cur, valid_now: { ...proj, population_analysed: 21_000_000 } }).change, null);
  assert.equal(acuteHeadline({ current: { ...cur, phase3plus: undefined }, valid_now: proj }).change, null);
});

test("a small projected change is worded with its direction", () => {
  assert.equal(similarKey(5.1), "m1.t.similarMore");
  assert.equal(similarKey(-5.1), "m1.t.similarFewer");
  assert.equal(similarKey(0), "m1.t.similarSame");
});

test("FEWS NET maps: a later answer fills only the map it brings, and another report replaces them all", () => {
  const S = (scenario: string, zones: string[] | null) => ({ scenario, zones });
  const have = { reporting_date: "2026-10-31", scenarios: [S("current", null), S("near_term", ["a"]), S("medium_term", null)] };
  const got = mergeFewsMaps(have, { reporting_date: "2026-10-31", scenarios: [S("current", null), S("near_term", null), S("medium_term", ["b"])] });
  assert.deepEqual(got.scenarios.map((s) => s.zones), [null, ["a"], ["b"]]);
  const next = { reporting_date: "2027-02-28", scenarios: [S("current", ["c"])] };
  assert.equal(mergeFewsMaps(have, next), next);
});

test("a FEWS NET range keeps its two ends", () => {
  assert.deepEqual(fewsRangeEnds(fews.people!), { low: 8_000_000, high: 9_000_000 });
  assert.deepEqual(fewsRangeEnds({ low: 15_000_000, high: null }), { low: 15_000_000, high: null });
  assert.deepEqual(fewsRangeEnds({ low: 0, high: 99_999 }), { low: 0, high: 100_000 });
});
