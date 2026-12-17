// Run: npm test
import { test } from "node:test";
import assert from "node:assert/strict";
import { cellFor, classIndex, comparable, earlierPoint, fill, m1Href, median, pickAnalysis, tone, toCsv, yearsOf, type M1Analysis, type M1Overview } from "../lib/m1.ts";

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
