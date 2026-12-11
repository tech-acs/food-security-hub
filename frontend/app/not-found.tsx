import Link from "next/link";
import { getI18n } from "@/lib/locale-server";
import { Brand } from "@/components/shell/Brand";

export default async function NotFound() {
  const { t } = await getI18n();
  return (
    <main id="main" tabIndex={-1} className="not-found">
      <div className="brand-inline">
        <Brand title={t("app.title")} />
      </div>
      <h1>{t("state.notFound")}</h1>
      <p>{t("state.notFoundBody")}</p>
      <p className="btn-row">
        <Link className="btn" href="/overview">
          {t("nav.overview")}
        </Link>
        <Link className="btn btn--secondary" href="/">
          {t("land.back")}
        </Link>
      </p>
    </main>
  );
}
