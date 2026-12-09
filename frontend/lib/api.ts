// Minimal API client used by both server and client components.
// Never throws: every call resolves to an ApiResult so views can render explicit error states.

export const PUBLIC_API_BASE = (process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000").replace(/\/+$/, "");

function apiBase(): string {
  if (typeof window === "undefined") {
    const internal = process.env.FSH_API_INTERNAL;
    if (internal) return internal.replace(/\/+$/, "");
  }
  return PUBLIC_API_BASE;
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

export async function apiRequest<T>(
  path: string,
  init: { method?: "GET" | "POST"; body?: unknown; token?: string | null; query?: Query; timeoutMs?: number } = {},
): Promise<ApiResult<T>> {
  const url = `${apiBase()}${path}${init.query ? qs(init.query) : ""}`;
  const headers: Record<string, string> = { Accept: "application/json" };
  if (init.body !== undefined) headers["Content-Type"] = "application/json";
  if (init.token) headers["Authorization"] = `Bearer ${init.token}`;
  try {
    const res = await fetch(url, {
      method: init.method ?? "GET",
      headers,
      body: init.body !== undefined ? JSON.stringify(init.body) : undefined,
      cache: "no-store",
      signal: AbortSignal.timeout(init.timeoutMs ?? 20000),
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
      return { ok: false, status: res.status, message: errorMessage(body, `HTTP ${res.status} ${res.statusText}`) };
    }
    return { ok: true, data: body as T, status: res.status };
  } catch (err) {
    const reason = err instanceof Error ? err.message : String(err);
    return { ok: false, status: null, message: `The API at ${apiBase()} could not be reached (${reason}).` };
  }
}

export function apiGet<T>(path: string, query?: Query, token?: string | null): Promise<ApiResult<T>> {
  return apiRequest<T>(path, { query, token });
}
