/** The session token, readable by the website's server only (HttpOnly). */
export const SESSION_COOKIE = "fsh_session";
/**
 * Sent with every signed-in request, holding the session's public id. A form or link on another site cannot add it,
 * and a tab still showing an earlier account cannot act under the account signed in since.
 */
export const SESSION_HEADER = "X-FSH-Session";
/** Where the pages send their signed-in requests: this website, which adds the token from the cookie. */
export const SESSION_PROXY = "/api/hub";

const ID_PREFIX = "sid.";

/** A public id of the session: the token's `jti`, which gives no access by itself. Null when the token is malformed. */
export function sessionId(token: string): string | null {
  const parts = token.split(".");
  if (parts.length !== 3 || token.length > 3000) return null;
  try {
    const jti = (JSON.parse(atob(parts[1].replace(/-/g, "+").replace(/_/g, "/"))) as { jti?: unknown }).jti;
    return typeof jti === "string" && /^[0-9a-f]{16,64}$/i.test(jti) ? ID_PREFIX + jti : null;
  } catch {
    return null;
  }
}

/** False for anything saved by earlier versions, which kept the token itself in the page. */
export const isSessionId = (v: unknown): v is string => typeof v === "string" && v.startsWith(ID_PREFIX);

/** True when the request comes from this website's own pages, not from another site. */
export function fromThisSite(req: Request): boolean {
  if (!req.headers.get(SESSION_HEADER)) return false;
  const site = req.headers.get("sec-fetch-site");
  if (site && site !== "same-origin") return false;
  const origin = req.headers.get("origin");
  if (!origin) return true;
  try {
    return new URL(origin).host === (req.headers.get("x-forwarded-host") ?? req.headers.get("host"));
  } catch {
    return false;
  }
}
