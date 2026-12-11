// French names of the registered indicators (the API serves English names). Codes stay visible next to names.
export const INDICATOR_NAMES_FR: Record<string, string> = {
  market_price: "Prix de marché",
  import_value: "Valeur des importations",
  import_quantity: "Quantité importée",
  export_value: "Valeur des exportations",
  export_quantity: "Quantité exportée",
  production_quantity: "Quantité produite",
  area_harvested: "Superficie récoltée",
  crop_yield: "Rendement des cultures",
  population_total: "Population totale",
  wage_rate: "Taux de salaire",
  exchange_rate: "Taux de change",
  household_resource: "Ressources des ménages",
  poverty_headcount: "Taux de pauvreté",
  gini_index: "Indice de Gini",
  stunting_prevalence: "Prévalence du retard de croissance (enquêtes)",
  wasting_prevalence: "Prévalence de l'émaciation (enquêtes)",
  overweight_prevalence: "Prévalence du surpoids (enquêtes)",
  stunting_prevalence_modelled: "Prévalence du retard de croissance (modélisée)",
  overweight_prevalence_modelled: "Prévalence du surpoids (modélisée)",
  refugees_hosted: "Réfugiés accueillis",
  asylum_seekers_hosted: "Demandeurs d'asile accueillis",
  idps_unhcr: "Personnes déplacées internes (HCR)",
  stateless_persons: "Personnes apatrides",
  rainfall_dekad_mm: "Pluviométrie décadaire (mm)",
  rainfall_1m_anomaly_pct: "Anomalie pluviométrique sur 1 mois (%)",
  rainfall_3m_anomaly_pct: "Anomalie pluviométrique sur 3 mois (%)",
  agricultural_stress_index: "Indice de stress agricole (ASI)",
};

export function indicatorName(locale: "en" | "fr", id: string, english: string): string {
  return locale === "fr" ? INDICATOR_NAMES_FR[id] ?? english : english;
}
