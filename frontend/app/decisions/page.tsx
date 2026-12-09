import type { Metadata } from "next";
import { getI18n } from "@/lib/locale-server";
import { WorkspaceShell } from "@/components/WorkspaceShell";

export const metadata: Metadata = { title: "Decisions" };

export default async function DecisionsPage() {
  const { t } = await getI18n();
  return <WorkspaceShell t={t} moduleId="M9" title={t("shell.decisions.title")} body={t("shell.decisions.body")} />;
}
