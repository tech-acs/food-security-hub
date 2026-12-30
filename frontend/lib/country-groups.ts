import { placeName, type Locale } from "./i18n";
import type { CountryGroups } from "./types";

/** One ECA grouping, in the reader's language, with member ISO3 codes. */
export interface GroupOption {
  id: string;
  name: string;
  count: number;
  /** Snapshot caveat: shown wherever the group is shown. */
  note: string | null;
  members: string[];
}
export interface GroupCategoryOption {
  id: string;
  name: string;
  groups: GroupOption[];
}

export function groupOptions(data: CountryGroups, locale: Locale): GroupCategoryOption[] {
  const fr = locale === "fr";
  return data.categories.map((c) => ({
    id: c.id,
    name: placeName(locale, c.name, c.name_fr),
    groups: c.groups.map((g) => ({
      id: g.id,
      name: placeName(locale, g.name, g.name_fr),
      count: g.count,
      note: (fr ? g.note_fr : g.note) ?? null,
      members: g.members.map((m) => m.iso3),
    })),
  }));
}

/** Group id -> member ISO3, plus the REC codes ("CEN-SAD") of the eight RECs, for filters keyed either way. */
export function memberIndex(cats: GroupCategoryOption[] | null): Record<string, string[]> {
  const out: Record<string, string[]> = {};
  for (const c of cats ?? []) for (const g of c.groups) out[g.id] = g.members;
  return out;
}

/** A REC code as used in /recs URLs ("CEN-SAD") -> its grouping id ("cen_sad"). */
export const recGroupId = (code: string) => code.toLowerCase().replace(/-/g, "_");

export function findGroup(cats: GroupCategoryOption[] | null, id: string): GroupOption | null {
  for (const c of cats ?? []) {
    const g = c.groups.find((x) => x.id === id);
    if (g) return g;
  }
  return null;
}
