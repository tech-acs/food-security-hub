import Link from "next/link";
import { SiteTopBar } from "@/components/site/SiteChrome";
import { Brand } from "@/components/shell/Brand";
import { apiGet, PUBLIC_API_BASE } from "@/lib/api";
import { getI18n } from "@/lib/locale-server";
import type { Health } from "@/lib/types";

/** ECA contacts for the platform, shown in the footer. */
const CONTACTS = ["hunegnaw@un.org", "yonas.yigezu@un.org"];

/** Frame for the public site: the landing page and sign-in. */
export default async function SiteLayout({ children }: { children: React.ReactNode }) {
  const { t } = await getI18n();
  const health = await apiGet<Health>("/health");
  return (
    <div className="site">
      <SiteTopBar />
      <main id="main" tabIndex={-1} className="site__main">
        {children}
      </main>
      <footer className="site-foot">
        <div className="site-foot__inner">
          <div className="site-foot__about">
            <div className="site-foot__brand">
              <Brand title={t("app.title")} />
            </div>
            <p>{t("land.footer.about")}</p>
            <p className="small">{t("footer.text")}</p>
          </div>
          <nav aria-labelledby="sf-explore">
            <h2 id="sf-explore">{t("land.footer.explore")}</h2>
            <ul>
              <li><Link href="/overview">{t("nav.overview")}</Link></li>
              <li><Link href="/countries">{t("nav.countries")}</Link></li>
              <li><Link href="/commodities">{t("nav.commodities")}</Link></li>
              <li><Link href="/evidence">{t("nav.evidence")}</Link></li>
              <li><Link href="/library">{t("nav.library")}</Link></li>
            </ul>
          </nav>
          <nav aria-labelledby="sf-help">
            <h2 id="sf-help">{t("land.footer.help")}</h2>
            <ul>
              <li><Link href="/sources">{t("nav.sources")}</Link></li>
              <li><Link href="/#faq">{t("land.nav.faq")}</Link></li>
              <li><a href={`${PUBLIC_API_BASE}/docs`}>{t("nav.apiDocs")}</a></li>
              <li><Link href="/request-data">{t("acct.dr.title")}</Link></li>
              <li><Link href="/report">{t("acct.report.title")}</Link></li>
              <li><Link href="/signin">{t("land.signin")}</Link></li>
              <li><Link href="/register">{t("acct.requestAccess")}</Link></li>
            </ul>
          </nav>
          <div aria-labelledby="sf-contact" role="group">
            <h2 id="sf-contact">{t("land.footer.contact")}</h2>
            <ul>
              {CONTACTS.map((m) => (
                <li key={m}><a href={`mailto:${m}`}>{m}</a></li>
              ))}
            </ul>
          </div>
        </div>
        <p className="site-foot__meta small">{health.ok ? `v${health.data.version}` : ""}</p>
      </footer>
    </div>
  );
}
