// French text of the nine module descriptions. The API serves the registry's English text; module pages use these
// when the interface is in French. Keep in step with backend/app/registry/data/module_registry.json.
import type { Locale } from "./i18n";

export interface ModuleText {
  name: string;
  kind: string;
  question: string;
  analysis: string;
  products: string;
  minimum: string;
  cadence: string;
  pilot: string;
}

const EVIDENCE = "Module de données probantes";
const WORKSPACE = "Espace de décision partagé";

export const MODULES_FR: Record<string, ModuleText> = {
  M1: {
    name: "Sécurité alimentaire et nutrition",
    kind: EVIDENCE,
    question: "Qui est touché, quelle est la gravité de la situation, et quels résultats nutritionnels et alimentaires sont documentés ?",
    analysis:
      "Présenter comme des mesures distinctes la gravité aiguë évaluée, les populations analysées, les tendances de la FIES et de la sous-alimentation, l'accessibilité financière d'une alimentation saine et la nutrition de l'enfant. Conserver l'identité de l'évaluation d'origine, le dénominateur de population, la date d'enquête et le statut de modélisation.",
    products: "Carte de situation ; chronologie des évaluations ; profil nutrition et alimentation saine ; comparaison des sources.",
    minimum:
      "Une évaluation ou une estimation statistique datée et attribuable, au domaine de déclaration connu. Une évaluation expirée reste une donnée historique. L'insécurité alimentaire, la malnutrition et l'exposition de la population sont des résultats distincts.",
    cadence: "Publication des évaluations ; cycles d'enquête ; statistiques annuelles ou pluriannuelles.",
    pilot: "Vues de référence dans le pilote ; analyse nutritionnelle par sous-groupe après examen des données.",
  },
  M2: {
    name: "Production et disponibilité alimentaire",
    kind: EVIDENCE,
    question: "Quelle quantité de nourriture est produite ou disponible, et où les conditions des cultures ou des pâturages se dégradent-elles ?",
    analysis:
      "Combiner les séries de production, de superficie et de rendement avec les bilans par produit, les calendriers culturaux, l'état des cultures et des pâturages, la biomasse et les contraintes de production signalées. Garder identifiables les estimations de récolte, les conditions observées par télédétection et les bilans annuels.",
    products: "Profil du bilan par produit ; graphiques d'évolution de la production ; bulletin cultures et pâturages ; zones à vérifier.",
    minimum:
      "Produit, unité et campagne agricole comparables pour les calculs d'offre ; masque de cultures ou de pâturages valide en saison pour le stress spatial. Le stress de la végétation ou le stress hydrique ne suffit pas à établir une perte de récolte, un rendement ou des stocks de céréales actuels.",
    cadence: "Statistiques annuelles et par saison culturale ; indicateurs environnementaux décadaires ; cycles d'enquête.",
    pilot: "D'abord la référence production et bilan alimentaire ; modélisation des rendements par culture plus tard.",
  },
  M3: {
    name: "Prix et accessibilité financière",
    kind: EVIDENCE,
    question: "Où la nourriture devient-elle plus chère, et que peuvent acheter les ménages avec les ressources disponibles ?",
    analysis:
      "Comparer des prix de marché strictement comparables, la saisonnalité, l'IPC alimentaire et la pression sur la monnaie. Calculer le coût des paniers, les termes de l'échange salaire/aliments ou bétail/aliments et l'adéquation des transferts uniquement lorsque les quantités et les ressources requises correspondent à la population, à la zone et à la période.",
    products: "Tableau des prix de marché ; veille de la pression sur les prix ; analyse du pouvoir d'achat ; revue mensuelle de l'accessibilité financière.",
    minimum:
      "Conserver la qualité du produit, le statut de détail ou de gros, la devise et le conditionnement. Des prix seuls permettent un constat de pression sur les prix ; l'accessibilité financière exige des données de ressources appariées. Présenter les estimations modélisées RTFP séparément des prix relevés.",
    cadence: "Référence mensuelle ; actualisation plus rapide seulement si les observations sources le permettent.",
    pilot: "L'un des deux parcours pilotes complets.",
  },
  M4: {
    name: "Commerce et chaînes d'approvisionnement",
    kind: EVIDENCE,
    question: "Quels approvisionnements alimentaires dépendent de sources extérieures, et où des perturbations du commerce ou de la logistique pourraient-elles compter ?",
    analysis:
      "Cartographier les origines des importations, la concentration des fournisseurs, le commerce intra-africain et la dépendance par produit. Comparer de façon transparente le commerce déclaré et le commerce miroir. Utiliser des quantités, des prix et des taux de change explicites pour les scénarios de sensibilité de la facture d'importation. N'ajouter la performance des corridors qu'en présence de données opérationnelles directes.",
    products: "Carte d'exposition aux importations ; graphique de concentration des fournisseurs ; note régionale sur l'approvisionnement et le risque d'importation ; tableau de scénarios documenté.",
    minimum:
      "Harmoniser les révisions du SH, les unités, la valorisation et les périodes de déclaration. Les flux commerciaux ne mesurent ni les stocks actuels en entrepôt ni l'état des corridors en temps réel. Les hypothèses des scénarios doivent être explicites ; des effets causaux exigent un modèle approprié et évalué.",
    cadence: "Référence annuelle ; mensuelle là où la déclaration est suffisante ; notes de politique liées aux événements.",
    pilot: "Second parcours pilote complet ; suivi des corridors et scénarios tarifaires détaillés plus tard.",
  },
  M5: {
    name: "Climat et risques agricoles",
    kind: EVIDENCE,
    question: "Comment la pluie, la chaleur, la sécheresse et les conditions hydriques agricoles affectent-elles la saison de production en cours ?",
    analysis:
      "Calculer le cumul pluviométrique, les anomalies et les indicateurs de sécheresse par rapport à une référence cohérente. Interpréter les données de végétation et de productivité de l'eau en fonction des calendriers et des masques de cultures. Indiquer les probabilités saisonnières, la date d'initialisation, l'échéance et la compétence démontrée.",
    products: "Cartes de suivi de la saison ; exposition des zones cultivées ; perspective agricole saisonnière ; diagnostics de résilience hydrique.",
    minimum:
      "Conserver la version, la fraction de pixels valides, la saison culturale et la référence. Valider la compétence des prévisions par lieu, saison et échéance. Les taux WaPOR et les flux climatiques exigent une conversion d'unités tenant compte de la période. Séparer l'aléa environnemental des résultats d'insécurité alimentaire.",
    cadence: "Suivi quotidien à décadaire ; prévisions saisonnières mensuelles ; latence propre à chaque source.",
    pilot: "Réutiliser des produits de suivi validés ; étendre les prévisions après évaluation de leur compétence.",
  },
  M6: {
    name: "Moyens d'existence et vulnérabilité",
    kind: EVIDENCE,
    question: "Quels groupes de population ont une capacité limitée à absorber les chocs du système alimentaire, et quel soutien leur parvient ?",
    analysis:
      "Décrire les chocs subis par les ménages, les stratégies d'adaptation, la pauvreté, la dépendance aux moyens d'existence, le déplacement et la couverture de la protection sociale au sein des populations représentées. Ajouter une ventilation par sexe, âge, milieu rural ou urbain et moyen d'existence lorsque l'échantillon et les autorisations le permettent.",
    products: "Profil de vulnérabilité ; carte des moyens d'existence ; analyse de l'exposition de la population ; vues de couverture de l'assistance et des lacunes de données.",
    minimum:
      "Conserver les pondérations d'enquête, l'incertitude, l'univers d'échantillonnage et les dates de terrain. Rapprocher les totaux de population et éviter les doubles comptes entre sources sur le déplacement. Les dépenses et le nombre de bénéficiaires documentent la mise en œuvre ; toute affirmation d'impact exige un dispositif d'évaluation.",
    cadence: "Cycles d'enquête ; rapports de programme ; évaluations du déplacement ; estimations démographiques annuelles.",
    pilot: "Référence nationale et agrégats pilotes choisis ; microdonnées restreintes et ciblage local plus tard.",
  },
  M7: {
    name: "Alerte précoce et perspectives",
    kind: WORKSPACE,
    question: "Qu'est-ce qui change, que pourrait-il se passer ensuite, et quels signaux justifient un examen institutionnel ?",
    analysis:
      "Présenter en couches séparées les conditions actuelles, les projections publiées des évaluations et les signaux de veille du Hub. Utiliser des seuils documentés, des références saisonnières, la persistance et l'incertitude pour alimenter une file d'examen. Étalonner les règles d'alerte sur des cas historiques et sur les coûts convenus des fausses alertes et des alertes manquées.",
    products: "Liste de veille ; chronologie des perspectives ; file de vérification des analystes ; bulletin d'alerte précoce examiné.",
    minimum:
      "Un signal doit avoir un indicateur, une référence, une emprise géographique, une date de données et un responsable de décision définis. Les étiquettes de veille du Hub ne créent pas de phase IPC ou CH. Des observations issues d'une même source amont ne comptent pas comme une corroboration indépendante.",
    cadence: "À chaque mise à jour acceptée d'un produit ; rythme d'examen des alertes convenu avec l'institution.",
    pilot: "Règles de veille simples et transparentes et perspectives publiées ; modèles prédictifs de crise plus tard.",
  },
  M8: {
    name: "Profils de pays et régionaux",
    kind: WORKSPACE,
    question: "Quel est l'état d'ensemble des données pour un pays ou une communauté économique régionale ?",
    analysis:
      "Assembler les produits existants dans une vue commune filtrable par pays, région, produit, période et population. Indiquer la date de référence de chaque indicateur. Ne construire d'agrégats régionaux qu'à partir de définitions, de dénominateurs et de périodes comparables.",
    products: "Structure de profil pour les 54 pays ; comparaisons par CER et par produit ; cartes et graphiques d'évolution ; dossiers de données téléchargeables ; matrice de couverture.",
    minimum:
      "Un profil peut exister alors que certains indicateurs manquent. Afficher séparément la disponibilité, l'actualité et la validation. Éviter de compter deux fois les pays membres de plusieurs CER ; conserver les dénominateurs officiels de population évaluée.",
    cadence: "Actualisation dès qu'un produit sous-jacent accepté change.",
    pilot: "Structure commune pour les 54 pays ; détail opérationnel approfondi dans des pilotes choisis.",
  },
  M9: {
    name: "Politiques et action",
    kind: WORKSPACE,
    question: "Quelle décision faut-il prendre, quelles options les données appuient-elles, et que se passe-t-il après l'examen ?",
    analysis:
      "Définir la décision, le public, le responsable et l'échéance ; réunir les données nécessaires ; calculer statistiques et graphiques par le code ; rédiger interprétations et options ; examiner et publier un produit versionné. Consigner la décision prise, les jalons de mise en œuvre et les données de suivi.",
    products: "Revue de l'accessibilité financière ; note régionale sur le risque d'importation ; note de politique ; note de présélection d'investissements ; registre des actions et décisions.",
    minimum:
      "Chaque affirmation chiffrée renvoie à un enregistrement de données. L'IA aide à expliquer, rédiger et traduire à partir du dossier approuvé. Des examinateurs nommés valident les avis institutionnels ; l'achèvement d'un programme se distingue d'un impact démontré sur la sécurité alimentaire.",
    cadence: "Calendrier des décisions ; notes mensuelles ou saisonnières ; examen lié aux événements.",
    pilot: "D'abord des modèles déterministes, l'examen et le suivi des actions ; rédaction assistée par l'IA une fois la traçabilité fiable.",
  },
};

/** Module text in the interface language: French from this file, English as served by the API. */
export function moduleText(
  locale: Locale,
  m: { id: string; name: string; kind: string; question: string; analysis?: string; products_text?: string; minimum?: string; cadence?: string; pilot?: string },
): ModuleText {
  const fr = locale === "fr" ? MODULES_FR[m.id] : undefined;
  return (
    fr ?? {
      name: m.name,
      kind: m.kind,
      question: m.question,
      analysis: m.analysis ?? "",
      products: m.products_text ?? "",
      minimum: m.minimum ?? "",
      cadence: m.cadence ?? "",
      pilot: m.pilot ?? "",
    }
  );
}
