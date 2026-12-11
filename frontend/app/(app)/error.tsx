"use client";

import { useI18n } from "@/components/Providers";

// Last-resort boundary: data views render their own error states, this catches anything unexpected.
export default function RouteError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  const { t } = useI18n();
  return (
    <div className="state state--error" role="alert">
      <span className="state__icon" aria-hidden="true">
        ✕
      </span>
      <div>
        <p className="state__title">{t("state.error")}</p>
        <p className="state__detail">
          {error.message}
          {error.digest ? ` (${error.digest})` : ""}
        </p>
        <button type="button" className="btn" onClick={reset}>
          {t("state.retry")}
        </button>
      </div>
    </div>
  );
}
