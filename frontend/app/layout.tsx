import type { Metadata } from "next";
import "./globals.css";
import { AppProviders } from "@/components/Providers";
import { SiteHeader } from "@/components/SiteHeader";
import { DemoBanner } from "@/components/DemoBanner";
import { apiGet, PUBLIC_API_BASE } from "@/lib/api";
import { getI18n } from "@/lib/locale-server";
import type { Health, ModuleSummary } from "@/lib/types";

export const metadata: Metadata = {
  title: { default: "ECA Food Security Hub", template: "%s · ECA Food Security Hub" },
  description: "Evidence on food-system conditions across the 54 ECA member States.",
};

const MODULE_IDS = ["M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8", "M9"];

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const { locale, t } = await getI18n();
  const [health, modules] = await Promise.all([apiGet<Health>("/health"), apiGet<ModuleSummary[]>("/api/v1/modules")]);
  const nav = modules.ok
    ? modules.data.map((m) => ({ id: m.id, name: m.name }))
    : MODULE_IDS.map((id) => ({ id, name: "" }));

  return (
    <html lang={locale}>
      <body>
        <a href="#main" className="skip-link">
          {t("skip")}
        </a>
        <AppProviders locale={locale}>
          {health.ok && health.data.demo_mode ? <DemoBanner text={t("demo.banner")} /> : null}
          <SiteHeader modules={nav} />
          <main id="main" tabIndex={-1}>
            {children}
          </main>
          <footer className="site-footer">
            <p>
              {t("footer.text")} {t("footer.api")}: <a href={`${PUBLIC_API_BASE}/docs`}>{PUBLIC_API_BASE}</a>
              {health.ok ? ` · v${health.data.version}` : ""}
            </p>
          </footer>
        </AppProviders>
      </body>
    </html>
  );
}
