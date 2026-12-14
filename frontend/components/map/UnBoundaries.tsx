import geo from "@/lib/geo/africa.json";

/**
 * UN-conformant Africa geometry, shared by every map so no two maps can draw a border differently.
 *
 * Source: UN Geospatial BNDA_simplified (country areas) and BNDL_simplified (typed boundary lines), built by
 * backend/scripts/build_africa_map.py. Country shapes are fills and pointer targets only; borders are always
 * drawn from the UN lines, on top of the fills, with the type the UN gives each segment.
 */
export type AfricaGeo = {
  viewBox: string;
  disclaimer: string;
  countries: Record<string, { d: string; cx: number; cy: number; small: boolean }>;
  /** Non-member units drawn without data (Western Sahara). */
  others: { id: string; name: string; d: string }[];
  /** Areas attributed to no country (Halaib Triangle, Bir Tawil, Ilemi area). */
  undetermined: { id: string; name: string; d: string }[];
  coast: string;
  lines: { international: string; undetermined: string; special: string };
};
export const AFRICA = geo as AfricaGeo;

/**
 * Coastline and UN boundary lines, drawn above the country fills. Solid: international boundary; dashed:
 * undetermined boundary; dash-dot: special boundary (none in Africa in the current UN data, kept for fidelity).
 * Decorative for assistive technology: the map's title, description and table carry the content.
 */
export function UnBoundaryLines({ className = "" }: { className?: string }) {
  const { coast, lines } = AFRICA;
  const all = lines.international + lines.undetermined + lines.special;
  return (
    <g className={`unb ${className}`} aria-hidden="true" pointerEvents="none">
      <path d={coast} className="unb-coast" vectorEffect="non-scaling-stroke" />
      <path d={all} className="unb-casing" vectorEffect="non-scaling-stroke" />
      <path d={lines.international} className="unb-line unb-intl" vectorEffect="non-scaling-stroke" />
      <path d={lines.undetermined} className="unb-line unb-undet" vectorEffect="non-scaling-stroke" />
      {lines.special ? <path d={lines.special} className="unb-line unb-special" vectorEffect="non-scaling-stroke" /> : null}
    </g>
  );
}
