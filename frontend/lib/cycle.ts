const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** A CH/IPC analysis date as the sources label it ("May 2026", "Jan-May 2014"), with its months in the reader's language.
 * `intl` is an Intl locale tag. English keeps the source's own label, and so does a label of any other form. */
export function cycleText(label: string, intl: string): string {
  const m = /^([A-Z][a-z]{2})(?:-([A-Z][a-z]{2}))? (\d{4})$/.exec(label);
  if (!m || intl.startsWith("en")) return label;
  const [from, to] = [MONTHS.indexOf(m[1]), m[2] ? MONTHS.indexOf(m[2]) : null];
  if (from < 0 || (to !== null && to < 0)) return label;
  const say = (month: number, opts: Intl.DateTimeFormatOptions) =>
    new Intl.DateTimeFormat(intl, { month: "short", timeZone: "UTC", ...opts }).format(new Date(Date.UTC(Number(m[3]), month, 1)));
  return to === null ? say(from, { year: "numeric" }) : `${say(from, {})} – ${say(to, { year: "numeric" })}`;
}
