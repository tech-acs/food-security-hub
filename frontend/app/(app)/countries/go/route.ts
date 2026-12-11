import { NextResponse, type NextRequest } from "next/server";

// Form target for "open this country's panel" previews (works without JavaScript): validates the country code and
// the section anchor, then redirects to the profile. Unknown input falls back to the country directory.
const SECTIONS = new Set(["mpp-h", "cov-h"]);

export function GET(req: NextRequest) {
  const iso3 = (req.nextUrl.searchParams.get("iso3") ?? "").toUpperCase();
  const section = req.nextUrl.searchParams.get("section") ?? "";
  const target = /^[A-Z]{3}$/.test(iso3) ? `/countries/${iso3}${SECTIONS.has(section) ? `#${section}` : ""}` : "/countries";
  return NextResponse.redirect(new URL(target, req.nextUrl.origin), 303);
}
