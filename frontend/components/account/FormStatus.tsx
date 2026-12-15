"use client";

import { useI18n } from "../Providers";

/** The polite live region every account form uses: one error (role=alert) or one confirmation (role=status). */
export function FormStatus({ error, done }: { error: string | null; done?: React.ReactNode }) {
  return (
    <div aria-live="polite">
      {error ? (
        <p className="state state--error" role="alert">
          {error}
        </p>
      ) : done ? (
        <div className="callout" role="status">
          {done}
        </div>
      ) : null}
    </div>
  );
}

/** Text for a failed request: the API's own message, or "the API could not be reached". */
export function useFailText() {
  const { t } = useI18n();
  return (r: { status: number | null; message: string }) =>
    r.status === null ? `${t("state.apiDown")} ${r.message}` : r.message;
}
