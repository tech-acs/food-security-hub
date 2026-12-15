import type { GroupCategoryOption } from "@/lib/country-groups";

/**
 * The ECA groupings as <optgroup>s for a <select>: category, then each group with its declared count. One list for
 * every picker, so the landing filter and the data-request form name the same groups the same way.
 */
export function CountryGroupOptions({ cats, prefix = "" }: { cats: GroupCategoryOption[]; /** Prepended to each value, e.g. "grp:". */ prefix?: string }) {
  return (
    <>
      {cats.map((c) => (
        <optgroup key={c.id} label={c.name}>
          {c.groups.map((g) => (
            <option key={g.id} value={`${prefix}${g.id}`}>
              {g.name} ({g.count}){g.note ? " *" : ""}
            </option>
          ))}
        </optgroup>
      ))}
    </>
  );
}
