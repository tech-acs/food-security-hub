import type { Metadata } from "next";
import { Suspense } from "react";
import { getI18n } from "@/lib/locale-server";
import { ReportForm } from "@/components/account/ReportForm";

export const metadata: Metadata = { title: "Report a problem" };

export default async function ReportPage() {
  const { t } = await getI18n();
  return (
    <div className="signin signin--wide">
      <div className="page-header">
        <h1>{t("acct.report.title")}</h1>
        <p className="lede">{t("acct.report.intro")}</p>
      </div>
      <div className="card">
        <Suspense fallback={<p>{t("state.loading")}</p>}>
          <ReportForm />
        </Suspense>
      </div>
    </div>
  );
}
