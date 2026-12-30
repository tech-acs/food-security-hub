import { cookies } from "next/headers";
import { apiBase } from "@/lib/api";
import { fromThisSite, SESSION_COOKIE, SESSION_HEADER, SESSION_PROXY, sessionId } from "@/lib/session-cookie";

export const maxDuration = 300; // AI drafts and publication take minutes

const PASS_BACK = ["content-type", "content-disposition", "x-content-sha256", "x-request-id", "retry-after"];
const no = (status: number, detail: string) => Response.json({ detail }, { status });

/** Signed-in requests of this website's pages: adds the token from the HttpOnly cookie, hands the API's answer back. */
async function forward(req: Request) {
  if (!fromThisSite(req)) return no(403, "Not allowed from another site");
  const url = new URL(req.url);
  const path = url.pathname.slice(SESSION_PROXY.length);
  if (!path.startsWith("/api/v1/")) return no(404, "Not found");
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!token) return no(401, "Sign-in required");
  if (sessionId(token) !== req.headers.get(SESSION_HEADER)) {
    return no(401, "Another session was started in this browser. Sign in again to continue here.");
  }
  const headers: Record<string, string> = { Authorization: `Bearer ${token}`, Accept: req.headers.get("accept") ?? "*/*" };
  const type = req.headers.get("content-type");
  if (type) headers["Content-Type"] = type;
  const body = req.method === "GET" ? undefined : await req.arrayBuffer();
  let res: Response;
  try {
    res = await fetch(`${apiBase()}${path}${url.search}`, {
      method: req.method,
      headers,
      body: body?.byteLength ? body : undefined,
      cache: "no-store",
      redirect: "manual",
      signal: req.signal,
    });
  } catch {
    return no(502, "The API could not be reached");
  }
  const back = new Headers({ "Cache-Control": "no-store" });
  for (const h of PASS_BACK) {
    const v = res.headers.get(h);
    if (v) back.set(h, v);
  }
  return new Response(res.status === 204 || res.status === 304 ? null : res.body, { status: res.status, headers: back });
}

export { forward as GET, forward as POST, forward as PUT, forward as PATCH, forward as DELETE };
