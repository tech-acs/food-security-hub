import type { Translator } from "@/lib/i18n";

export function LoadingState({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="state state--loading" role="status" aria-live="polite">
      <span className="spinner" aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
}

export function EmptyState({ children }: { children: React.ReactNode }) {
  return (
    <div className="state state--empty">
      <span className="state__icon" aria-hidden="true">
        ○
      </span>
      <div>{children}</div>
    </div>
  );
}

export function ErrorState({
  t,
  status,
  message,
  title,
}: {
  t: Translator;
  status?: number | null;
  message: string;
  title?: string;
}) {
  const unreachable = status === null || status === undefined;
  return (
    <div className="state state--error" role="alert">
      <span className="state__icon" aria-hidden="true">
        ✕
      </span>
      <div>
        <p className="state__title">
          {title ?? t("state.error")}
          {status ? ` (HTTP ${status})` : ""}
        </p>
        <p>{unreachable ? t("state.apiDown") : null}</p>
        <p className="state__detail">{message}</p>
      </div>
    </div>
  );
}
