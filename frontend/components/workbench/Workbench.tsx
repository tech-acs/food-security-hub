"use client";

import Link from "next/link";
import { useAuth, useI18n } from "../Providers";
import { PriceWorkflowPanel } from "./PriceWorkflowPanel";
import { SupplyWorkflowPanel } from "./SupplyWorkflowPanel";
import { VerificationPanel } from "../verification/VerificationPanel";

export function Workbench({
  countries,
  recs,
  priceTypes,
}: {
  countries: { iso3: string; name: string }[];
  recs: { code: string; name: string; members: string[] }[];
  priceTypes: string[];
}) {
  const { t } = useI18n();
  const { auth } = useAuth();

  if (!auth) {
    return (
      <div className="callout callout--warning" role="status">
        <span className="callout__icon" aria-hidden="true">
          !
        </span>
        <div>
          <p className="callout__title">{t("auth.required")}</p>
          <p>{t("wb.signedOut")}</p>
          <p>
            <Link className="btn" href="/signin?next=/workbench">
              {t("auth.signIn")}
            </Link>
          </p>
        </div>
      </div>
    );
  }

  const countryNames = Object.fromEntries(countries.map((c) => [c.iso3, c.name]));
  return (
    <>
      <PriceWorkflowPanel countries={countries} priceTypes={priceTypes} />
      <SupplyWorkflowPanel recs={recs} countryNames={countryNames} />
      <VerificationPanel headingId="vr-wb-h" />
    </>
  );
}
