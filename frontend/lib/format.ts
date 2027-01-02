import { cycleText } from "./cycle";
import { intlLocale, type Locale } from "./i18n";

// API dates are ISO "YYYY-MM-DD" (calendar dates) or full timestamps. Format in UTC so a
// calendar date never shifts by a day with the viewer's time zone.
/** Shown wherever a value is missing. */
export function na(locale: Locale): string {
  return { en: "n/a", fr: "n.d.", ar: "غير متاح", pt: "n.d." }[locale];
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

/** The date of a CH/IPC analysis, as the source labels it, in the reader's language. */
export function fmtCycle(label: string | null | undefined, locale: Locale): string {
  return label ? cycleText(label, intlLocale(locale)) : "";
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

/** A share of a population, in per cent: one decimal; two below 0.1; a positive share below 0.01 reads "<0.01%",
 * never 0% (10,277 people in Phase 5 of 217 million analysed is 0.0047%). The API keeps shares precise; this is
 * the one place they are rounded for display. */
export function fmtShare(v: number | null | undefined, locale: Locale): string {
  if (v === null || v === undefined || Number.isNaN(v)) return na(locale);
  if (v > 0 && v < 0.01) return `<${fmtNumber(0.01, locale, 2)}%`;
  return `${fmtNumber(v, locale, v > 0 && v < 0.1 ? 2 : 1)}%`;
}

/** The analysed population as a share of the national population, in whole per cent. CH/IPC population figures
 * and the World Bank's can differ, so an analysis of the whole country can come out above 100% (Senegal 103%):
 * that is shown as "≥100%", never as more of the country than exists. Exports keep the computed value. */
export function fmtCoverage(v: number | null | undefined, locale: Locale): string {
  if (v === null || v === undefined || Number.isNaN(v)) return na(locale);
  if (v >= 100) return `≥${fmtNumber(100, locale, 0)}%`;
  return `${fmtNumber(Math.min(v, 99), locale, 0)}%`;
}

export function fmtPercent(v: number, locale: Locale): string {
  return new Intl.NumberFormat(intlLocale(locale), {
    maximumFractionDigits: 1,
    minimumFractionDigits: 1,
    signDisplay: "exceptZero",
  }).format(v) + " %";
}
