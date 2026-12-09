"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useI18n } from "./Providers";

export type Outcome = { ok: true; message: string } | { ok: false; status: number | null; message: string };

/**
 * Result of a workflow request. Errors show the server's message verbatim with the HTTP status; the wrapper is an
 * aria-live region so the outcome is announced.
 */
export function OutcomeBox({ outcome }: { outcome: Outcome | null }) {
  const { t } = useI18n();
  const pathname = usePathname() ?? "/";
  return (
    <div aria-live="polite" className="outcome">
      {!outcome ? null : outcome.ok ? (
        <div className="state state--success" role="status">
          <span className="state__icon" aria-hidden="true">
            ✓
          </span>
          <p>{outcome.message}</p>
        </div>
      ) : (
        <div className="state state--error" role="alert">
          <span className="state__icon" aria-hidden="true">
            ✕
          </span>
          <div>
            <p className="state__title">
              {outcome.status === 409
                ? t("m5.refused")
                : outcome.status === 401 || outcome.status === 403
                  ? t("auth.required")
                  : t("m5.failed")}
              {outcome.status ? ` (HTTP ${outcome.status})` : ""}
            </p>
            {outcome.status === null ? <p>{t("state.apiDown")}</p> : null}
            {outcome.status === 401 ? (
              <p>
                <Link href={`/signin?next=${encodeURIComponent(pathname)}`}>{t("auth.signIn")}</Link>
              </p>
            ) : null}
            <p className="state__detail state__detail--verbatim">{outcome.message}</p>
          </div>
        </div>
      )}
    </div>
  );
}

/** Explains why a control is unavailable (never relies on a disabled control alone). */
export function DisabledReason({ id, children }: { id: string; children: React.ReactNode }) {
  return (
    <p id={id} className="disabled-reason small">
      <span aria-hidden="true">○ </span>
      {children}
    </p>
  );
}

export function SignInCallout({ next, body }: { next: string; body: string }) {
  const { t } = useI18n();
  return (
    <div className="callout callout--warning" role="status">
      <span className="callout__icon" aria-hidden="true">
        !
      </span>
      <div>
        <p className="callout__title">{t("auth.required")}</p>
        <p>{body}</p>
        <p>
          <Link className="btn" href={`/signin?next=${encodeURIComponent(next)}`}>
            {t("auth.signIn")}
          </Link>
        </p>
      </div>
    </div>
  );
}

export function RoleCallout({ body }: { body: string }) {
  const { t } = useI18n();
  return (
    <div className="callout callout--warning" role="status">
      <span className="callout__icon" aria-hidden="true">
        !
      </span>
      <div>
        <p className="callout__title">{t("auth.forbidden")}</p>
        <p>{body}</p>
      </div>
    </div>
  );
}
