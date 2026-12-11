import { cookies } from "next/headers";
import { AppShell } from "@/components/shell/AppShell";
import { apiGet, PUBLIC_API_BASE } from "@/lib/api";
import { getI18n } from "@/lib/locale-server";
import type { Health } from "@/lib/types";

/** Frame for the working pages: top bar, collapsible left sidebar (state kept in cookies) and footer. */
export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const { t } = await getI18n();
  const jar = await cookies();
  const collapsed = jar.get("fsh_sidebar")?.value === "1";
  const closedGroups = decodeURIComponent(jar.get("fsh_nav_closed")?.value ?? "")
    .split(",")
    .filter((g) => ["explore", "modules", "work"].includes(g));
  const health = await apiGet<Health>("/health");

  return (
    <AppShell
      initialCollapsed={collapsed}
      initialClosedGroups={closedGroups}
      footer={
        <footer className="app-footer">
          <p>
            {t("footer.text")} {t("footer.api")}: <a href={`${PUBLIC_API_BASE}/docs`}>{PUBLIC_API_BASE}</a>
            {health.ok ? ` · v${health.data.version}` : ""}
          </p>
        </footer>
      }
    >
      {children}
    </AppShell>
  );
}
