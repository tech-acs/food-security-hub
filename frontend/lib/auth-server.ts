import { cookies } from "next/headers";

/** Bearer token mirrored into the `fsh_token` session cookie at sign-in (see lib/auth-store.ts). */
export async function getServerToken(): Promise<string | null> {
  const c = await cookies();
  const v = c.get("fsh_token")?.value;
  return v ? decodeURIComponent(v) : null;
}
