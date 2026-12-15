import type { Metadata } from "next";
import Link from "next/link";
import { getI18n } from "@/lib/locale-server";
import { RegisterForm } from "@/components/account/RegisterForm";

export const metadata: Metadata = { title: "Request access" };

export default async function RegisterPage() {
  const { t } = await getI18n();
  return (
    <div className="signin">
      <div className="page-header">
        <h1>{t("acct.requestAccess")}</h1>
        <p className="lede">{t("acct.registerIntro")}</p>
      </div>
      <ol className="small">
        <li>{t("acct.registerStep1")}</li>
        <li>{t("acct.registerStep2")}</li>
        <li>{t("acct.registerStep3")}</li>
      </ol>
      <div className="card">
        <RegisterForm />
      </div>
      <p className="small muted">
        {t("acct.haveAccount")} <Link href="/signin">{t("auth.signIn")}</Link>
      </p>
    </div>
  );
}
