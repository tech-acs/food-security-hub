import Link from "next/link";
import { getI18n } from "@/lib/locale-server";

export default async function NotFound() {
  const { t } = await getI18n();
  return (
    <>
      <h1>{t("state.notFound")}</h1>
      <p>{t("state.notFoundBody")}</p>
      <p>
        <Link href="/">{t("nav.overview")}</Link>
      </p>
    </>
  );
}
