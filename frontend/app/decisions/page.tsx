import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { getI18n } from "@/lib/locale-server";
import { LoadingState } from "@/components/States";
import { DecisionRegister } from "@/components/register/DecisionRegister";

export const metadata: Metadata = { title: "Decisions" };

export default async function DecisionsPage() {
  const { t } = await getI18n();
  return (
    <>
      <div className="page-header">
        <p className="eyebrow">
          <Link href="/modules/M9">M9</Link> · M5
        </p>
        <h1>{t("shell.decisions.title")}</h1>
        <p className="lede">{t("reg.intro")}</p>
      </div>
      <Suspense fallback={<LoadingState label={t("state.loading")} />}>
        <DecisionRegister />
      </Suspense>
    </>
  );
}
