import type { Metadata } from "next";
import Link from "next/link";
import { getI18n } from "@/lib/locale-server";
import { AdminPanel } from "@/components/AdminPanel";

export const metadata: Metadata = { title: "Admin" };

export default async function AdminPage() {
  const { t } = await getI18n();
  return (
    <>
      <div className="page-header">
        <p className="eyebrow">
          <Link href="/modules/M9">M9</Link>
        </p>
        <h1>{t("shell.admin.title")}</h1>
        <p className="lede">{t("shell.admin.body")}</p>
      </div>
      <AdminPanel />
    </>
  );
}
