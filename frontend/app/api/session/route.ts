import { cookies } from "next/headers";
import { apiRequest } from "@/lib/api";
import { fromThisSite, SESSION_COOKIE, SESSION_HEADER, sessionId } from "@/lib/session-cookie";

const no = (status: number, detail: string) => Response.json({ detail }, { status });
const OLD_COOKIE = "fsh_token"; // readable by scripts; used until the end of 2026

/** Keep the token the API just issued in a cookie that page scripts cannot read. */
export async function POST(req: Request) {
  if (!fromThisSite(req)) return no(403, "Not allowed from another site");
  const body = (await req.json().catch(() => null)) as { token?: unknown } | null;
  const token = typeof body?.token === "string" ? body.token : "";
  const id = sessionId(token);
  if (!id) return no(422, "A session token is required");
  const c = await cookies();
  const local = /^(localhost|127\.0\.0\.1)(:|$)/.test(req.headers.get("host") ?? "");
  // No expiry: the cookie goes when the browser closes. The API ends the session itself at its own time.
  c.set(SESSION_COOKIE, token, { httpOnly: true, sameSite: "strict", secure: !local, path: "/" });
  c.delete(OLD_COOKIE);
  return Response.json({ id });
}

/** Sign out: revoke the token at the API, then forget it. */
export async function DELETE(req: Request) {
  if (!fromThisSite(req)) return no(403, "Not allowed from another site");
  const c = await cookies();
  const token = c.get(SESSION_COOKIE)?.value;
  c.delete(OLD_COOKIE);
  // Another account has signed in since, in another tab: that session is not this tab's to end.
  if (token && sessionId(token) !== req.headers.get(SESSION_HEADER)) return Response.json({ ok: true, revoked: false });
  const r = token ? await apiRequest("/api/v1/auth/logout", { method: "POST", token, timeoutMs: 8000 }) : null;
  c.delete(SESSION_COOKIE);
  return Response.json({ ok: true, revoked: r?.ok ?? false });
}
