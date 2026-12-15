import type { Locale } from "./i18n";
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
    name: fr ? c.name_fr : c.name,
    groups: c.groups.map((g) => ({
      id: g.id,
      name: fr ? g.name_fr : g.name,
      count: g.count,
      note: (fr ? g.note_fr : g.note) ?? null,
      members: g.members.map((m) => m.iso3),
    })),
  }));
}

export function findGroup(cats: GroupCategoryOption[] | null, id: string): GroupOption | null {
  for (const c of cats ?? []) {
    const g = c.groups.find((x) => x.id === id);
    if (g) return g;
  }
  return null;
}
