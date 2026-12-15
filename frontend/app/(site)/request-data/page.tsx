import type { Metadata } from "next";
import { apiGet } from "@/lib/api";
import { getI18n } from "@/lib/locale-server";
import { groupOptions } from "@/lib/country-groups";
import type { CountryGroups, ModuleSummary } from "@/lib/types";
import { RequestDataForm } from "@/components/account/RequestDataForm";

export const metadata: Metadata = { title: "Request data" };

export default async function RequestDataPage() {
  const { locale, t } = await getI18n();
  // The indicator picker; if the API is unavailable the form still works with a free-text description.
  const [mods, inds, grp] = await Promise.all([
    apiGet<ModuleSummary[]>("/api/v1/modules"),
    apiGet<{ id: string; name: string; module_id: string }[]>("/api/v1/indicators"),
    apiGet<CountryGroups>("/api/v1/country-groups"),
  ]);
  const modules = mods.ok ? mods.data.map((m) => ({ id: m.id, name: m.name })) : [];
  const groups = grp.ok ? groupOptions(grp.data, locale) : null;
  const indicators = inds.ok ? inds.data.map((i) => ({ id: i.id, name: i.name, module_id: i.module_id })) : [];
  return (
    <div className="signin signin--wide">
      <div className="page-header">
        <h1>{t("acct.dr.title")}</h1>
        <p className="lede">{t("acct.dr.intro")}</p>
      </div>
      <div className="card">
        <RequestDataForm modules={modules} indicators={indicators} groups={groups} />
      </div>
    </div>
  );
}
