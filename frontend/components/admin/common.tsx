"use client";

import { useEffect, useState } from "react";
import { apiGet, type ApiResult } from "@/lib/api";
import { na } from "@/lib/format";
import type { Locale } from "@/lib/i18n";
import { useI18n } from "../Providers";
import type { Tone } from "../StatusChip";
import type { Health } from "./types";

type Query = Record<string, string | number | null | undefined>;

/**
 * GET with the bearer token. `data` keeps the previous answer while a reload is in flight (no flicker);
 * `loading` is true until the answer for the current path/query arrives. State is only set in the promise callback.
 */
export function useApi<T>(path: string | null, token: string, query?: Query) {
  const [state, setState] = useState<{ key: string; r: ApiResult<T> } | null>(null);
  const [n, setN] = useState(0);
  const qjson = JSON.stringify(query ?? {});
  const key = `${path}|${qjson}|${n}|${token}`;
  useEffect(() => {
    if (!path) return;
    let live = true;
    apiGet<T>(path, JSON.parse(qjson) as Query, token).then((r) => {
      if (live) setState({ key, r });
    });
    return () => {
      live = false;
    };
  }, [key, path, qjson, token]);
  return { data: state?.r ?? null, loading: !state || state.key !== key, reload: () => setN((x) => x + 1) };
}

export function errText(r: { status: number | null; message: string }): string {
  return `${r.message}${r.status ? ` (HTTP ${r.status})` : ""}`;
}

export function Loading() {
  const { t } = useI18n();
  return (
    <div className="state state--loading" role="status">
      <span className="spinner" aria-hidden="true" />
      {t("state.loading")}
    </div>
  );
}

/** Refusal or failure of an API call, with the 403 case said plainly. */
export function ApiError({ r }: { r: { ok: false; status: number | null; message: string } }) {
  const { t } = useI18n();
  return (
    <div className="state state--error" role="alert">
      <span className="state__icon" aria-hidden="true">
        ✕
      </span>
      <div>
        <p className="state__title">{r.status === 403 ? t("con.forbidden") : r.status === 401 ? t("auth.required") : t("state.error")}</p>
        {r.status === null ? <p>{t("state.apiDown")}</p> : null}
        <p className="state__detail">{errText(r)}</p>
      </div>
    </div>
  );
}

/** Notice line for the result of an action (aria-live). */
export function Notice({ error, notice }: { error: string | null; notice: string | null }) {
  return (
    <div aria-live="polite">
      {error ? (
        <p className="state state--error" role="alert">
          {error}
        </p>
      ) : notice ? (
        <p className="callout" role="status">
          {notice}
        </p>
      ) : null}
    </div>
  );
}

const GLYPH: Record<Tone, string> = { good: "✓", warning: "!", serious: "▲", critical: "✕", neutral: "○" };

/** Status chip with a glyph and a text label (never colour alone). */
export function ToneChip({ tone, label, title }: { tone: Tone; label: string; title?: string }) {
  return (
    <span className={`chip chip--${tone}`} title={title}>
      <span className="chip__icon" aria-hidden="true">
        {GLYPH[tone]}
      </span>
      <span className="chip__label">{label}</span>
    </span>
  );
}

export const HEALTH_TONE: Record<Health, Tone> = { healthy: "good", degraded: "warning", down: "critical", unknown: "neutral" };

export function CopyButton({ text, label, className }: { text: string; label?: string; className?: string }) {
  const { t } = useI18n();
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      className={className ?? "btn btn--secondary btn--small"}
      onClick={() => {
        navigator.clipboard?.writeText(text).then(
          () => {
            setCopied(true);
            setTimeout(() => setCopied(false), 1500);
          },
          () => undefined,
        );
      }}
    >
      {copied ? t("users.copied") : (label ?? t("users.copy"))}
    </button>
  );
}

/** "n/a" for an empty value (fields are never hidden because they are empty). */
export function dash(v: unknown, locale: Locale): string {
  if (v === null || v === undefined || v === "") return na(locale);
  if (Array.isArray(v)) return v.length ? v.join(", ") : na(locale);
  return String(v);
}

export function shortSha(sha: string | null | undefined, locale: Locale): string {
  return sha ? sha.slice(0, 7) : na(locale);
}
