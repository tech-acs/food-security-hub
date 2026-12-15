import type { Metadata } from "next";
import { Suspense } from "react";
import { getI18n } from "@/lib/locale-server";
import { InviteForm } from "@/components/account/InviteForm";

export const metadata: Metadata = { title: "Accept your invitation", referrer: "no-referrer" };

export default async function InvitePage() {
  const { t } = await getI18n();
  return (
    <div className="signin">
      <div className="page-header">
        <h1>{t("acct.inviteTitle")}</h1>
        <p className="lede">{t("acct.inviteIntro")}</p>
      </div>
      <div className="card">
        <Suspense fallback={<p>{t("state.loading")}</p>}>
          <InviteForm />
        </Suspense>
      </div>
    </div>
  );
}
