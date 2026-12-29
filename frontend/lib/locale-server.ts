import type { Metadata } from "next";
import { cookies, headers } from "next/headers";
import { DEFAULT_LOCALE, isLocale, LOCALE_COOKIE, getTranslator, type Locale, type MessageKey, type Translator } from "./i18n";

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

/** `export const generateMetadata = pageTitle("countries.title")`: the browser title in the reader's language. */
export function pageTitle(key: MessageKey, rest: Metadata = {}): () => Promise<Metadata> {
  return async () => ({ ...rest, title: (await getI18n()).t(key) });
}
