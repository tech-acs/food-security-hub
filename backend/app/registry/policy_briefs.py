"""The contract of an M1 policy brief: decision domains with their evidence plans, audience editions, time horizons and
the reviewer's checklist. Text shown to people carries English and French. The checklist is copied into each brief when
it is framed, so a later change here never rewords a question someone has already answered."""
import hashlib
import json

CONTRACT_VERSION = "m1-policy-brief/1.0.0"
CHECKLIST_VERSION = "m1-checklist/1.0.0"

REQUIRED, STRONG, OPTIONAL, EXCLUDED = "required", "strongly_recommended", "optional", "excluded"
TIERS = (REQUIRED, STRONG, OPTIONAL, EXCLUDED)  # in falling order of weight

PRODUCTS = {
    "acute_fi_situation": {"en": "Acute food insecurity (Cadre Harmonisé / IPC)", "fr": "Insécurité alimentaire aiguë (Cadre Harmonisé / IPC)"},
    "assessment_timeline": {"en": "Assessment timeline and comparability", "fr": "Chronologie et comparabilité des analyses"},
    "nutrition_diet_profile": {"en": "Nutrition, food access and diet cost", "fr": "Nutrition, accès à l'alimentation et coût de l'alimentation"},
    "source_comparison": {"en": "Measures side by side", "fr": "Mesures côte à côte"},
}


def _plan(acute, timeline, nutrition, comparison):
    return dict(zip(PRODUCTS, (acute, timeline, nutrition, comparison)))


DOMAINS = {
    "acute_response": {
        "en": "Acute food insecurity response", "fr": "Réponse à l'insécurité alimentaire aiguë",
        "example": {"en": "Which response should be put in place before the next lean season, and who should lead it?",
                    "fr": "Quelle réponse mettre en place avant la prochaine soudure, et qui doit la conduire ?"},
        "plan": _plan(REQUIRED, STRONG, STRONG, OPTIONAL)},
    "nutrition": {
        "en": "Child nutrition", "fr": "Nutrition de l'enfant",
        "example": {"en": "Where should nutrition programmes be strengthened over the next budget period?",
                    "fr": "Où renforcer les programmes de nutrition au cours du prochain exercice budgétaire ?"},
        "plan": _plan(STRONG, OPTIONAL, REQUIRED, OPTIONAL)},
    "healthy_diets": {
        "en": "Access to healthy diets", "fr": "Accès à une alimentation saine",
        "example": {"en": "What should be done so that more people can afford a healthy diet?",
                    "fr": "Que faire pour que davantage de personnes aient les moyens d'une alimentation saine ?"},
        "plan": _plan(OPTIONAL, OPTIONAL, REQUIRED, STRONG)},
    "situation": {
        "en": "Overall food security situation", "fr": "Situation générale de la sécurité alimentaire",
        "example": {"en": "What does the food security and nutrition situation require from government this year?",
                    "fr": "Qu'exige la situation alimentaire et nutritionnelle de la part du gouvernement cette année ?"},
        "plan": _plan(REQUIRED, STRONG, REQUIRED, OPTIONAL)},
}

LAYERS = {
    "L1": {"en": "One-page note for ministers and heads of institution", "fr": "Note d'une page pour ministres et chefs d'institution"},
    "L2": {"en": "Summary for senior officials", "fr": "Synthèse pour hauts responsables"},
    "L3": {"en": "Full technical brief", "fr": "Note technique complète"},
    "L4": {"en": "Public edition", "fr": "Édition grand public"},
}
EDITIONS = {"operational": {"en": "For a decision now", "fr": "Pour une décision immédiate"},
            "retrospective": {"en": "Looking back at a past period", "fr": "Retour sur une période passée"}}
HORIZONS = {"immediate": {"en": "Immediate (0-3 months)", "fr": "Immédiat (0-3 mois)"},
            "short": {"en": "Short term (3-12 months)", "fr": "Court terme (3-12 mois)"},
            "medium": {"en": "Medium term (1-3 years)", "fr": "Moyen terme (1-3 ans)"}}


def _item(id_, en, fr, *, na=False, source=False, sections=()):
    return {"id": id_, "label": {"en": en, "fr": fr}, "allow_na": na, "needs_source": source, "sections": list(sections)}


CHECKLIST = [
    _item("question", "The brief answers the decision question for the named owner.",
          "La note répond à la question de décision pour le responsable désigné.", sections=("decision", "summary")),
    _item("official", "The Cadre Harmonisé / IPC figures agree with the officially released results. Say what was checked, from which source and when.",
          "Les chiffres du Cadre Harmonisé / IPC concordent avec les résultats officiels. Précisez ce qui a été vérifié, à partir de quelle source et quand.",
          na=True, source=True, sections=("findings",)),
    _item("validity", "Reference periods are stated; an ended period or a projection is not presented as today's situation.",
          "Les périodes de référence sont indiquées ; une période terminée ou une projection n'est pas présentée comme la situation actuelle.",
          sections=("summary", "findings")),
    _item("coverage", "Shares refer to the population analysed; partial coverage is not presented as a national figure.",
          "Les parts se rapportent à la population analysée ; une couverture partielle n'est pas présentée comme un chiffre national.",
          na=True, sections=("summary", "findings")),
    _item("comparability", "Changes over time are stated only between comparable analyses or series.",
          "Les évolutions ne sont énoncées qu'entre analyses ou séries comparables.", na=True, sections=("findings", "changes")),
    _item("phases", "Households in Phase 5 (Catastrophe) and areas classified in Famine are not confused.",
          "Les ménages en phase 5 (Catastrophe) et les zones classées en famine ne sont pas confondus.", na=True,
          sections=("findings", "implications")),
    _item("measures", "Survey, modelled, chronic and acute measures are kept apart, never added or averaged.",
          "Les mesures d'enquête, modélisées, chroniques et aiguës restent distinctes, jamais additionnées ni moyennées.",
          sections=("findings", "assumptions")),
    _item("gaps", "The gaps and limits that matter for this decision are stated.",
          "Les lacunes et limites qui comptent pour cette décision sont indiquées.", sections=("gaps",)),
    _item("implications", "The implications follow from the findings and claim no cause the evidence does not show.",
          "Les implications découlent des constats et n'affirment aucune cause que les données ne montrent pas.",
          sections=("implications",)),
    _item("recommendations", "Each recommendation can be carried out by the named actor within the stated horizon.",
          "Chaque recommandation peut être mise en œuvre par l'acteur désigné dans le délai indiqué.", sections=("recommendations",)),
    _item("waivers", "Every waiver of required evidence is justified.",
          "Toute dérogation à une donnée requise est justifiée.", na=True, sections=("decision",)),
    _item("neutrality", "The wording is neutral towards the member State and fit for release.",
          "La formulation est neutre envers l'État membre et peut être diffusée.", sections=("summary", "implications", "recommendations")),
]


def fingerprint(items: list[dict]) -> str:
    return hashlib.sha256(json.dumps(items, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:40]


def meta() -> dict:
    named = lambda d: [{"id": k, "label": {"en": v["en"], "fr": v["fr"]}} for k, v in d.items()]  # noqa: E731
    return {"contract_version": CONTRACT_VERSION, "products": named(PRODUCTS), "layers": named(LAYERS),
            "editions": named(EDITIONS), "horizons": named(HORIZONS), "tiers": list(TIERS),
            "domains": [{"id": k, "label": {"en": v["en"], "fr": v["fr"]}, "example": v["example"], "plan": v["plan"]}
                        for k, v in DOMAINS.items()]}
