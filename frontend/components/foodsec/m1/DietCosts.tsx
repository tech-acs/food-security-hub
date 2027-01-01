"use client";

import { useI18n } from "@/components/Providers";
import { fmtNumber } from "@/lib/format";
import type { M1Pt } from "@/lib/m1";
import { TrendChart } from "./TrendChart";

/** What a healthy diet costs and the share of people who cannot afford it, over time. Modules 1 and 3 draw the same series
 * of the same answer. */
export function DietCosts({ series, name }: { series: Record<string, M1Pt[]> | undefined; name: string }) {
  const { locale, t } = useI18n();
  const pts = (id: string) => series?.[id] ?? [];
  return (
    <div className="small-multiples">
      <TrendChart title={`${t("m1.d.cost")} · ${name}`} fmt={(v) => `${fmtNumber(v, locale, 2)}`} series={[{ key: "c", label: t("m1.m.healthy_diet_cost_ppp"), kind: "line", slot: 1, pts: pts("healthy_diet_cost_ppp") }]} note={t("m1.d.costNote")} />
      <TrendChart title={`${t("m1.d.unaff")} · ${name}`} fmt={(v, p) => `${p?.f?.includes("below_threshold") ? `${t("fs.below")} ` : ""}${fmtNumber(v, locale, 1)}%`} series={[{ key: "u", label: t("m1.m.healthy_diet_unaffordable_pct"), kind: "line", slot: 1, pts: pts("healthy_diet_unaffordable_pct") }]} />
    </div>
  );
}
