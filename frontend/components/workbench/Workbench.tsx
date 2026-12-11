"use client";

import Link from "next/link";
import { useAuth, useI18n } from "../Providers";
import { PriceWorkflowPanel } from "./PriceWorkflowPanel";
import { SupplyWorkflowPanel } from "./SupplyWorkflowPanel";
import { VerificationPanel } from "../verification/VerificationPanel";

export interface WorkbenchContext {
  workflow?: "price" | "supply";
  iso3?: string;
  rec?: string;
  commodity?: string;
  year?: string;
}

export function Workbench({
  countries,
  recs,
  priceTypes,
  context = {},
}: {
  countries: { iso3: string; name: string }[];
  recs: { code: string; name: string; members: string[] }[];
  priceTypes: string[];
  /** Selection carried in the URL from the landing page or a profile; preserved through sign-in. */
  context?: WorkbenchContext;
}) {
  const { t } = useI18n();
  const { auth } = useAuth();
  const here = `/workbench${toQuery(context)}${context.workflow === "supply" ? "#wb-m4" : context.workflow === "price" ? "#wb-m3" : ""}`;

  if (!auth) {
    const countryName = countries.find((c) => c.iso3 === context.iso3)?.name;
    const recName = recs.find((r) => r.code === context.rec)?.name;
    const chosen =
      context.workflow === "price" && countryName
        ? `${t("prio.price.t")}: ${countryName}`
        : context.workflow === "supply" && recName
          ? `${t("prio.supply.t")}: ${recName}${context.commodity ? `, ${context.commodity}` : ""}${context.year ? `, ${context.year}` : ""}`
          : null;
    return (
      <div className="callout callout--warning" role="status">
        <span className="callout__icon" aria-hidden="true">
          !
        </span>
        <div>
          <p className="callout__title">{t("auth.required")}</p>
          <p>{t("wb.signedOut")}</p>
          {chosen ? (
            <p>
              {t("wb.selectionKept")}: <strong>{chosen}</strong>
            </p>
          ) : null}
          <p>
            <Link className="btn" href={`/signin?next=${encodeURIComponent(here)}`}>
              {t("auth.signIn")}
            </Link>{" "}
            {context.workflow === "price" && context.iso3 ? (
              <Link className="btn btn--secondary" href={`/countries/${context.iso3}#mpp-h`}>
                {t("wb.explorePublic")}
              </Link>
            ) : context.workflow === "supply" ? (
              <Link className="btn btn--secondary" href={`/modules/M4?commodity=${encodeURIComponent(context.commodity ?? "wheat")}#trade-cov-section`}>
                {t("wb.explorePublic")}
              </Link>
            ) : null}
          </p>
        </div>
      </div>
    );
  }

  const countryNames = Object.fromEntries(countries.map((c) => [c.iso3, c.name]));
  return (
    <>
      <PriceWorkflowPanel countries={countries} priceTypes={priceTypes} initialIso3={context.iso3} />
      <SupplyWorkflowPanel recs={recs} countryNames={countryNames} initial={{ rec: context.rec, commodity: context.commodity, year: context.year }} />
      <VerificationPanel headingId="vr-wb-h" />
    </>
  );
}

function toQuery(c: WorkbenchContext): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(c)) if (v) p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
}
