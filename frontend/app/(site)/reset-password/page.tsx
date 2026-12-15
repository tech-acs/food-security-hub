import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { getI18n } from "@/lib/locale-server";
import { ResetPassword } from "@/components/account/ResetPassword";

export const metadata: Metadata = { title: "Reset your password", referrer: "no-referrer" };

export default async function ResetPasswordPage() {
  const { t } = await getI18n();
  return (
    <div className="signin">
      <div className="page-header">
        <h1>{t("acct.resetTitle")}</h1>
      </div>
      <div className="card">
        <Suspense fallback={<p>{t("state.loading")}</p>}>
          <ResetPassword />
        </Suspense>
      </div>
      <p className="small muted">
        <Link href="/signin">{t("auth.signIn")}</Link>
      </p>
    </div>
  );
}
