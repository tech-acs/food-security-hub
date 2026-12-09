import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { ModuleView } from "@/components/ModuleView";
import { apiGet } from "@/lib/api";
import { getI18n } from "@/lib/locale-server";
import type { ModuleDetail } from "@/lib/types";
import { ErrorState, LoadingState } from "@/components/States";
import { TradeCoverageGrid } from "@/components/TradeCoverageGrid";
import { Suspense } from "react";

const IDS = new Set(["M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8", "M9"]);

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }): Promise<Metadata> {
  const { id } = await params;
  return { title: id.toUpperCase() };
}

export default async function ModulePage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { id: raw } = await params;
  const sp = await searchParams;
  const id = raw.toUpperCase();
  if (!IDS.has(id)) notFound();
  const { locale, t } = await getI18n();
  const res = await apiGet<ModuleDetail>(`/api/v1/modules/${encodeURIComponent(id)}`);
  if (!res.ok) {
    if (res.status === 404) notFound();
    return (
      <>
        <h1>{id}</h1>
        <ErrorState t={t} status={res.status} message={res.message} />
      </>
    );
  }
  return (
    <>
      <ModuleView module={res.data} locale={locale} t={t} />
      {id === "M4" ? (
        <section aria-labelledby="trade-cov" id="trade-cov-section">
          <h2 id="trade-cov">{t("trade.title")}</h2>
          <p className="muted small">{t("trade.intro")}</p>
          <Suspense fallback={<LoadingState label={t("state.loading")} />}>
            <TradeCoverageGrid commodity={typeof sp.commodity === "string" ? sp.commodity : "wheat"} locale={locale} t={t} />
          </Suspense>
        </section>
      ) : null}
    </>
  );
}
