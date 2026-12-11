import { apiGet } from "@/lib/api";
import { coverageCsv, parseFilter, sliceCoverage } from "@/lib/coverage";
import type { AvailabilityMatrix, RecSummary } from "@/lib/types";
import { getServerToken } from "@/lib/auth-server";

// CSV of the overview's current coverage slice. Coverage metadata only (which countries hold which indicators,
// with dates and status), never observation values, so it carries no source reuse restriction.
export async function GET(req: Request) {
  const url = new URL(req.url);
  const token = await getServerToken();
  const [matrix, recs] = await Promise.all([
    apiGet<AvailabilityMatrix>("/api/v1/availability-matrix", undefined, token),
    apiGet<RecSummary[]>("/api/v1/recs"),
  ]);
  if (!matrix.ok || !recs.ok) {
    const msg = !matrix.ok ? matrix.message : !recs.ok ? recs.message : "";
    return new Response(`Coverage could not be loaded: ${msg}\n`, { status: 503, headers: { "Content-Type": "text/plain; charset=utf-8" } });
  }
  const m = matrix.data;
  const filter = parseFilter(Object.fromEntries(url.searchParams), {
    iso3: new Set(m.countries.map((c) => c.iso3)),
    recs: new Set(recs.data.map((r) => r.code)),
    modules: new Set(["M1", "M2", "M3", "M4", "M5", "M6"]),
    indicators: new Set(m.indicators.map((i) => i.id)),
  });
  const rows = sliceCoverage(m, filter, Object.fromEntries(recs.data.map((r) => [r.code, r.members])), Object.fromEntries(m.countries.map((c) => [c.iso3, c.name_en])));
  const now = new Date().toISOString();
  const body = coverageCsv(rows, filter, now, m.definitions ?? {});
  const slug = [filter.geo.replace(":", "-"), filter.module, filter.indicator, filter.since].filter(Boolean).join("_").toLowerCase();
  return new Response("﻿" + body, {
    headers: {
      "Content-Type": "text/csv; charset=utf-8",
      "Content-Disposition": `attachment; filename="fsh-coverage_${slug || "africa"}_${now.slice(0, 10)}.csv"`,
      "Cache-Control": "no-store",
    },
  });
}
