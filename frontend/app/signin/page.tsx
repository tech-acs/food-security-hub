import type { Metadata } from "next";
import { Suspense } from "react";
import { getI18n } from "@/lib/locale-server";
import { SignInForm } from "@/components/SignInForm";

export const metadata: Metadata = { title: "Sign in" };

export default async function SignInPage() {
  const { t } = await getI18n();
  return (
    <div className="signin">
      <div className="page-header">
        <h1>{t("auth.signIn")}</h1>
        <p className="lede">{t("auth.intro")}</p>
      </div>
      <div className="card">
        <Suspense fallback={<p>{t("state.loading")}</p>}>
          <SignInForm />
        </Suspense>
      </div>
      <p className="small muted">{t("auth.tokenNote")}</p>
    </div>
  );
}
