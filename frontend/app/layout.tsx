import type { Metadata } from "next";
import "./globals.css";
import { AppProviders } from "@/components/Providers";
import { DemoBanner } from "@/components/DemoBanner";
import { apiGet } from "@/lib/api";
import { textDirection, UNREVIEWED } from "@/lib/i18n";
import { getI18n } from "@/lib/locale-server";
import { THEME_BOOT } from "@/lib/theme";
import type { Health } from "@/lib/types";

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getI18n();
  return {
    title: { default: t("app.title"), template: `%s · ${t("app.title")}` },
    description: `${t("app.tagline")}.`,
  };
}

/** Shell shared by the landing site, (site), and the working application, (app): each group adds its own frame. */
export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const { locale, t } = await getI18n();
  const health = await apiGet<Health>("/health");

  return (
    <html lang={locale} dir={textDirection(locale)} suppressHydrationWarning>
      <head>
        {/* applies a stored light/dark choice before first paint */}
        <script dangerouslySetInnerHTML={{ __html: THEME_BOOT }} />
      </head>
      <body>
        <a href="#main" className="skip-link">
          {t("skip")}
        </a>
        <AppProviders locale={locale}>
          {UNREVIEWED.includes(locale) ? <aside className="lang-notice" aria-label={t("lang.menu")}>{t("lang.notice")}</aside> : null}
          {health.ok && health.data.demo_mode ? <DemoBanner text={t("demo.banner")} /> : null}
          {children}
        </AppProviders>
      </body>
    </html>
  );
}
