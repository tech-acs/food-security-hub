// Run: npm test  (node --experimental-strip-types --test tests/)
import { test } from "node:test";
import assert from "node:assert/strict";
import { coverageCsv, overviewQuery, parseFilter, sliceCoverage, sortRows } from "../lib/coverage.ts";
import type { AvailabilityMatrix } from "../lib/types.ts";

const matrix: AvailabilityMatrix = {
  countries: [
    { iso3: "ETH", name_en: "Ethiopia" },
    { iso3: "KEN", name_en: "Kenya" },
    { iso3: "CPV", name_en: "Cabo Verde", is_island: true },
    { iso3: "NGA", name_en: "Nigeria" },
  ],
  indicators: [
    { id: "import_value", name: "Import value", module_id: "M4" },
    { id: "refugees_hosted", name: "Refugees hosted", module_id: "M6" },
  ],
  cells: [
    // a legitimate reported zero is an available value (n counts records, not the value)
    { iso3: "ETH", indicator_id: "import_value", availability: "available", freshness: "stale", first: "2020-01-01", last: "2024-12-31", n: 1 },
    // a reporting-gap placeholder never becomes an available cell: the API reports it as missing
    { iso3: "KEN", indicator_id: "import_value", availability: "missing", freshness: "unknown", last: null, n: 0, missing_category: "no_value_returned" },
    { iso3: "CPV", indicator_id: "import_value", availability: "missing", freshness: "unknown", last: null, n: 0, missing_category: "not_acquired" },
    { iso3: "NGA", indicator_id: "import_value", availability: "available", freshness: "expired", first: "2015-01-01", last: "2019-12-31", n: 3 },
    { iso3: "ETH", indicator_id: "refugees_hosted", availability: "available", freshness: "future_dated", first: "2001-12-31", last: "2026-12-31", n: 26, flags: ["period_basis_unconfirmed"] },
    { iso3: "KEN", indicator_id: "refugees_hosted", availability: "missing", freshness: "unknown", last: null, n: 0, missing_category: "failed_retrieval" },
    { iso3: "CPV", indicator_id: "refugees_hosted", availability: "missing", freshness: "unknown", last: null, n: 0 },
    { iso3: "NGA", indicator_id: "refugees_hosted", availability: "available", freshness: "current", first: "2001-12-31", last: "2025-12-31", n: 25 },
  ],
};
const names = { ETH: "Ethiopia", KEN: "Kenya", CPV: "Cabo Verde", NGA: "Nigeria" };
const recs = { IGAD: ["ETH", "KEN", "SOM"] };
const all = { geo: "AFRICA", module: null, indicator: null, since: null };

test("placeholders do not inflate coverage and reasons are kept", () => {
  const [imp] = sliceCoverage(matrix, { ...all, indicator: "import_value" }, recs, names);
  assert.deepEqual(imp.withData.map((w) => w.iso3), ["ETH", "NGA"]);
  assert.deepEqual(imp.missing.map((m) => [m.iso3, m.reason]), [["KEN", "no_value_returned"], ["CPV", "not_acquired"]]);
  assert.equal(imp.total, 4);
});

test("a projection is counted as one, apart from unconfirmed dates", () => {
  const m = { ...matrix, cells: matrix.cells.map((c) => (c.iso3 === "NGA" && c.indicator_id === "refugees_hosted" ? { ...c, freshness: "projection" as const } : c)) };
  const [ref] = sliceCoverage(m, { ...all, indicator: "refugees_hosted" }, recs, names);
  assert.deepEqual([ref.freshness.projection, ref.freshness.future_dated, ref.freshness.current], [1, 1, 0]);
});

test("REC geography limits the scope to member States present in the matrix", () => {
  const [imp] = sliceCoverage(matrix, { ...all, geo: "rec:IGAD", indicator: "import_value" }, recs, names);
  assert.equal(imp.total, 2); // SOM is not in this matrix
  assert.deepEqual(imp.withData.map((w) => w.iso3), ["ETH"]);
});

