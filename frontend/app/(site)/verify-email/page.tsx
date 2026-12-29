import { Suspense } from "react";
import { getI18n, pageTitle } from "@/lib/locale-server";
import { VerifyEmail } from "@/components/account/VerifyEmail";

export const generateMetadata = pageTitle("acct.confirmTitle", { referrer: "no-referrer" });

export default async function VerifyEmailPage() {
  const { t } = await getI18n();
  return (
    <div className="signin">
      <div className="page-header">
        <h1>{t("acct.confirmTitle")}</h1>
      </div>
      <div className="card">
        <Suspense fallback={<p>{t("state.loading")}</p>}>
          <VerifyEmail />
        </Suspense>
      </div>
    </div>
  );
}
