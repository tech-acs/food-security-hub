import { NextResponse, type NextRequest } from "next/server";

// The same list as LOCALES in lib/i18n.ts, which is too large to load for every request.
const LANGUAGES = ["en", "fr", "ar", "pt"];

// `?lang=en|fr|ar|pt` switches the UI locale: persist it in a cookie and forward it to this
// request's server components (cookies set on the response are not visible to them yet).
export function proxy(request: NextRequest) {
  const lang = request.nextUrl.searchParams.get("lang");
  const headers = new Headers(request.headers);
  headers.delete("x-fsh-lang");
  if (!lang || !LANGUAGES.includes(lang)) {
    return NextResponse.next({ request: { headers } });
  }
  headers.set("x-fsh-lang", lang);
  const res = NextResponse.next({ request: { headers } });
  res.cookies.set("fsh_lang", lang, { path: "/", maxAge: 60 * 60 * 24 * 365, sameSite: "lax" });
  return res;
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"],
};
