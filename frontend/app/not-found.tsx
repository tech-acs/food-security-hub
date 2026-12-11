import Link from "next/link";
import { getI18n } from "@/lib/locale-server";

export default async function NotFound() {
  const { t } = await getI18n();
  return (
    <main id="main" tabIndex={-1} className="not-found">
      <p className="brand-inline">
        <span className="brand__mark" aria-hidden="true">
          ECA
        </span>{" "}
        {t("app.title")}
      </p>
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
