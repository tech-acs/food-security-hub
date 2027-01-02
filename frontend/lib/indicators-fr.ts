// French names of the registered indicators (the API serves English names). Codes stay visible next to names.
import type { Locale } from "./i18n";
import { INDICATOR_NAMES_AR, INDICATOR_NAMES_PT } from "./indicators-ar-pt";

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
  idps_dtm: "Personnes déplacées internes (DTM de l'OIM, évaluation de référence)",
  stateless_persons: "Personnes apatrides",
  conflict_events: "Événements de violence organisée (UCDP)",
  conflict_fatalities: "Décès dus à la violence organisée (estimation centrale UCDP)",
  rainfall_dekad_mm: "Pluviométrie décadaire (mm)",
  rainfall_1m_anomaly_pct: "Anomalie pluviométrique sur 1 mois (%)",
  rainfall_3m_anomaly_pct: "Anomalie pluviométrique sur 3 mois (%)",
  temperature_2m_monthly_c: "Température moyenne mensuelle à 2 m (ERA5-Land)",
  temperature_2m_anomaly_c: "Anomalie mensuelle de température à 2 m (ERA5-Land)",
  seasonal_rain_below_normal_prob: "Probabilité de pluies inférieures à la normale, prochaines saisons (NMME)",
  seasonal_temp_above_normal_prob: "Probabilité de températures supérieures à la normale, prochaines saisons (NMME)",
  seasonal_rain_below_normal_prob_c3s: "Probabilité de pluies inférieures à la normale, prochaines saisons (ECMWF)",
  seasonal_temp_above_normal_prob_c3s: "Probabilité de températures supérieures à la normale, prochaines saisons (ECMWF)",
  vegetation_health_index: "Indice de santé de la végétation (NOAA)",
  vegetation_stress_area_pct: "Superficie sous stress de végétation (NOAA)",
  population_gridded_admin1: "Population par unité admin 1 (estimation WorldPop)",
  evapotranspiration_mm: "Eau consommée par les terres en un an (FAO WaPOR)",
  evapotranspiration_pct_of_average: "Eau consommée par les terres, % de la moyenne (FAO WaPOR)",
  food_price_index_estimated: "Indice des prix alimentaires, estimation nationale (Banque mondiale)",
  food_price_inflation_estimated: "Variation des prix alimentaires sur un an, estimation nationale (Banque mondiale)",
  soil_moisture_l1_m3m3: "Humidité du sol en surface (ERA5-Land, 0–7 cm)",
  soil_moisture_l1_anomaly_pct: "Anomalie d'humidité du sol en surface (ERA5-Land)",
  agricultural_stress_index: "Indice de stress agricole (ASI)",
  acute_fi_population_analysed: "Population analysée (Cadre Harmonisé / IPC)",
  acute_fi_phase3plus: "Population en phase 3 ou plus (Cadre Harmonisé / IPC)",
  minimum_wage_monthly: "Salaire minimum mensuel légal",
  earnings_monthly_mean: "Gains mensuels moyens des salariés",
  social_protection_coverage: "Couverture de la protection sociale",
  social_assistance_coverage: "Couverture de l'assistance sociale",
  social_assistance_coverage_q1: "Couverture de l'assistance sociale, quintile le plus pauvre",
  social_protection_adequacy: "Adéquation de la protection sociale",
  social_assistance_adequacy: "Adéquation de l'assistance sociale",
  undernourishment_prevalence: "Prévalence de la sous-alimentation (ODD 2.1.1)",
  undernourished_people: "Nombre de personnes sous-alimentées",
  fies_moderate_severe_prevalence: "Insécurité alimentaire modérée ou grave (FIES, ODD 2.1.2)",
  fies_severe_prevalence: "Insécurité alimentaire grave (FIES, ODD 2.1.2)",
  fies_moderate_severe_people: "Personnes en insécurité alimentaire modérée ou grave (FIES)",
  fies_severe_people: "Personnes en insécurité alimentaire grave (FIES)",
  fies_moderate_severe_prevalence_by_sex: "Insécurité alimentaire modérée ou grave par sexe (FIES)",
  fies_severe_prevalence_by_sex: "Insécurité alimentaire grave par sexe (FIES)",
  fies_moderate_severe_people_by_sex: "Adultes en insécurité alimentaire modérée ou grave par sexe (FIES)",
  fies_severe_people_by_sex: "Adultes en insécurité alimentaire grave par sexe (FIES)",
  anaemia_women_prevalence: "Anémie, femmes de 15 à 49 ans",
  anaemic_women: "Nombre de femmes de 15 à 49 ans anémiées",
  exclusive_breastfeeding_rate: "Allaitement exclusif, nourrissons de 0 à 5 mois (enquêtes)",
  minimum_dietary_diversity_children: "Diversité alimentaire minimale, enfants de 6 à 23 mois (enquêtes)",
  minimum_acceptable_diet_children: "Apport alimentaire minimal acceptable, enfants de 6 à 23 mois (enquêtes)",
  low_birthweight_prevalence: "Insuffisance pondérale à la naissance (modèle UNICEF-OMS)",
  adult_obesity_prevalence: "Obésité, adultes de 18 ans et plus",
  obese_adults: "Nombre d'adultes obèses, 18 ans et plus",
  fewsnet_highest_phase: "Phase la plus élevée cartographiée par FEWS NET",
  fewsnet_phase3plus_range: "Personnes en phase 3 ou plus, fourchette de FEWS NET (limite inférieure)",
  healthy_diet_cost_ppp: "Coût d'une alimentation saine",
  healthy_diet_unaffordable_pct: "Population n'ayant pas les moyens d'une alimentation saine",
  healthy_diet_unaffordable_people: "Personnes n'ayant pas les moyens d'une alimentation saine",
};