test("period filter reports older data as before_period instead of hiding it", () => {
  const [imp] = sliceCoverage(matrix, { ...all, indicator: "import_value", since: 2022 }, recs, names);
  assert.deepEqual(imp.withData.map((w) => w.iso3), ["ETH"]);
  assert.deepEqual(imp.missing.find((m) => m.iso3 === "NGA"), { iso3: "NGA", name: "Nigeria", reason: "before_period", last: "2019-12-31" });
});

test("future-dated reference periods are counted separately from current, flags survive", () => {
  const [ref] = sliceCoverage(matrix, { ...all, indicator: "refugees_hosted" }, recs, names);
  assert.equal(ref.freshness.future_dated, 1);
  assert.equal(ref.freshness.current, 1);
  assert.deepEqual(ref.withData.find((w) => w.iso3 === "ETH")?.flags, ["period_basis_unconfirmed"]);
  assert.equal(ref.missing.find((m) => m.iso3 === "CPV")?.reason, "no_source");
});

test("CSV export carries the filter, definitions, dates, flags and escapes text", () => {
  const rows = sliceCoverage(matrix, { ...all, module: "M6" }, recs, { ...names, ETH: 'Ethiopia, "Federal"' });
  const csv = coverageCsv(rows, { ...all, module: "M6" }, "2026-12-11T00:00:00Z", { freshness: "current, stale or expired" });
  assert.match(csv, /module=M6/);
  assert.match(csv, /# freshness: current, stale or expired/);
  assert.match(csv, /refugees_hosted,Refugees hosted,M6,ETH,"Ethiopia, ""Federal""",available,future_dated,2001-12-31,2026-12-31,26,period_basis_unconfirmed/);
  assert.match(csv, /refugees_hosted,Refugees hosted,M6,KEN,Kenya,missing,failed_retrieval/);
});

test("sorting by missing count, then name", () => {
  const rows = sortRows(sliceCoverage(matrix, all, recs, names), "missing", "en");
  assert.deepEqual(rows.map((r) => r.id), ["import_value", "refugees_hosted"]);
  assert.deepEqual(sortRows(rows, "name", "en").map((r) => r.id), ["import_value", "refugees_hosted"]);
});

test("URL state round-trips and unknown values fall back to safe defaults", () => {
  const known = { iso3: new Set(["ETH"]), recs: new Set(["IGAD"]), modules: new Set(["M4"]), indicators: new Set(["import_value"]) };
  const q = overviewQuery({ geo: "rec:IGAD", module: "M4", indicator: "import_value", since: 2020, sort: "latest", view: "map" });
  const sp = Object.fromEntries(new URLSearchParams(q.slice(1)));
  assert.deepEqual(parseFilter(sp, known), { geo: "rec:IGAD", module: "M4", indicator: "import_value", since: 2020 });
  assert.deepEqual(parseFilter({ geo: "XXX", module: "M99", indicator: "nope", since: "abc" }, known), all);
  assert.equal(overviewQuery(all), "");
});

test("ECA groupings filter the slice, and older rec: links resolve to the same grouping", () => {
  const known = { iso3: new Set(["ETH"]), recs: new Set(["IGAD", "CEN-SAD"]), modules: new Set(["M4"]), indicators: new Set(["import_value"]), groups: new Set(["igad", "cen_sad", "sro_eastern"]) };
  assert.equal(parseFilter({ geo: "grp:sro_eastern" }, known).geo, "grp:sro_eastern");
  assert.equal(parseFilter({ geo: "rec:CEN-SAD" }, known).geo, "grp:cen_sad");
  assert.equal(parseFilter({ geo: "grp:nowhere" }, known).geo, "AFRICA");
  const members = { igad: ["ETH", "KEN"] };
  const [imp] = sliceCoverage(matrix, { ...all, geo: "grp:igad", indicator: "import_value" }, members, names);
  assert.equal(imp.total, 2);
});
