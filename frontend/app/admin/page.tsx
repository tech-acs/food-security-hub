import type { Metadata } from "next";
import { getI18n } from "@/lib/locale-server";
import { WorkspaceShell } from "@/components/WorkspaceShell";
import { AdminPanel } from "@/components/AdminPanel";

export const metadata: Metadata = { title: "Admin" };

export default async function AdminPage() {
  const { t } = await getI18n();
  return (
    <WorkspaceShell t={t} moduleId="M9" title={t("shell.admin.title")} body={t("shell.admin.body")}>
      <AdminPanel />
    </WorkspaceShell>
  );
}
