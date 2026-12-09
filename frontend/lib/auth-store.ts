// Session-scoped auth state (token + user) kept in sessionStorage, exposed as an external store.
import type { AuthUser } from "./types";

export interface AuthState {
  token: string;
  user: AuthUser;
}

const KEY = "fsh_auth";
/** Session cookie mirroring the token so server components can render token-gated views (briefs). */
export const TOKEN_COOKIE = "fsh_token";
const listeners = new Set<() => void>();
let cache: { raw: string | null; value: AuthState | null } = { raw: null, value: null };

function read(): AuthState | null {
  let raw: string | null = null;
  try {
    raw = window.sessionStorage.getItem(KEY);
  } catch {
    raw = null;
  }
  if (raw === cache.raw) return cache.value;
  let value: AuthState | null = null;
  if (raw) {
    try {
      const parsed = JSON.parse(raw) as AuthState;
      if (parsed && typeof parsed.token === "string" && parsed.user) value = parsed;
    } catch {
      value = null;
    }
  }
  cache = { raw, value };
  return value;
}

export function subscribeAuth(listener: () => void): () => void {
  listeners.add(listener);
  window.addEventListener("storage", listener);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", listener);
  };
}

export const getAuthSnapshot = (): AuthState | null => read();
export const getAuthServerSnapshot = (): AuthState | null => null;

export function setAuth(state: AuthState | null): void {
  try {
    if (state) window.sessionStorage.setItem(KEY, JSON.stringify(state));
    else window.sessionStorage.removeItem(KEY);
  } catch {
    // sessionStorage unavailable (private mode); state is lost on reload.
  }
  // Session cookie (no Max-Age: cleared when the browser session ends).
  const secure = window.location.protocol === "https:" ? "; Secure" : "";
  document.cookie = state
    ? `${TOKEN_COOKIE}=${encodeURIComponent(state.token)}; Path=/; SameSite=Strict${secure}`
    : `${TOKEN_COOKIE}=; Path=/; Max-Age=0; SameSite=Strict${secure}`;
  listeners.forEach((l) => l());
}
