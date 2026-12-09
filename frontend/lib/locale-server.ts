import { cookies, headers } from "next/headers";
import { DEFAULT_LOCALE, isLocale, LOCALE_COOKIE, getTranslator, type Locale, type Translator } from "./i18n";

/** Locale for the current request: `?lang=` (forwarded by proxy.ts as a header) > cookie > default. */
export async function getLocale(): Promise<Locale> {
  const h = await headers();
  const fromQuery = h.get("x-fsh-lang");
  if (isLocale(fromQuery)) return fromQuery;
  const c = await cookies();
  const fromCookie = c.get(LOCALE_COOKIE)?.value;
  if (isLocale(fromCookie)) return fromCookie;
  return DEFAULT_LOCALE;
}

export async function getI18n(): Promise<{ locale: Locale; t: Translator }> {
  const locale = await getLocale();
  return { locale, t: getTranslator(locale) };
}