export function indicatorName(locale: Locale, id: string, english: string): string {
  const names = { en: null, fr: INDICATOR_NAMES_FR, ar: INDICATOR_NAMES_AR, pt: INDICATOR_NAMES_PT }[locale];
  return names?.[id] ?? english;
}

// French definitions of the registered indicators. Keep in step with backend/app/registry/indicators.py; an id
// missing here falls back to the English definition from the API.
export const INDICATOR_DEFINITIONS_FR: Record<string, string> = {
  market_price:
    "Prix déclaré pour un produit sur un marché nommé, avec unité, type de prix (détail/gros) et devise explicites. Standardisé en prix par kg ou par litre lorsque l'unité le permet.",
  import_value: "Valeur des importations déclarée par les douanes (USD, CAF) par déclarant, partenaire, code SH et année.",
  import_quantity: "Poids net des importations déclaré par les douanes par déclarant, partenaire, code SH et année.",
  production_quantity: "Quantité produite par produit et par campagne agricole (FAOSTAT QCL, élément 5510).",
  area_harvested: "Superficie récoltée par produit et par année (FAOSTAT QCL, élément 5312).",
  crop_yield: "Production par superficie récoltée (FAOSTAT QCL, élément 5412), telle que déclarée.",
  export_value: "Valeur des exportations déclarée par les douanes (USD, FAB) par déclarant, partenaire, code SH et année.",
  export_quantity: "Poids net des exportations déclaré par les douanes par déclarant, partenaire, code SH et année.",
  population_total: "Population totale en milieu d'année (référence nationale convenue pour les dénominateurs).",
  wage_rate:
    "Salaire journalier d'une catégorie de main-d'œuvre nommée, relevé sur un marché (par exemple « Wage (casual labour) » du PAM). Donnée sur les ressources par travailleur et par jour ; ce n'est pas un revenu des ménages.",
  exchange_rate:
    "Taux de change tel que déclaré, avec un sens explicite (unités de monnaie locale par USD) et le statut officiel/non officiel conservé depuis le libellé du produit.",
  household_resource:
    "Revenu ou dépenses des ménages, salaire ou valeur de transfert appariés, avec leur base de population (par ménage ou par personne) et leur période. Requis pour toute affirmation sur l'accessibilité financière.",
  poverty_headcount:
    "Part de la population sous le seuil de pauvreté international renvoyée par PIP (3,00 $ US/jour, PPA 2021), par niveau de déclaration et type de bien-être (revenu ou consommation).",
  gini_index: "Inégalité de la distribution du bien-être mesurée par enquête, de 0 à 100.",
  stunting_prevalence:
    "Taille pour l'âge inférieure à −2 ET de la norme de l'OMS, enfants de 0 à 59 mois ; estimation d'enquête avec le nom de l'enquête et l'intervalle à 95 % (JME).",
  wasting_prevalence:
    "Poids pour la taille inférieur à −2 ET, enfants de 0 à 59 mois ; estimation d'enquête (JME). Saisonnier ; il n'existe pas de série modélisée.",
  overweight_prevalence: "Poids pour la taille supérieur à +2 ET, enfants de 0 à 59 mois ; estimation d'enquête (JME).",
  stunting_prevalence_modelled:
    "Estimation annuelle modélisée du retard de croissance au niveau national (JME) ; ce n'est pas un résultat d'enquête.",
  overweight_prevalence_modelled:
    "Estimation annuelle modélisée du surpoids au niveau national (JME) ; ce n'est pas un résultat d'enquête.",
  refugees_hosted: "Réfugiés relevant du mandat du HCR dans le pays d'asile (effectif en fin d'année).",
  asylum_seekers_hosted: "Demandeurs d'asile dans le pays d'asile (effectif en fin d'année).",
  idps_unhcr:
    "Personnes déplacées internes du fait d'un conflit, protégées ou assistées par le HCR ; ce n'est pas un décompte complet des déplacés internes (voir la DTM de l'OIM).",
  idps_dtm:
    "Personnes déplacées internes présentes (numPresentIdpInd) selon les évaluations de référence de la DTM, par État membre ou par unité admin 1 telle que publiée par la DTM, pour le dernier cycle d'une opération DTM, à sa date de référence. Une valeur par opération : les opérations peuvent se recouper et ne sont jamais additionnées. Accès restreint tant que la licence de partage de données de l'OIM n'est pas enregistrée.",
  stateless_persons: "Personnes apatrides déclarées au HCR (effectif en fin d'année).",
  conflict_events:
    "Événements de violence organisée meurtrière (étatique, non étatique, unilatérale ; au moins un décès) dont la date de fin tombe dans le mois, codés par l'UCDP : GED annuel, ou UCDP Candidate (provisoire) pour les mois récents. Le Sahara occidental et les zones indéterminées ne sont comptés dans aucun pays.",
  conflict_fatalities:
    "Somme des estimations centrales de décès de l'UCDP sur les événements du mois (estimations basse et haute et décès de civils conservés en attributs). Provisoire pour les mois UCDP Candidate.",
  rainfall_dekad_mm:
    "Cumul des pluies sur la décade (8 à 11 jours), moyenné sur l'unité administrative : CHIRPS v3 traité par le Hub (série actuelle) ou CHIRPS v2 via le PAM (historique jusqu'à 2026). Les deux séries sont distinctes.",
  rainfall_1m_anomaly_pct:
    "Pluies du mois se terminant à la décade, en % de la moyenne de long terme de la série (100 = normale) : 1991–2020 pour CHIRPS v3, 1989–2018 pour l'historique v2. Ne jamais comparer d'une série à l'autre.",
  rainfall_3m_anomaly_pct:
    "Pluies des 3 mois se terminant à la décade, en % de la moyenne de long terme de la série (100 = normale) : 1991–2020 pour CHIRPS v3, 1989–2018 pour l'historique v2. Ne jamais comparer d'une série à l'autre.",
  temperature_2m_monthly_c:
    "Température moyenne de l'air à 2 m au-dessus du sol sur le mois civil, moyennée sur l'unité admin 1 (réanalyse ERA5-Land, mailles de 0,1°, traitée par le Hub).",
  temperature_2m_anomaly_c:
    "Température moyenne mensuelle à 2 m de l'unité moins sa moyenne 1991–2020 pour le même mois civil, en °C (positif = plus chaud que la normale). ERA5-Land, traité par le Hub.",
  seasonal_rain_below_normal_prob:
    "Probabilité multimodèle calibrée de la NOAA que les pluies d'un prochain trimestre se situent dans le tiers le plus sec des saisons passées (un tiers = pas de signal), moyennée sur l'unité admin 1. Les probabilités de pluies proches de la normale et supérieures à la normale sont conservées avec elle. Prévision, non observation ; sa fiabilité locale n'a pas été évaluée par le Hub.",
  seasonal_temp_above_normal_prob:
    "Probabilité multimodèle calibrée de la NOAA que la température moyenne d'un prochain trimestre se situe dans le tiers le plus chaud des saisons passées (un tiers = pas de signal), moyennée sur l'unité admin 1. Les deux autres probabilités sont conservées avec elle. Prévision, non observation.",
  seasonal_rain_below_normal_prob_c3s:
    "Part des 51 membres de la prévision SEAS5 du CEPMMT dont la pluie de la saison tombe dans le tiers le plus sec des prévisions passées du modèle (1993–2016 ; un tiers = pas de signal), moyennée sur l'unité admin 1. Non calibrée, donc souvent trop sûre d'elle. Un second avis à côté de la prévision de la NOAA ; elle ne déclenche aucune alerte.",
  seasonal_temp_above_normal_prob_c3s:
    "Part des 51 membres de la prévision SEAS5 du CEPMMT dont la température moyenne de la saison tombe dans le tiers le plus chaud des prévisions passées du modèle (1993–2016 ; un tiers = pas de signal), moyennée sur l'unité admin 1. Non calibrée.",
  vegetation_health_index:
    "Moyenne, sur l'unité admin 1, de l'indice hebdomadaire de santé de la végétation de la NOAA (0–100). Il compare la verdure et la chaleur de surface de la semaine à celles des années passées : 50 est ordinaire, moins de 35 indique un stress. Toutes les terres, pas seulement les cultures ; peu parlant dans les déserts et hors saison de croissance.",
  vegetation_stress_area_pct:
    "Part de la superficie de l'unité admin 1 dont l'indice hebdomadaire de santé de la végétation est inférieur à 35 (NOAA STAR, 4 km). Toutes les terres, pas seulement les cultures.",
  population_gridded_admin1:
    "Nombre estimé d'habitants de l'unité admin 1 : somme des effectifs de WorldPop sur une grille de 1 km (Global 2015–2030, R2025A), ajustés par WorldPop aux totaux nationaux de l'ONU. Estimation d'un modèle, pas un recensement.",
  evapotranspiration_mm:
    "Évapotranspiration réelle et interception : eau rendue à l'air par le sol, les plantes et les feuilles mouillées pendant l'année civile, moyennée sur l'unité admin 1 (FAO WaPOR v3, environ 300 m).",
  evapotranspiration_pct_of_average:
    "Évapotranspiration réelle annuelle de l'unité en % de sa propre moyenne sur les années disponibles (depuis 2018, au moins cinq). Une valeur basse signifie que les plantes et le sol ont rendu moins d'eau que d'habitude, souvent parce qu'il y en avait moins.",
  food_price_index_estimated:
    "Real Time Food Prices de la Banque mondiale : valeur de clôture de l'indice mensuel des prix alimentaires, moyenne nationale des marchés, en monnaie locale. Les prix manquants sont estimés par apprentissage automatique. Ne comparer un pays qu'à lui-même.",
  food_price_inflation_estimated:
    "Real Time Food Prices de la Banque mondiale : variation de l'indice national des prix alimentaires sur 12 mois. En partie estimée par apprentissage automatique ; ce n'est pas l'inflation officielle des prix à la consommation.",
  soil_moisture_l1_m3m3:
    "Teneur volumique moyenne en eau de la couche superficielle du sol (0–7 cm) sur le mois, moyennée sur l'unité admin 1 (réanalyse ERA5-Land : valeur modélisée, non mesurée).",
  soil_moisture_l1_anomaly_pct:
    "Humidité du sol en surface du mois en % de la moyenne 1991–2020 de l'unité pour le même mois civil (100 = normale, moins de 100 = plus sec). Signalée « low_baseline » sur les sols très secs.",
  agricultural_stress_index:
    "Part (%) des terres cultivées de l'unité administrative dont l'indice de santé de la végétation (VHI) moyen est inférieur à 35 sur la saison en cours (FAO ASIS). Stress environnemental uniquement : ni perte de récolte, ni rendement, ni phase d'insécurité alimentaire.",
  acute_fi_population_analysed:
    "Population des zones couvertes par une analyse de l'insécurité alimentaire aiguë du Cadre Harmonisé ou de l'IPC, situation courante ou projetée, pour une période de référence. Somme sur les zones analysées, et non population nationale.",
  acute_fi_phase3plus:
    "Personnes classées en phase 3 (Crise) à phase 5 (Catastrophe/Famine) d'insécurité alimentaire aiguë dans les zones analysées, situation courante ou projetée, pour une période de référence. À lire avec la population analysée ; les projections sont indiquées comme telles.",
  minimum_wage_monthly:
    "Salaire minimum mensuel fixé par la loi ou la réglementation, en monnaie locale courante (ILOSTAT). Le type de minimum (national unique, SMIG, par profession ou par secteur) est conservé ; plancher légal par travailleur, ni revenu des ménages ni gain effectif des travailleurs informels ou agricoles.",
  earnings_monthly_mean:
    "Gains mensuels moyens des salariés, deux sexes, en monnaie locale courante (ILOSTAT, surtout enquêtes sur la population active). Exclut les indépendants ; par travailleur, pas le revenu des ménages.",
  social_protection_coverage:
    "Part de la population vivant dans un ménage bénéficiaire d'un programme de protection sociale ou du marché du travail, l'année de l'enquête (ASPIRE).",
  social_assistance_coverage:
    "Part de la population vivant dans un ménage bénéficiaire de l'assistance sociale (filets sociaux), l'année de l'enquête (ASPIRE).",
  social_assistance_coverage_q1:
    "Part du cinquième le plus pauvre de la population (bien-être après transferts) vivant dans un ménage bénéficiaire de l'assistance sociale, l'année de l'enquête (ASPIRE).",
  social_protection_adequacy:
    "Prestations de protection sociale et du marché du travail en part du bien-être total des ménages bénéficiaires, l'année de l'enquête (ASPIRE).",
  social_assistance_adequacy:
    "Prestations d'assistance sociale en part du bien-être total des ménages bénéficiaires, l'année de l'enquête (ASPIRE).",
  undernourishment_prevalence:
    "Part de la population dont la consommation alimentaire habituelle ne fournit pas l'énergie nécessaire à une vie normale, active et saine. Estimation modélisée de la FAO, moyenne sur 3 ans ; les petites valeurs publiées « <2,5 » sont enregistrées à 2,5 avec le signal below_threshold.",
  undernourished_people: "Personnes sous-alimentées (numérateur de l'ODD 2.1.1), estimation modélisée de la FAO, moyenne sur 3 ans.",
  fies_moderate_severe_prevalence:
    "Part de la population vivant dans un ménage en insécurité alimentaire modérée ou grave, mesurée par l'échelle FIES ; FAO, moyenne sur 3 ans avec son intervalle de confiance. Mesure annuelle fondée sur l'expérience vécue, pas une phase d'insécurité alimentaire aiguë.",
  fies_severe_prevalence:
    "Part de la population vivant dans un ménage en insécurité alimentaire grave (FIES) ; FAO, moyenne sur 3 ans avec son intervalle de confiance.",
  fies_moderate_severe_people:
    "Personnes vivant dans un ménage en insécurité alimentaire modérée ou grave (numérateur de l'ODD 2.1.2, FIES) ; FAO, moyenne sur 3 ans avec son intervalle de confiance. Jamais additionnées ni comparées aux personnes en phase 3 ou plus du CH/IPC.",
  fies_severe_people:
    "Personnes vivant dans un ménage en insécurité alimentaire grave (FIES) ; FAO, moyenne sur 3 ans avec son intervalle de confiance. Déjà comptées dans le nombre modéré ou grave.",
  fies_moderate_severe_prevalence_by_sex:
    "Part des femmes adultes, et des hommes adultes, en insécurité alimentaire modérée ou grave (FIES) ; FAO, moyenne sur 3 ans avec son intervalle de confiance. `attrs.group` vaut F ou M. Jamais le chiffre national.",
  fies_severe_prevalence_by_sex:
    "Part des femmes adultes, et des hommes adultes, en insécurité alimentaire grave (FIES) ; FAO, moyenne sur 3 ans avec son intervalle de confiance. `attrs.group` vaut F ou M. Jamais le chiffre national.",
  fies_moderate_severe_people_by_sex:
    "Femmes adultes, et hommes adultes, en insécurité alimentaire modérée ou grave (FIES) ; FAO, moyenne sur 3 ans avec son intervalle de confiance. Les deux ne s'additionnent pas pour donner le nombre national, qui compte aussi les enfants.",
  fies_severe_people_by_sex:
    "Femmes adultes, et hommes adultes, en insécurité alimentaire grave (FIES) ; FAO, moyenne sur 3 ans avec son intervalle de confiance. Les deux ne s'additionnent pas pour donner le nombre national, qui compte aussi les enfants.",
  anaemia_women_prevalence:
    "Part des femmes de 15 à 49 ans, enceintes ou non, dont l'hémoglobine est inférieure au seuil de l'OMS : estimation modélisée de l'OMS avec son intervalle, republiée par l'UNICEF et comparée au chiffre de l'OMS.",
  anaemic_women:
    "Femmes de 15 à 49 ans, enceintes ou non, dont l'hémoglobine est inférieure au seuil de l'OMS : estimation modélisée de l'OMS avec son intervalle (publiée en milliers).",
  exclusive_breastfeeding_rate:
    "Part des nourrissons de 0 à 5 mois nourris uniquement au lait maternel la veille de l'enquête (UNICEF). Une valeur plus élevée est meilleure.",
  minimum_dietary_diversity_children:
    "Part des enfants de 6 à 23 mois ayant consommé la veille de l'enquête des aliments d'au moins cinq des huit groupes (UNICEF). Une valeur plus élevée est meilleure.",
  minimum_acceptable_diet_children:
    "Part des enfants de 6 à 23 mois ayant reçu la veille de l'enquête à la fois assez de groupes d'aliments et assez de repas (UNICEF). Une valeur plus élevée est meilleure.",
  low_birthweight_prevalence:
    "Part des naissances vivantes de moins de 2 500 grammes : estimation modélisée UNICEF-OMS avec son intervalle. La série publiée s'arrête en 2020.",
  adult_obesity_prevalence:
    "Part des adultes de 18 ans ou plus en situation d'obésité : estimation de l'OMS pour l'année, republiée par la FAO dans sa série d'indicateurs de la sécurité alimentaire, sans intervalle.",
  obese_adults:
    "Adultes de 18 ans ou plus en situation d'obésité : estimation de l'OMS pour l'année, republiée par la FAO, sans intervalle.",
  fewsnet_highest_phase:
    "Phase d'insécurité alimentaire aiguë la plus élevée (1 à 5) parmi les zones et les sites cartographiés par FEWS NET dans le pays, pour son scénario actuel, à court ou à moyen terme. Évaluation propre à FEWS NET, compatible avec l'IPC : ni une phase du Cadre Harmonisé ou de l'IPC, ni la phase du pays.",
  fewsnet_phase3plus_range:
    "Personnes en phase 3 ou plus au cours d'un mois, estimées par FEWS NET et publiées sous forme de fourchette : la valeur est la limite inférieure, accompagnée de la fourchette. Jamais combinée ni comparée aux totaux du Cadre Harmonisé ou de l'IPC, dont les zones, les périodes et les méthodes diffèrent.",
  healthy_diet_cost_ppp:
    "Coût des aliments disponibles localement les moins chers couvrant le panier d'alimentation saine, en dollars en parité de pouvoir d'achat par personne et par jour (FAO/Banque mondiale, SOFI).",
  healthy_diet_unaffordable_pct:
    "Part de la population dont le revenu (52 % de celui-ci, méthode SOFI) est inférieur au coût d'une alimentation saine (FAO/Banque mondiale).",
  healthy_diet_unaffordable_people: "Nombre de personnes n'ayant pas les moyens d'une alimentation saine (FAO/Banque mondiale, SOFI).",
};

export function indicatorDefinition(locale: Locale, id: string, english: string): string {
  return locale === "fr" ? INDICATOR_DEFINITIONS_FR[id] ?? english : english;
}
