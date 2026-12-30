// The 54 ECA member States with their UN names (generated from backend/app/registry/countries.py).
// Used by the account and request forms so they need no API call to list countries.
import { placeName, type Locale } from "@/lib/i18n";

export const MEMBER_STATES: readonly (readonly [iso3: string, en: string, fr: string])[] = [
  ["DZA", "Algeria", "Algérie"],
  ["AGO", "Angola", "Angola"],
  ["BEN", "Benin", "Bénin"],
  ["BWA", "Botswana", "Botswana"],
  ["BFA", "Burkina Faso", "Burkina Faso"],
  ["BDI", "Burundi", "Burundi"],
  ["CPV", "Cabo Verde", "Cabo Verde"],
  ["CMR", "Cameroon", "Cameroun"],
  ["CAF", "Central African Republic", "République centrafricaine"],
  ["TCD", "Chad", "Tchad"],
  ["COM", "Comoros", "Comores"],
  ["COG", "Congo", "Congo"],
  ["CIV", "Côte d'Ivoire", "Côte d'Ivoire"],
  ["COD", "Democratic Republic of the Congo", "République démocratique du Congo"],
  ["DJI", "Djibouti", "Djibouti"],
  ["EGY", "Egypt", "Égypte"],
  ["GNQ", "Equatorial Guinea", "Guinée équatoriale"],
  ["ERI", "Eritrea", "Érythrée"],
  ["SWZ", "Eswatini", "Eswatini"],
  ["ETH", "Ethiopia", "Éthiopie"],
  ["GAB", "Gabon", "Gabon"],
  ["GMB", "Gambia", "Gambie"],
  ["GHA", "Ghana", "Ghana"],
  ["GIN", "Guinea", "Guinée"],
  ["GNB", "Guinea-Bissau", "Guinée-Bissau"],
  ["KEN", "Kenya", "Kenya"],
  ["LSO", "Lesotho", "Lesotho"],
  ["LBR", "Liberia", "Libéria"],
  ["LBY", "Libya", "Libye"],
  ["MDG", "Madagascar", "Madagascar"],
  ["MWI", "Malawi", "Malawi"],
  ["MLI", "Mali", "Mali"],
  ["MRT", "Mauritania", "Mauritanie"],
  ["MUS", "Mauritius", "Maurice"],
  ["MAR", "Morocco", "Maroc"],
  ["MOZ", "Mozambique", "Mozambique"],
  ["NAM", "Namibia", "Namibie"],
  ["NER", "Niger", "Niger"],
  ["NGA", "Nigeria", "Nigéria"],
  ["RWA", "Rwanda", "Rwanda"],
  ["STP", "Sao Tome and Principe", "Sao Tomé-et-Principe"],
  ["SEN", "Senegal", "Sénégal"],
  ["SYC", "Seychelles", "Seychelles"],
  ["SLE", "Sierra Leone", "Sierra Leone"],
  ["SOM", "Somalia", "Somalie"],
  ["ZAF", "South Africa", "Afrique du Sud"],
  ["SSD", "South Sudan", "Soudan du Sud"],
  ["SDN", "Sudan", "Soudan"],
  ["TGO", "Togo", "Togo"],
  ["TUN", "Tunisia", "Tunisie"],
  ["UGA", "Uganda", "Ouganda"],
  ["TZA", "United Republic of Tanzania", "République-Unie de Tanzanie"],
  ["ZMB", "Zambia", "Zambie"],
  ["ZWE", "Zimbabwe", "Zimbabwe"],
];

export function countryName(iso3: string, locale: Locale): string {
  const c = MEMBER_STATES.find((r) => r[0] === iso3);
  return c ? placeName(locale, c[1], c[2]) : iso3;
}

/** Options sorted by the name in the reader's language. */
export function countryOptions(locale: Locale): { iso3: string; name: string }[] {
  return MEMBER_STATES.map((r) => ({ iso3: r[0], name: placeName(locale, r[1], r[2]) })).sort((a, b) =>
    a.name.localeCompare(b.name, locale),
  );
}
