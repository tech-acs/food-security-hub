import Link from "next/link";
import { apiGet } from "@/lib/api";
import { getI18n, pageTitle } from "@/lib/locale-server";
import type { CountrySummary } from "@/lib/types";
import { ErrorState } from "@/components/States";
import { NewPolicyBrief } from "@/components/policy/NewPolicyBrief";
import { placeName } from "@/lib/i18n";

export const generateMetadata = pageTitle("pb.new.title", { robots: { index: false } });

export default async function NewBriefPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const { country } = await searchParams;
  const { locale, t } = await getI18n();
  const res = await apiGet<CountrySummary[]>("/api/v1/countries");
  const countries = res.ok ? res.data.map((c) => ({ iso3: c.iso3, name: placeName(locale, c.name_en, c.name_fr) })).sort((a, b) => a.name.localeCompare(b.name, locale)) : [];
  return (
    <>
      <p className="breadcrumb">
        <Link href="/modules/M1">M1</Link>
      </p>
      <div className="page-header">
        <h1>{t("pb.new.title")}</h1>
        <p className="lede">{t("pb.new.lead")}</p>
      </div>
      {res.ok ? <NewPolicyBrief countries={countries} initial={countries.some((c) => c.iso3 === country) ? String(country) : ""} /> : <ErrorState t={t} status={res.status} message={res.message} />}
    </>
  );
}
