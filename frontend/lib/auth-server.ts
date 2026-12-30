import { cookies } from "next/headers";
import { SESSION_COOKIE } from "./session-cookie";

/** The signed-in user's API token, from the cookie only the website's server can read (see app/api/session). */
export async function getServerToken(): Promise<string | null> {
  return (await cookies()).get(SESSION_COOKIE)?.value ?? null;
}
