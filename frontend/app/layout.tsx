import type { Metadata } from "next";
import "./globals.css";
import { AppProviders } from "@/components/Providers";
import { DemoBanner } from "@/components/DemoBanner";
import { apiGet } from "@/lib/api";
import { getI18n } from "@/lib/locale-server";
import { THEME_BOOT } from "@/lib/theme";
import type { Health } from "@/lib/types";

export const metadata: Metadata = {
  title: { default: "ECA Food Security Hub", template: "%s · ECA Food Security Hub" },
  description: "Evidence on food-system conditions across the 54 ECA member States.",
};

/** Shell shared by the landing site, (site), and the working application, (app): each group adds its own frame. */
export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const { locale, t } = await getI18n();
  const health = await apiGet<Health>("/health");

  return (
    <html lang={locale} suppressHydrationWarning>
      <head>
        {/* applies a stored light/dark choice before first paint */}
        <script dangerouslySetInnerHTML={{ __html: THEME_BOOT }} />
      </head>
      <body>
        <a href="#main" className="skip-link">
          {t("skip")}
        </a>
        <AppProviders locale={locale}>
          {health.ok && health.data.demo_mode ? <DemoBanner text={t("demo.banner")} /> : null}
          {children}
        </AppProviders>
      </body>
    </html>
  );
}
