// Run: npm test
import { test } from "node:test";
import assert from "node:assert/strict";
import { acuteCell, changeOf, changeThresholds, coverageOf, divergingIndex, m1Href, phaseValue, type M1Analysis, type M1Overview } from "../lib/m1.ts";
import { jpegToPdf } from "../lib/pdf.ts";

const a: M1Analysis = {
  situation: "current",
  period_start: "2025-09-01",
  period_end: "2025-12-31",
  phase3plus: 300,
  population_analysed: 2000,
  share_phase3plus_pct: 15,
  phases: { "1": 1200, "2": 500, "3": 250, "4": 50, "5": 0, "3+": 300, "4+": 50 },
  phase_share_pct: { "1": 60, "2": 25, "3": 12.5, "4": 2.5, "5": 0, "3+": 15, "4+": 2.5 },
  areas_by_phase: { "1": 0, "2": 0, "3": 2, "4": 0, "5": 0 },
  highest_area_phase: 3,
  famine_areas: 0,
  analysed_share_of_national_pct: 40,
};
const ov = (analyses: M1Analysis[]): M1Overview => ({
  as_of: "2026-12-16",
  countries: [],
  measures: [],
  series: {},
  acute: { NGA: { analyses, national_population: 5000 } },
  validity_policy: { version: "t", acute: { applicability: "reference_period", full_coverage_min_pct: 80, partial_flag: "partial_area_coverage", validity: [], coverage: [] }, measures: { applicability: "indicator_freshness", rule: "" } },
  freshness: {},
  findings_rules: "",
});

test("phase values: people and shares by phase, 3+ from the analysis totals", () => {
  assert.equal(phaseValue(a, "4+", "people"), 50);
  assert.equal(phaseValue(a, "3+", "people"), 300);
  assert.equal(phaseValue(a, "1", "share"), 60);
  assert.equal(phaseValue(a, "3+", "share"), 15);
  assert.equal(phaseValue({ ...a, phases: undefined, phase_share_pct: undefined }, "4", "people"), null);
});

test("acute cells carry the analysis; the most severe area phase is a category", () => {
  // 40% of the national population: partial coverage, left out unless asked for
  assert.equal(acuteCell(ov([a]), "NGA", null, "current", (x) => x.highest_area_phase), null);
  const c = acuteCell(ov([a]), "NGA", null, "current", (x) => x.highest_area_phase, true);
  assert.equal(c?.v, 3);
  assert.equal(c?.coverage, "partial");
  assert.equal(c?.analysis?.famine_areas, 0);
  assert.equal(acuteCell(ov([a]), "NGA", null, "projected", (x) => x.highest_area_phase), null);
});

test("change: points for rates, per cent for people, diverging classes", () => {
  const now = { v: 20, y: 2025, p: "2025", flags: [] };
  const then = { v: 12, y: 2020, p: "2020", flags: [] };
  assert.equal(changeOf("%", now, then), 8);
  assert.equal(changeOf("persons", { ...now, v: 150 }, { ...then, v: 100 }), 50);
  assert.equal(changeOf("%", now, null), null);
  assert.deepEqual(changeThresholds("%"), [1, 5]);
  assert.equal(divergingIndex(8, [1, 5]), 4);
  assert.equal(divergingIndex(0.4, [1, 5]), 2);
  assert.equal(divergingIndex(-2, [1, 5]), 1);
  assert.equal(divergingIndex(-5, [1, 5]), 0);
});

test("coverage: partial under 80% of the national population; in force or historical by reference period; projection only", () => {
  assert.equal(coverageOf(ov([a]), "NGA", null)?.cls, "partial");
  const full = { ...a, analysed_share_of_national_pct: 95, validity: "historical" as const, coverage: "full" as const };
  assert.equal(coverageOf(ov([full]), "NGA", null)?.cls, "historical");
  assert.equal(coverageOf(ov([{ ...full, validity: "active" }]), "NGA", null)?.cls, "in_force");
  // the latest analysis has ended, but the projection after it is still to come
  const proj = { ...full, situation: "projected" as const, period_start: "2027-06-01", period_end: "2027-08-31", validity: "upcoming" as const };
  const both = coverageOf(ov([full, proj]), "NGA", null);
  assert.equal(both?.cls, "upcoming"); // not in force: its period has not started
  assert.equal(both?.analysis.situation, "projected");
  // a projection whose period has ended keeps nothing in force
  assert.equal(coverageOf(ov([full, { ...proj, validity: "expired_projection" }]), "NGA", null)?.cls, "historical");
  assert.equal(coverageOf(ov([{ ...a, situation: "projected" }]), "NGA", null)?.cls, "projected_only");
  assert.equal(coverageOf(ov([]), "NGA", null), null);
});

test("map state travels in the URL without defaults", () => {
  const base = { country: "NGA", group: "africa", measure: "acute_fi_phase3plus_share", year: null, situation: "current" as const };
  assert.equal(m1Href({ ...base, layer: "acute_share", phase: "3+", cmp: null }), "/modules/M1?country=NGA");
  assert.equal(m1Href({ ...base, layer: "acute_people", phase: "4+", cmp: 2020 }), "/modules/M1?country=NGA&layer=acute_people&phase=4%2B&cmp=2020");
});

test("one-page PDF: header, image object of the JPEG's size, and a valid xref", () => {
  const jpeg = new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 1, 2, 3, 0xff, 0xd9]);
  const pdf = jpegToPdf(jpeg, 1600, 900, "Phase 3+ (current), latest");
  const text = new TextDecoder("latin1").decode(pdf);
  assert.ok(text.startsWith("%PDF-1.4"));
  assert.match(text, /\/Width 1600 \/Height 900 .*\/Filter \/DCTDecode \/Length 9/);
  assert.match(text, /\/Title \(Phase 3\+ \\\(current\\\), latest\)/);
  const xref = Number(/startxref\n(\d+)/.exec(text)![1]);
  assert.equal(text.slice(xref, xref + 4), "xref");
  // every object offset points at "n 0 obj"
  const offs = [...text.slice(xref).matchAll(/^(\d{10}) 00000 n $/gm)].map((m) => Number(m[1]));
  assert.equal(offs.length, 6);
  offs.forEach((o, i) => assert.equal(text.slice(o, o + `${i + 1} 0 obj`.length), `${i + 1} 0 obj`));
});
