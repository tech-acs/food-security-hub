// Minimal API client used by both server and client components.
// Never throws: every call resolves to an ApiResult so views can render explicit error states.

import { SESSION_HEADER, SESSION_PROXY } from "./session-cookie";

export const PUBLIC_API_BASE = (process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000").replace(/\/+$/, "");
/** The commit this frontend was built from (next.config.ts), shown beside the backend's in the System Monitor. */
export const FRONTEND_SHA = (process.env.NEXT_PUBLIC_COMMIT_SHA || "").slice(0, 40);

// ---------------------------------------------------------------- frontend failure telemetry
// A 5xx answer or a network failure of this platform's own API, as the browser saw it, is reported to the System
// Monitor. Never request or response bodies, form contents, tokens or query strings; at most 20 reports per browser
// session, one per route and status; aborted requests (navigation, a superseded search) are not failures.
const TELEMETRY_PATH = "/api/v1/telemetry/frontend-error";
const TELEMETRY_MAX = 20;
const TELEMETRY_KEY = "fsh_telemetry";

function reportFailure(path: string, status: number | null, requestId: string | null, message: string): void {
  if (typeof window === "undefined") return;
  const route = path.split("?")[0];
  if (route === TELEMETRY_PATH) return;
  try {
    const seen = JSON.parse(window.sessionStorage.getItem(TELEMETRY_KEY) || "[]") as string[];
    const key = `${route}|${status ?? "network"}`;
    if (seen.length >= TELEMETRY_MAX || seen.includes(key)) return;
    window.sessionStorage.setItem(TELEMETRY_KEY, JSON.stringify([...seen, key]));
    void fetch(`${PUBLIC_API_BASE}${TELEMETRY_PATH}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: message.slice(0, 300),
        route,
        status_code: status,
        request_id: requestId,
        page: window.location.pathname.slice(0, 300),
        frontend_sha: FRONTEND_SHA || null,
      }),
      keepalive: true,
    }).catch(() => undefined);
  } catch {
    // Telemetry must never break the page (sessionStorage blocked, quota, ...).
  }
}

function isAbort(err: unknown): boolean {
  return err instanceof Error && err.name === "AbortError";
}

export function apiBase(): string {
  if (typeof window === "undefined") {
    const internal = process.env.FSH_API_INTERNAL;
    if (internal) return internal.replace(/\/+$/, "");
  }
  return PUBLIC_API_BASE;
}

/**
 * Where a request goes and how it is signed. In the browser `token` is only the session's id: the request goes through
 * this website, whose server adds the real token from a cookie scripts cannot read. On the server it is the token.
 */
function target(token: string | null | undefined): { base: string; headers: Record<string, string> } {
  if (!token) return { base: apiBase(), headers: {} };
  if (typeof window === "undefined") return { base: apiBase(), headers: { Authorization: `Bearer ${token}` } };
  return { base: SESSION_PROXY, headers: { [SESSION_HEADER]: token } };
}

export type ApiResult<T> =
  | { ok: true; data: T; status: number }
  | { ok: false; status: number | null; message: string };

type Query = Record<string, string | number | null | undefined>;

export function qs(params: Query): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === "") continue;
    sp.set(k, String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}

function errorMessage(body: unknown, fallback: string): string {
  if (body && typeof body === "object" && "detail" in body) {
    const d = (body as { detail: unknown }).detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d)) {
      return d
        .map((e) => {
          if (e && typeof e === "object" && "msg" in e) {
            const loc = Array.isArray((e as { loc?: unknown[] }).loc) ? (e as { loc: unknown[] }).loc.join(".") : "";
            return `${loc ? loc + ": " : ""}${String((e as { msg: unknown }).msg)}`;
          }
          return JSON.stringify(e);
        })
        .join("; ");
    }
  }
  return fallback;
}

// A read that fails with a gateway error (502/503/504) or a dropped connection is retried once, after a short pause,
// when the first attempt failed quickly. Writes are never retried; a slow failure (a timeout) is not repeated.
const RETRY_STATUSES = new Set([502, 503, 504]);
const RETRY_WITHIN_MS = 8000;
const RETRY_DELAY_MS = 600;

export async function apiRequest<T>(
  path: string,
  init: {
    method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
    body?: unknown;
    token?: string | null;
    query?: Query;
    timeoutMs?: number;
    signal?: AbortSignal;
  } = {},
): Promise<ApiResult<T>> {
  const started = Date.now();
  const first = await requestOnce<T>(path, init);
  const isRead = (init.method ?? "GET") === "GET";
  const transient = !first.ok && (first.status === null ? !init.signal?.aborted : RETRY_STATUSES.has(first.status));
  if (!isRead || !transient || Date.now() - started > RETRY_WITHIN_MS) return first;
  await new Promise((r) => setTimeout(r, RETRY_DELAY_MS));
  return requestOnce<T>(path, init);
}

async function requestOnce<T>(
  path: string,
  init: { method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE"; body?: unknown; token?: string | null; query?: Query; timeoutMs?: number; signal?: AbortSignal },
): Promise<ApiResult<T>> {
  const to = target(init.token);
  const url = `${to.base}${path}${init.query ? qs(init.query) : ""}`;
  const headers: Record<string, string> = { Accept: "application/json", ...to.headers };
  if (init.body !== undefined) headers["Content-Type"] = "application/json";
  try {
    const res = await fetch(url, {
      method: init.method ?? "GET",
      headers,
      body: init.body !== undefined ? JSON.stringify(init.body) : undefined,
      cache: "no-store",
      signal: init.signal
        ? AbortSignal.any([init.signal, AbortSignal.timeout(init.timeoutMs ?? 20000)])
        : AbortSignal.timeout(init.timeoutMs ?? 20000),
    });
    let body: unknown = null;
    const text = await res.text();
    if (text) {
      try {
        body = JSON.parse(text);
      } catch {
        body = null;
      }
    }
    if (!res.ok) {
      const message = errorMessage(body, `HTTP ${res.status} ${res.statusText}`);
      if (res.status >= 500) reportFailure(path, res.status, res.headers.get("X-Request-ID"), `HTTP ${res.status} ${res.statusText}`);
      return { ok: false, status: res.status, message };
    }
    return { ok: true, data: body as T, status: res.status };
  } catch (err) {
    const reason = err instanceof Error ? err.message : String(err);
    if (!init.signal?.aborted && !isAbort(err)) reportFailure(path, null, null, `Network failure: ${reason}`);
    return { ok: false, status: null, message: `The API at ${apiBase()} could not be reached (${reason}).` };
  }
}

export function apiGet<T>(path: string, query?: Query, token?: string | null, signal?: AbortSignal): Promise<ApiResult<T>> {
  return apiRequest<T>(path, { query, token, signal });
}

export interface DownloadedFile {
  blob: Blob;
  filename: string;
  sha256: string | null;
}

/**
 * Fetch a binary/text attachment (e.g. a brief export) as the signed-in user, for client-side download.
 * Never throws; errors carry the API's `detail` message when the body is JSON.
 */
export async function apiDownload(
  path: string,
  init: { token?: string | null; query?: Query; timeoutMs?: number } = {},
): Promise<ApiResult<DownloadedFile>> {
  const to = target(init.token);
  const url = `${to.base}${path}${init.query ? qs(init.query) : ""}`;
  try {
    const res = await fetch(url, { headers: to.headers, cache: "no-store", signal: AbortSignal.timeout(init.timeoutMs ?? 60000) });
    if (!res.ok) {
      let body: unknown = null;
      try {
        body = JSON.parse(await res.text());
      } catch {
        body = null;
      }
      if (res.status >= 500) reportFailure(path, res.status, res.headers.get("X-Request-ID"), `HTTP ${res.status} ${res.statusText}`);
      return { ok: false, status: res.status, message: errorMessage(body, `HTTP ${res.status} ${res.statusText}`) };
    }
    // The API exposes Content-Disposition and X-Content-SHA256 to cross-origin callers (CORS expose headers).
    const cd = res.headers.get("Content-Disposition") ?? "";
    const m = /filename="?([^";]+)"?/i.exec(cd);
    const filename = m ? m[1] : path.split("/").pop() || "download";
    return { ok: true, status: res.status, data: { blob: await res.blob(), filename, sha256: res.headers.get("X-Content-SHA256") } };
  } catch (err) {
    const reason = err instanceof Error ? err.message : String(err);
    if (!isAbort(err)) reportFailure(path, null, null, `Network failure: ${reason}`);
    return { ok: false, status: null, message: `The API at ${apiBase()} could not be reached (${reason}).` };
  }
}

/** Save a downloaded blob through a temporary object URL (browser only). */
export function saveBlob(file: DownloadedFile): void {
  const href = URL.createObjectURL(file.blob);
  const a = document.createElement("a");
  a.href = href;
  a.download = file.filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(href), 1000);
}
