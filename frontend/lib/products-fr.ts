// French text of the analytical products. The API serves the English text of backend/app/analytics/registry.py
// (PRODUCTS); product cards use these when the interface is in French. Keep in step with that file: an id missing
// here falls back to the English text from the API.
import type { Locale } from "./i18n";

export interface ProductText {
  question: string;
  method: string;
  units: string;
  failure_behaviour: string;
  uncertainty: string;
}

export const PRODUCTS_FR: Record<string, ProductText> = {
  price_change: {
    question: "De combien le prix d'un produit a-t-il varié sur un marché entre deux périodes ?",
    method:
      "100 × (actuel / référence − 1), calculé uniquement lorsque le marché, le produit, la qualité, le type de prix, la devise et l'unité standardisée sont identiques. Référence nulle ou manquante → non éligible.",
    units: "pourcentage",
    failure_behaviour: "Renvoie un résultat non éligible avec les contrôles de comparabilité en échec ; aucun chiffre n'est affiché.",
    uncertainty:
      "Hérite de l'incertitude de la collecte des prix à la source ; les indicateurs « aggregate » ou « forecast » du PAM sont conservés.",
  },
  basket_cost: {
    question: "Combien coûte un panier alimentaire défini sur un marché au cours d'une période ?",
    method: "somme(quantité × prix unitaire) sur les articles du panier, tous dans la même devise, le même type de prix et la même période.",
    units: "devise par panier",
    failure_behaviour: "Liste les articles manquants ou incompatibles ; le résultat est marqué non éligible.",
    uncertainty: "Des articles manquants rendent le panier incomplet ; un total partiel n'est jamais présenté comme le coût complet.",
  },
  purchasing_power: {
    question: "Les ressources des ménages, les salaires ou les transferts appariés couvrent-ils le panier ?",
    method:
      "valeur des ressources / coût du panier, sur une base cohérente par ménage ou par personne ; les hypothèses relatives aux dépenses non alimentaires sont consignées.",
    units: "paniers par période (ratio)",
    failure_behaviour:
      "Sans données appariées sur les ressources, le produit se replie sur un examen de la pression sur les prix alimentaires et toute formulation sur l'accessibilité financière est bloquée.",
    uncertainty: "Dépend de la représentativité de la source des ressources ; consignée pour chaque donnée d'entrée.",
  },
  price_pressure: {
    question: "Un prix est-il anormalement élevé pour la saison par rapport aux années précédentes ?",
    method:
      "100 × (actuel / moyenne(même mois des années précédentes) − 1) ; signal de vigilance à partir de 20 % (règle expérimentale).",
    units: "pourcentage",
    failure_behaviour: "Non éligible avec moins de 3 années de référence comparables.",
    uncertainty: "Une référence courte est sensible à une seule année ; les années utilisées sont listées.",
  },
  import_dependence: {
    question: "Quelle part de l'offre apparente d'un produit est importée ?",
    method: "100 × importations / (production + importations − exportations) ; dénominateur d'offre apparente explicite.",
    units: "pourcentage",
    failure_behaviour:
      "Non éligible lorsqu'une quantité manque ou que les classifications ne sont pas comparables (par exemple le riz).",
    uncertainty:
      "Variations de stocks inconnues ; l'alignement entre campagne agricole et année civile est supposé et indiqué.",
  },
  supplier_concentration: {
    question: "Dans quelle mesure les origines des importations d'un pays sont-elles concentrées pour un produit ?",
    method: "IHH = somme(part du partenaire²) sur une base déclarée, échelle de 0 à 10 000 ; la couverture des partenaires est indiquée.",
    units: "IHH (0–10 000)",
    failure_behaviour: "Non éligible lorsque la couverture des partenaires est inférieure au seuil configuré.",
    uncertainty: "Les lacunes des données miroirs et les partenaires non attribués sont indiqués comme couverture.",
  },
  import_bill_sensitivity: {
    question:
      "Comment une facture d'importation évoluerait-elle selon des hypothèses explicites de prix, de quantité ou de change ?",
    method:
      "quantité × prix × conversion de change pour la référence et pour chaque scénario ; un scénario de sensibilité mécanique.",
    units: "USD et monnaie locale",
    failure_behaviour: "Les données manquantes ou incompatibles sont listées ; aucune valeur de scénario n'est produite.",
    uncertainty: "Un scénario, pas une prévision ; les hypothèses sont affichées avec chaque chiffre.",
  },
  ag_stress_exposure: {
    question: "Quelle part de la superficie agricole valide en saison est soumise à un stress ?",
    method:
      "100 × superficie agricole valide en saison touchée / superficie agricole valide en saison totale (pondérée par la superficie ; app.analytics.exposure.agricultural_stress_exposure).",
    units: "pourcentage de la superficie valide",
    failure_behaviour:
      "Non éligible lorsque la fraction de superficie valide est inférieure au minimum configuré ; la couverture est indiquée, le pourcentage ne l'est pas. La lecture des rasters nécessite une pile GDAL/rasterio (en attente) ; FAO ASIS publie l'ASI équivalent par unité admin 1, utilisé comme donnée attribuée.",
    uncertainty: "Fraction de superficie valide indiquée ; en dessous du minimum (80 % par défaut), le produit est non éligible.",
  },
  population_exposure: {
    question: "Combien de personnes vivent dans l'emprise documentée d'un aléa ?",
    method:
      "somme(effectif × chevauchement fractionnaire) sur les cellules valides ; conservation des effectifs ; présenté comme une exposition modélisée (app.analytics.exposure.population_exposure).",
    units: "personnes (modélisé)",
    failure_behaviour:
      "Non éligible pour les surfaces de densité, les dates de population trop éloignées de l'année de l'aléa, les grilles mal alignées ou un nombre insuffisant de cellules valides.",
    uncertainty: "Estimation modélisée ; jamais substituée au dénominateur d'une évaluation officielle.",
  },
  rainfall_anomaly_summary: {
    question: "Comment les pluies récentes dans un pays se comparent-elles à sa moyenne de long terme ?",
    method:
      "anomalie moyenne pondérée par pixel sur les unités administratives d'une seule série ; part de la superficie sous 75 % (déficit) et au-dessus de 125 % (excédent) de la moyenne. Les deux séries ne sont jamais mélangées dans un même calcul.",
    units: "% de la moyenne de long terme (période de référence indiquée dans le calcul)",
    failure_behaviour: "Non éligible lorsque les unités ayant des valeurs couvrent moins de 90 % des pixels du pays.",
    uncertainty:
      "CHIRPS combine satellite et stations ; les décades provisoires sont signalées et révisées ultérieurement.",
  },
};

/** The product's text in the interface language; any field without a French version keeps the API's English text. */
export function productText<T extends { id: string; question: string; method: string; units: string; failure_behaviour: string }>(
  locale: Locale,
  p: T,
): T {
  const fr = locale === "fr" ? PRODUCTS_FR[p.id] : undefined;
  return fr
    ? { ...p, question: fr.question, method: fr.method, units: fr.units, failure_behaviour: fr.failure_behaviour }
    : p;
}
