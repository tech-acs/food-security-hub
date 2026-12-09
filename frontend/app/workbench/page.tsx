import type { Metadata } from "next";
import Link from "next/link";
import { apiGet } from "@/lib/api";
import { getI18n } from "@/lib/locale-server";
import type { CountrySummary, RecSummary, Vocabularies } from "@/lib/types";
import { ErrorState } from "@/components/States";
import { Workbench } from "@/components/workbench/Workbench";

export const metadata: Metadata = { title: "Workbench" };

export default async function WorkbenchPage() {
  const { locale, t } = await getI18n();
  const [countries, recs, vocab] = await Promise.all([
    apiGet<CountrySummary[]>("/api/v1/countries"),
    apiGet<RecSummary[]>("/api/v1/recs"),
    apiGet<Vocabularies>("/api/v1/vocabularies"),
  ]);

  return (
    <>
      <div className="page-header">
        <p className="eyebrow">
          <Link href="/modules/M3">M3</Link> · <Link href="/modules/M4">M4</Link> · <Link href="/modules/M9">M9</Link>
        </p>
        <h1>{t("shell.workbench.title")}</h1>
        <p className="lede">{t("wb.intro")}</p>
      </div>
      <div className="callout callout--info">
        <span className="callout__icon" aria-hidden="true">
          ○
        </span>
        <p>{t("wb.reviewLater")}</p>
      </div>
      {!countries.ok || !recs.ok || !vocab.ok ? (
        <ErrorState
          t={t}
          status={!countries.ok ? countries.status : !recs.ok ? recs.status : !vocab.ok ? vocab.status : null}
          message={[countries, recs, vocab].map((r) => (!r.ok ? r.message : "")).filter(Boolean).join(" · ")}
        />
      ) : (
        <Workbench
          countries={countries.data
            .map((c) => ({ iso3: c.iso3, name: locale === "fr" ? c.name_fr : c.name_en }))
            .sort((a, b) => a.name.localeCompare(b.name, locale))}
          recs={recs.data.map((r) => ({ code: r.code, name: locale === "fr" ? r.name_fr : r.name_en, members: r.members }))}
          priceTypes={vocab.data.price_type}
        />
      )}
    </>
  );
}
