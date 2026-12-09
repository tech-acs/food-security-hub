"use client";

import Link from "next/link";
import type { Eligibility } from "@/lib/types";
import { useI18n } from "../Providers";
import { StatusChip } from "../StatusChip";

export type RunError = { status: number | null; message: string };

/** Eligibility checks and gaps, shown verbatim. Failed checks are listed first. */
export function EligibilityBlock({ e, open }: { e: Eligibility; open?: boolean }) {
  const { locale, t } = useI18n();
  const checks = [...e.checks].sort((a, b) => Number(a.passed) - Number(b.passed));
  const failed = checks.filter((c) => !c.passed).length;
  return (
    <div>
      <p className="chip-row" style={{ alignItems: "center" }}>
        <StatusChip kind="eligibility" value={e.eligible ? "eligible" : "ineligible"} locale={locale} />
        <span className="small muted">
          {checks.length - failed}/{checks.length} {t("calc.passed")}
        </span>
      </p>
      {e.gaps.length ? (
        <>
          <p className="small" style={{ marginBottom: 0 }}>
            <strong>{t("calc.gaps")}:</strong>
          </p>
          <ul className="checklist">
            {e.gaps.map((g, i) => (
              <li key={i}>
                <code>{g.requirement}</code>: {g.status}
                {g.blocking === false ? <span className="muted"> (non-blocking)</span> : null}
              </li>
            ))}
          </ul>
        </>
      ) : null}
      <details className="disclosure" open={open ?? !e.eligible}>
        <summary>
          {t("calc.checks")} ({checks.length})
        </summary>
        <ul className="checklist">
          {checks.map((c) => (
            <li key={c.check}>
              <StatusChip kind="check" value={c.passed ? "passed" : "failed"} locale={locale} label={c.check} />
              <span className="small">{c.detail}</span>
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}

export function RunErrorBox({ error }: { error: RunError }) {
  const { t } = useI18n();
  const auth = error.status === 401 || error.status === 403;
  return (
    <div className="state state--error" role="alert">
      <span className="state__icon" aria-hidden="true">
        ✕
      </span>
      <div>
        <p className="state__title">
          {auth ? t("auth.required") : t("state.error")}
          {error.status ? ` (HTTP ${error.status})` : ""}
        </p>
        {auth ? (
          <p>
            {t("calc.signinNeeded")} <Link href="/signin?next=/workbench">{t("auth.signIn")}</Link>
          </p>
        ) : null}
        {error.status === null ? <p>{t("state.apiDown")}</p> : null}
        <p className="state__detail">{error.message}</p>
      </div>
    </div>
  );
}

export function Busy({ label }: { label: string }) {
  return (
    <div className="state state--loading" role="status">
      <span className="spinner" aria-hidden="true" />
      {label}
    </div>
  );
}

/** Basket kind shown prominently; analyst baskets are labelled as non-official. Not a status colour. */
export function BasketKindBadge({ kind }: { kind: string }) {
  const { t } = useI18n();
  const key = `wb.kind.${kind}` as const;
  const label =
    kind === "official_meb" || kind === "analyst_illustrative" || kind === "programme" ? t(key as "wb.kind.official_meb") : kind;
  const glyph = kind === "official_meb" ? "■" : kind === "programme" ? "◆" : "◇";
  return (
    <span className={`kind-badge kind-badge--${kind}`}>
      <span aria-hidden="true">{glyph} </span>
      <span className="visually-hidden">{t("wb.kind")}: </span>
      {label}
    </span>
  );
}
