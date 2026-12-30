// Who is signed in, kept in sessionStorage and exposed as an external store. The session token itself is never kept
// where scripts can read it: it lives in an HttpOnly cookie set by app/api/session.
import { isSessionId, SESSION_HEADER } from "./session-cookie";
import type { AuthUser } from "./types";

export interface AuthState {
  /** The session's id (see session-cookie.ts), not the token: it gives no access by itself. */
  token: string;
  user: AuthUser;
}

const KEY = "fsh_auth";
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
      if (parsed && isSessionId(parsed.token) && parsed.user) value = parsed;
      else window.sessionStorage.removeItem(KEY); // saved by an earlier version, with the token in it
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

/** Change what this tab shows (e.g. a new name); the session itself is changed by startSession and endSession. */
export function setAuth(state: AuthState | null): void {
  try {
    if (state) window.sessionStorage.setItem(KEY, JSON.stringify(state));
    else window.sessionStorage.removeItem(KEY);
  } catch {
    // sessionStorage unavailable (private mode); state is lost on reload.
  }
  listeners.forEach((l) => l());
}

/** Hand the token the API just issued to the website's server, then remember who signed in. False when it failed. */
export async function startSession(token: string, user: AuthUser): Promise<boolean> {
  try {
    const res = await fetch("/api/session", {
      method: "POST",
      headers: { "Content-Type": "application/json", [SESSION_HEADER]: "new" },
      body: JSON.stringify({ token }),
      signal: AbortSignal.timeout(20000),
    });
    const id = res.ok ? ((await res.json()) as { id?: unknown }).id : null;
    if (!isSessionId(id)) return false;
    setAuth({ token: id, user });
    return true;
  } catch {
    return false;
  }
}

/**
 * Revoke the session at the API and remove its cookie. Only then does the tab show "signed out": when the website
 * cannot be reached the cookie is still there, and saying otherwise would mislead the next person at the computer.
 */
export async function endSession(): Promise<boolean> {
  const id = read()?.token;
  if (id) {
    try {
      const res = await fetch("/api/session", { method: "DELETE", headers: { [SESSION_HEADER]: id }, signal: AbortSignal.timeout(20000) });
      if (!res.ok) return false;
    } catch {
      return false;
    }
  }
  setAuth(null);
  return true;
}
