import { intlLocale, type Locale } from "./i18n";

// API dates are ISO "YYYY-MM-DD" (calendar dates) or full timestamps. Format in UTC so a
// calendar date never shifts by a day with the viewer's time zone.
/** Shown wherever a value is missing. */
export function na(locale: Locale): string {
  return locale === "fr" ? "n.d." : "n/a";
}

function toDate(iso: string): Date | null {
  const d = /^\d{4}-\d{2}-\d{2}$/.test(iso) ? new Date(`${iso}T00:00:00Z`) : new Date(iso);
  return Number.isNaN(d.getTime()) ? null : d;
}

export function fmtDate(iso: string | null | undefined, locale: Locale): string {
  if (!iso) return na(locale);
  const d = toDate(iso);
  if (!d) return iso;
  return new Intl.DateTimeFormat(intlLocale(locale), { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }).format(d);
}

export function fmtMonth(iso: string | null | undefined, locale: Locale): string {
  if (!iso) return na(locale);
  const d = toDate(iso);
  if (!d) return iso;
  return new Intl.DateTimeFormat(intlLocale(locale), { month: "short", year: "numeric", timeZone: "UTC" }).format(d);
}

export function fmtDateTime(iso: string | null | undefined, locale: Locale): string {
  if (!iso) return na(locale);
  const d = toDate(iso);
  if (!d) return iso;
  return new Intl.DateTimeFormat(intlLocale(locale), {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "UTC",
    timeZoneName: "short",
  }).format(d);
}

export function fmtPeriod(p: { start: string; end: string } | null | undefined, locale: Locale): string {
  if (!p) return na(locale);
  return `${fmtMonth(p.start, locale)} – ${fmtMonth(p.end, locale)}`;
}

export function fmtNumber(v: number | null | undefined, locale: Locale, maxFrac = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return na(locale);
  return new Intl.NumberFormat(intlLocale(locale), { maximumFractionDigits: maxFrac }).format(v);
}

export function fmtInt(v: number | null | undefined, locale: Locale): string {
  return fmtNumber(v, locale, 0);
}

export function fmtPercent(v: number, locale: Locale): string {
  return new Intl.NumberFormat(intlLocale(locale), {
    maximumFractionDigits: 1,
    minimumFractionDigits: 1,
    signDisplay: "exceptZero",
  }).format(v) + " %";
}
