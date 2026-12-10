import Link from "next/link";
import geo from "@/lib/geo/africa.json";

/**
 * Static choropleth of the 54 ECA member States (server-rendered SVG, no map library).
 *
 * Each country gets a class from the page's scale (`fill`), or `missing`, which is drawn with a hatched texture so
 * "no accepted data" never looks like a low or zero value. Small island States also get a marker so they stay
 * visible. Every country carries a native hover title and, when `href` is set, is a keyboard-focusable link.
 * Pages must keep a table of the same values: the map is a view of it, not a replacement.
 */
export type MapCell = { fill: string; title: string; href?: string };
export type LegendItem = { fill: string; label: string };

type Geo = {
  viewBox: string;
  countries: Record<string, { d: string; cx: number; cy: number; small: boolean }>;
  others: { id: string; name: string; d: string }[];
};
const G = geo as Geo;

export function AfricaMap({
  id,
  title,
  description,
  cells,
  legend,
  highlight,
  missingLabel,
  otherLabel,
  disclaimer,
  compact = false,
}: {
  /** Unique per page: namespaces the SVG pattern and title ids. */
  id: string;
  title: string;
  description: string;
  cells: Record<string, MapCell>;
  legend: LegendItem[];
  highlight?: string;
  missingLabel: string;
  otherLabel: string;
  disclaimer: string;
  compact?: boolean;
}) {
  const hatch = `${id}-hatch`;
  const shapes = Object.entries(G.countries);
  const hasMissing = shapes.some(([iso]) => (cells[iso]?.fill ?? "missing") === "missing");
  return (
    <figure className={`africa-map${compact ? " africa-map--compact" : ""}`} aria-labelledby={`${id}-cap`}>
      <svg viewBox={G.viewBox} role="img" aria-labelledby={`${id}-t ${id}-d`} preserveAspectRatio="xMidYMid meet">
        <title id={`${id}-t`}>{title}</title>
        <desc id={`${id}-d`}>{description}</desc>
        <defs>
          <pattern id={hatch} width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <rect width="6" height="6" className="map-hatch-bg" />
            <line x1="0" y1="0" x2="0" y2="6" className="map-hatch-line" />
          </pattern>
        </defs>
        {shapes.map(([iso, s]) => {
          const cell = cells[iso] ?? { fill: "missing", title: `${iso}: ${missingLabel}` };
          const cls = `map-shape map-${cell.fill}${iso === highlight ? " map-hl" : ""}`;
          const fillAttr = cell.fill === "missing" ? `url(#${hatch})` : undefined;
          const body = (
            <>
              <path d={s.d} className={cls} fill={fillAttr} />
              {s.small ? <circle cx={s.cx} cy={s.cy} r={compact ? 9 : 7} className={cls} fill={fillAttr} /> : null}
              <title>{cell.title}</title>
            </>
          );
          return cell.href ? (
            <Link key={iso} href={cell.href} aria-label={cell.title} className="map-link">
              {body}
            </Link>
          ) : (
            <g key={iso}>{body}</g>
          );
        })}
        {/* Non-member territory, drawn last and twice: a dashed outline, then the fill without stroke on top, so
            only the outer boundary shows (never a line inside the territory). */}
        {G.others.map((o) => (
          <g key={o.id}>
            <path d={o.d} className="map-shape map-other" />
            <path d={o.d} className="map-other-fill">
              <title>{`${o.name}: ${otherLabel}`}</title>
            </path>
          </g>
        ))}
      </svg>
      <figcaption id={`${id}-cap`}>
        <ul className="map-legend">
          {legend.map((l) => (
            <li key={l.fill}>
              <svg width="18" height="12" aria-hidden="true">
                <rect width="18" height="12" rx="2" className={`map-shape map-${l.fill}`} />
              </svg>
              {l.label}
            </li>
          ))}
          {hasMissing ? (
            <li>
              <svg width="18" height="12" aria-hidden="true">
                <rect width="18" height="12" rx="2" className="map-shape map-missing" fill={`url(#${hatch})`} />
              </svg>
              {missingLabel}
            </li>
          ) : null}
          {G.others.length ? (
            <li>
              <svg width="18" height="12" aria-hidden="true">
                <rect width="18" height="12" rx="2" className="map-shape map-other" />
              </svg>
              {otherLabel}
            </li>
          ) : null}
        </ul>
        <p className="small muted map-disclaimer">{disclaimer}</p>
      </figcaption>
    </figure>
  );
}

/** Bins for the diverging price-change scale (percent): three steps per arm around a neutral band. */
export function changeFill(pct: number | null | undefined): string {
  if (pct === null || pct === undefined) return "missing";
  if (pct <= -25) return "dn3";
  if (pct <= -10) return "dn2";
  if (pct < -2) return "dn1";
  if (pct <= 2) return "mid";
  if (pct < 10) return "up1";
  if (pct < 25) return "up2";
  return "up3";
}

/** Five-step sequential bins for a share in [0, 1]; callers map "no data" to `missing` themselves. */
export function shareFill(share: number): string {
  if (share >= 0.8) return "s5";
  if (share >= 0.6) return "s4";
  if (share >= 0.4) return "s3";
  if (share >= 0.2) return "s2";
  return "s1";
}
