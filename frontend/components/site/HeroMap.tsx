import Link from "next/link";
import geo from "@/lib/geo/africa.json";

type Geo = {
  viewBox: string;
  countries: Record<string, { d: string; cx: number; cy: number; small: boolean }>;
  others: { id: string; name: string; d: string }[];
};
const G = geo as Geo;

/** Decorative-but-useful map for the landing hero: every member State is a link to its country profile. */
export function HeroMap({ names, title, description }: { names: Record<string, string>; title: string; description: string }) {
  return (
    <svg className="hero-map" viewBox={G.viewBox} role="img" aria-labelledby="hm-t hm-d" preserveAspectRatio="xMidYMid meet">
      <title id="hm-t">{title}</title>
      <desc id="hm-d">{description}</desc>
      {G.others.map((o) => (
        <path key={o.id} d={o.d} className="hero-map__other" />
      ))}
      {Object.entries(G.countries).map(([iso, s]) => (
        <Link key={iso} href={`/countries/${iso}`} className="hero-map__link">
          <title>{names[iso] ?? iso}</title>
          <path d={s.d} className="hero-map__c" />
          {s.small ? <circle cx={s.cx} cy={s.cy} r={7} className="hero-map__c hero-map__dot" /> : null}
        </Link>
      ))}
    </svg>
  );
}
