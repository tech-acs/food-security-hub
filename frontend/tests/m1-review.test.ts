// The 24 December 2026 release review, on a fixed snapshot (tests/fixtures), so a new release cannot change the result.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { acuteEvidenceCounts, cellFor, comparable, coverageOf, ended, inForce, sdgReading, type M1Overview, type SdgTarget } from "../lib/m1.ts";

const snap = JSON.parse(readFileSync(new URL("./fixtures/west-africa-2026-12-24.json", import.meta.url), "utf8"));
const ov = {
  as_of: "2026-12-24", countries: [], measures: [], series: {}, acute: snap.acute, freshness: {}, findings_rules: "",
  validity_policy: { version: "t", acute: { applicability: "reference_period", full_coverage_min_pct: 80, partial_flag: "partial_area_coverage", validity: [], coverage: [] }, measures: { applicability: "indicator_freshness", rule: "" } },
} as unknown as M1Overview;
const share = (c: string, partial: boolean) => cellFor(ov, "acute_fi_phase3plus_share", c, 2026, "current", partial);

test("West Africa 2026: only Gambia and Senegal have broad coverage, too few for a median", () => {
  const shown = (snap.members as string[]).filter((c) => share(c, false)).sort();
  assert.deepEqual(shown, ["GMB", "SEN"]);
  const n = acuteEvidenceCounts(ov, snap.members, false, 2026);
  assert.equal(n.withEvidence, 15);
  assert.equal(n.broadInYear, 2);
  assert.ok(n.inYear >= n.broadInYear);
});

test("Nigeria January-May 2026 appears only when partial coverage is included, and never enters a median", () => {
  assert.equal(share("NGA", false), null);
  const c = share("NGA", true)!;
  assert.equal(c.v.toFixed(1), "41.8");
  assert.equal(Math.round(c.analysedShareOfNational!), 2);
  assert.equal(comparable(c), false);
});

test("an upcoming assessment is neither in force nor ended, and is not carried into the months before it", () => {
  assert.equal(inForce("upcoming"), false);
  assert.equal(ended("upcoming"), false);
  assert.equal(inForce("active"), true);
  assert.equal(ended("expired_projection"), true);
  const base = { phase3plus: 1, population_analysed: 90, share_phase3plus_pct: 1, analysed_share_of_national_pct: 95, flags: [], coverage: "full" };
  const jan = { ...ov, acute: { NGA: { national_population: 95, analyses: [
    { ...base, situation: "current", period_start: "2026-10-01", period_end: "2026-12-31", validity: "historical" },
    { ...base, situation: "projected", period_start: "2027-06-01", period_end: "2027-08-31", validity: "upcoming" }] } } } as unknown as M1Overview;
  assert.equal(coverageOf(jan, "NGA", null)?.cls, "upcoming");
});

test("Nigeria 2030 tracker: 11.44 million stunted children in 2024 against a benchmark of 6.91 million", () => {
  const tg: SdgTarget = { measure: "stunted_children_modelled", sdg: "2.2.1", kind: "relative", value: 0.6, baselineYear: 2012, unit: "number", cmp: "le" };
  const r = sdgReading(snap.stunted_children_modelled_NGA, tg);
  assert.equal(r.latest!.y, 2024);
  assert.equal((r.latest!.v / 1e6).toFixed(2), "11.44");
  assert.equal((r.target! / 1e6).toFixed(2), "6.91");
  assert.equal(r.status, "off_track");
});
