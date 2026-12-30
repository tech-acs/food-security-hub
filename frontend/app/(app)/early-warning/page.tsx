import Link from "next/link";
import { Suspense } from "react";
import { apiGet } from "@/lib/api";
import { getI18n, pageTitle } from "@/lib/locale-server";
import type { CountrySummary, WatchRule } from "@/lib/types";
import { ErrorState, LoadingState } from "@/components/States";
import { ExperimentalNotice, WatchRules } from "@/components/watch/WatchRules";
import { AlertQueue } from "@/components/watch/AlertQueue";
import { placeName } from "@/lib/i18n";

export const generateMetadata = pageTitle("ew.title");

export default async function EarlyWarningPage() {
  const { locale, t } = await getI18n();
  const [rules, countries] = await Promise.all([
    apiGet<WatchRule[]>("/api/v1/watch/rules"),
    apiGet<CountrySummary[]>("/api/v1/countries"),
  ]);
  const ruleOptions = rules.ok ? rules.data.map((r) => ({ id: r.id, version: r.version, title: r.title, active: r.active })) : [];
  const countryOptions = countries.ok
    ? countries.data
        .map((c) => ({ iso3: c.iso3, name: placeName(locale, c.name_en, c.name_fr) }))
        .sort((a, b) => a.name.localeCompare(b.name, locale))
    : [];

  return (
    <>
      <div className="page-header">
        <p className="eyebrow">
          <Link href="/modules/M7">M7</Link> · <Link href="/modules/M5">M5</Link> · <Link href="/modules/M3">M3</Link>
        </p>
        <h1>{t("ew.title")}</h1>
        <p className="lede">{t("ew.intro")}</p>
      </div>
      <ExperimentalNotice t={t} />
      <nav aria-label={t("ew.onThisPage")} className="jump-links small">
        <a href="#ew-queue-h">{t("ew.queue")}</a> · <a href="#rules-h">{t("ew.rules")}</a>
      </nav>
      <Suspense fallback={<LoadingState label={t("state.loading")} />}>
        <AlertQueue rules={ruleOptions} countries={countryOptions} />
      </Suspense>
      {rules.ok ? (
        <WatchRules rules={rules.data} t={t} locale={locale} />
      ) : (
        <section aria-labelledby="rules-h">
          <h2 id="rules-h">{t("ew.rules")}</h2>
          <ErrorState t={t} status={rules.status} message={rules.message} />
        </section>
      )}
    </>
  );
}
