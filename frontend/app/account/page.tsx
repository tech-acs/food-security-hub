import type { Metadata } from "next";
import { Suspense } from "react";
import { getI18n } from "@/lib/locale-server";
import { AccountPanel } from "@/components/account/AccountPanel";

export const metadata: Metadata = { title: "Account" };

export default async function AccountPage() {
  const { t } = await getI18n();
  return (
    <div className="signin signin--wide">
      <div className="page-header">
        <h1>{t("account.title")}</h1>
        <p className="lede">{t("account.intro")}</p>
      </div>
      <Suspense fallback={<p>{t("state.loading")}</p>}>
        <AccountPanel />
      </Suspense>
    </div>
  );
}
