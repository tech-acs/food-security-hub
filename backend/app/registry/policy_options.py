"""Ready-made answers for the framing of an M1 policy brief. They are a help for writing, not a limit: the author may
always write their own. A question is offered only where M1 holds the evidence it needs for the country (`needs`), and
only questions the brief can answer are listed: M1 measures the national situation, not its causes, the effect of a
programme, or which district comes first. No option states a figure or a fact about a country. English and French."""

ACUTE, NUTRITION, DIETS, CHRONIC, SITUATION, MONITORING = (
    "acute_response", "nutrition", "healthy_diets", "chronic", "situation", "monitoring")
NOW, PREPARE, PLAN, BACK = "operational", "preparedness", "planning", "retrospective"

# What a question can need. The service `policy_brief.evidence_held` decides which of these a country has.
EVIDENCE = {
    "acute": {"en": "a Cadre Harmonisé / IPC analysis", "fr": "une analyse Cadre Harmonisé / IPC"},
    "acute_recent": {"en": "a recent Cadre Harmonisé / IPC analysis", "fr": "une analyse Cadre Harmonisé / IPC récente"},
    "acute_missing": {"en": "no Cadre Harmonisé / IPC analysis in M1", "fr": "aucune analyse Cadre Harmonisé / IPC dans M1"},
    "projection": {"en": "a projection that has not ended", "fr": "une projection non échue"},
    "trend": {"en": "two comparable acute analyses", "fr": "deux analyses aiguës comparables"},
    "child_survey": {"en": "a child nutrition survey", "fr": "une enquête sur la nutrition de l'enfant"},
    "stunting": {"en": "child stunting", "fr": "le retard de croissance"},
    "stunting_change": {"en": "an earlier stunting figure of the same series", "fr": "un chiffre antérieur du retard de croissance, de la même série"},
    "wasting": {"en": "child wasting", "fr": "l'émaciation"},
    "overweight": {"en": "child overweight", "fr": "le surpoids de l'enfant"},
    "undernourishment": {"en": "undernourishment", "fr": "la sous-alimentation"},
    "undernourishment_change": {"en": "an earlier undernourishment figure", "fr": "un chiffre antérieur de la sous-alimentation"},
    "fies": {"en": "experienced food insecurity (FIES)", "fr": "l'insécurité alimentaire vécue (FIES)"},
    "diet_cost": {"en": "the cost of a healthy diet", "fr": "le coût d'une alimentation saine"},
    "unaffordable": {"en": "the share unable to afford a healthy diet", "fr": "la part ne pouvant se permettre une alimentation saine"},
    "unaffordable_change": {"en": "an earlier share unable to afford a healthy diet", "fr": "une part antérieure ne pouvant se permettre une alimentation saine"},
}


def _q(id_, domain, editions, needs, en, fr):
    return {"id": id_, "domains": [domain], "editions": list(editions), "needs": list(needs), "label": {"en": en, "fr": fr}}


QUESTIONS = [
    # acute food insecurity response
    _q("acute_start", ACUTE, (NOW,), ("acute_recent",),
       "Is the acute situation serious enough to start or extend a food assistance response now?",
       "La situation aiguë est-elle assez grave pour lancer ou prolonger dès maintenant une assistance alimentaire ?"),
    _q("acute_size", ACUTE, (NOW, PLAN), ("acute_recent",),
       "How many people should the response plan cover, and who should lead it?",
       "Combien de personnes le plan de réponse doit-il couvrir, et qui doit le conduire ?"),
    _q("acute_severe", ACUTE, (NOW,), ("acute_recent",),
       "Should the response give priority to people in Phase 4 or above?",
       "La réponse doit-elle donner la priorité aux personnes en phase 4 ou plus ?"),
    _q("acute_adjust", ACUTE, (NOW, PLAN), ("acute_recent", "trend"),
       "Should the response plan be adjusted to the change since the previous comparable analysis?",
       "Faut-il adapter le plan de réponse à l'évolution depuis la précédente analyse comparable ?"),
    _q("acute_projection", ACUTE, (PREPARE, PLAN), ("projection",),
       "What should be in place for the projected period, and for how many people?",
       "Que faut-il mettre en place pour la période projetée, et pour combien de personnes ?"),
    _q("acute_reserves", ACUTE, (PREPARE,), ("acute_recent",),
       "Should food reserves and response funds be prepared for the next lean season?",
       "Faut-il préparer des réserves alimentaires et des fonds de réponse pour la prochaine soudure ?"),
    _q("acute_lessons", ACUTE, (BACK,), ("acute",),
       "What did the latest acute analysis show, and what should change in the next response?",
       "Qu'a montré la dernière analyse aiguë, et que faut-il changer dans la prochaine réponse ?"),
    _q("acute_change", ACUTE, (BACK,), ("trend",),
       "How did acute food insecurity change between the last two comparable analyses, and what should the next plan take from it?",
       "Comment l'insécurité alimentaire aiguë a-t-elle évolué entre les deux dernières analyses comparables, et qu'en retenir pour le prochain plan ?"),
    # child nutrition
    _q("wasting_scale", NUTRITION, (NOW,), ("wasting",),
       "Should the prevention and treatment of child wasting be scaled up now?",
       "Faut-il étendre dès maintenant la prévention et le traitement de l'émaciation chez l'enfant ?"),
    _q("stunting_priority", NUTRITION, (NOW, PLAN), ("stunting",),
       "Should reducing child stunting be a priority of the next nutrition plan?",
       "La réduction du retard de croissance doit-elle être une priorité du prochain plan de nutrition ?"),
    _q("double_burden", NUTRITION, (NOW, PLAN), ("overweight", "stunting"),
       "Should the nutrition plan address child overweight as well as undernutrition?",
       "Le plan de nutrition doit-il traiter le surpoids de l'enfant en plus de la sous-nutrition ?"),
    _q("wasting_projection", NUTRITION, (PREPARE,), ("wasting", "projection"),
       "Should nutrition services be strengthened for the period covered by the acute projection?",
       "Faut-il renforcer les services de nutrition pour la période couverte par la projection aiguë ?"),
    _q("wasting_prepare", NUTRITION, (PREPARE,), ("wasting",),
       "Should the treatment of child wasting be part of the preparedness plan for the next lean season?",
       "Le traitement de l'émaciation doit-il faire partie du plan de préparation à la prochaine soudure ?"),
    _q("stunting_target", NUTRITION, (PLAN, BACK), ("stunting_change",),
       "How has child stunting changed, and should the national target be kept or revised?",
       "Comment le retard de croissance a-t-il évolué, et faut-il maintenir ou réviser l'objectif national ?"),
    # access to healthy diets
    _q("diet_objective", DIETS, (NOW, PLAN), ("unaffordable",),
       "Should access to an affordable healthy diet become an objective of food and social policy?",
       "L'accès à une alimentation saine et abordable doit-il devenir un objectif des politiques alimentaires et sociales ?"),
    _q("diet_transfers", DIETS, (NOW, PLAN), ("diet_cost",),
       "Should social transfers be reviewed against the cost of a healthy diet?",
       "Faut-il réexaminer les transferts sociaux au regard du coût d'une alimentation saine ?"),
    _q("diet_agriculture", DIETS, (PLAN,), ("unaffordable",),
       "Should the next agriculture and food plan give more weight to nutritious foods?",
       "Le prochain plan agricole et alimentaire doit-il accorder plus de poids aux aliments nutritifs ?"),
    _q("diet_shock", DIETS, (PREPARE,), ("unaffordable",),
       "Should safeguards for access to healthy diets be prepared for a possible food price shock?",
       "Faut-il préparer des mesures protégeant l'accès à une alimentation saine en cas de choc sur les prix ?"),
    _q("diet_change", DIETS, (BACK,), ("unaffordable_change",),
       "How has the share of people unable to afford a healthy diet changed, and should policy change with it?",
       "Comment a évolué la part de la population ne pouvant se permettre une alimentation saine, et faut-il adapter les politiques ?"),
    # long-term food insecurity
    _q("chronic_plan", CHRONIC, (NOW, PLAN), ("undernourishment", "fies"),
       "Should long-term food insecurity be addressed in the development plan, and not only by emergency response?",
       "Faut-il traiter l'insécurité alimentaire de long terme dans le plan de développement, et pas seulement par l'urgence ?"),
    _q("chronic_commitment", CHRONIC, (NOW,), ("undernourishment",),
       "Is a stronger national commitment to ending hunger needed?",
       "Faut-il un engagement national plus fort pour éliminer la faim ?"),
    _q("chronic_nets", CHRONIC, (PREPARE, PLAN), ("fies",),
       "Should a permanent safety net be set up for people facing long-term food insecurity?",
       "Faut-il mettre en place un filet de sécurité permanent pour les personnes en insécurité alimentaire de long terme ?"),
    _q("chronic_target", CHRONIC, (PLAN, BACK), ("undernourishment_change",),
       "How has undernourishment changed, and should the national hunger target be kept or revised?",
       "Comment la sous-alimentation a-t-elle évolué, et faut-il maintenir ou réviser l'objectif national contre la faim ?"),
    # overall situation
    _q("situation_year", SITUATION, (NOW,), ("acute_recent", "stunting"),
       "What does the food security and nutrition situation require from government this year?",
       "Qu'exige la situation alimentaire et nutritionnelle de la part du gouvernement cette année ?"),
    _q("situation_policy", SITUATION, (NOW, PLAN), ("stunting", "undernourishment"),
       "Do the long-term nutrition and hunger figures call for a change in national policy?",
       "Les chiffres de long terme sur la nutrition et la faim appellent-ils un changement de politique nationale ?"),
    _q("situation_joint", SITUATION, (NOW, PLAN), ("acute", "stunting", "unaffordable"),
       "Should acute needs, child nutrition and access to healthy diets be handled in one national plan?",
       "Faut-il traiter les besoins aigus, la nutrition de l'enfant et l'accès à une alimentation saine dans un seul plan national ?"),
    _q("situation_prepare", SITUATION, (PREPARE,), ("projection", "stunting"),
       "What should be prepared for the projected period, for food assistance and for child nutrition?",
       "Que faut-il préparer pour la période projetée, en matière d'assistance alimentaire et de nutrition de l'enfant ?"),
    _q("situation_update", SITUATION, (PREPARE,), ("stunting", "undernourishment"),
       "Should the preparedness plan be updated with the latest food security and nutrition figures?",
       "Faut-il mettre à jour le plan de préparation avec les derniers chiffres sur la sécurité alimentaire et la nutrition ?"),
    _q("situation_back", SITUATION, (BACK,), ("undernourishment_change", "stunting_change"),
       "How have hunger and child stunting changed, and what should current policy take from it?",
       "Comment la faim et le retard de croissance ont-ils évolué, et qu'en retenir pour la politique actuelle ?"),
    # monitoring and data
    _q("data_enough", MONITORING, (NOW, PLAN), ("child_survey",),
       "Is the evidence recent enough to decide on, or should new data be collected first?",
       "Les données sont-elles assez récentes pour décider, ou faut-il d'abord en collecter de nouvelles ?"),
    _q("data_join", MONITORING, (NOW, PREPARE, PLAN), ("acute_missing",),
       "Should the country organise a Cadre Harmonisé or IPC analysis?",
       "Le pays doit-il organiser une analyse Cadre Harmonisé ou IPC ?"),
    _q("data_areas", MONITORING, (NOW, PREPARE), ("acute",),
       "Should the next acute analysis cover the same areas, so that its results can be compared?",
       "La prochaine analyse aiguë doit-elle couvrir les mêmes zones, afin que ses résultats soient comparables ?"),
    _q("data_first", MONITORING, (PREPARE,), ("child_survey",),
       "Should the nutrition figures be updated before the next season is planned?",
       "Faut-il actualiser les chiffres de nutrition avant de planifier la prochaine saison ?"),
    _q("data_survey", MONITORING, (PLAN,), ("child_survey",),
       "Should a new national child nutrition survey be funded?",
       "Faut-il financer une nouvelle enquête nationale sur la nutrition de l'enfant ?"),
    _q("data_calendar", MONITORING, (BACK,), ("child_survey",),
       "How old are the figures on record, and should the calendar of surveys and analyses change?",
       "De quand datent les chiffres disponibles, et faut-il modifier le calendrier des enquêtes et analyses ?"),
]


def _o(id_, domains, en, fr):
    """An option of a free-text field; `domains` None means every subject."""
    return {"id": id_, "domains": list(domains) if domains else None, "label": {"en": en, "fr": fr}}


OWNERS = [
    _o("agriculture", (ACUTE, DIETS, CHRONIC, SITUATION), "Ministry responsible for agriculture and food security", "Ministère chargé de l'agriculture et de la sécurité alimentaire"),
    _o("health", (NUTRITION, SITUATION), "Ministry responsible for health and nutrition", "Ministère chargé de la santé et de la nutrition"),
    _o("disaster", (ACUTE,), "National disaster or emergency management agency", "Agence nationale de gestion des catastrophes ou des urgences"),
    _o("early_warning", (ACUTE, MONITORING), "National early warning system or food security commission", "Système national d'alerte précoce ou commissariat à la sécurité alimentaire"),
    _o("council", (NUTRITION, DIETS, CHRONIC, SITUATION), "National food and nutrition council", "Conseil national de l'alimentation et de la nutrition"),
    _o("social", (ACUTE, NUTRITION, DIETS, CHRONIC), "Ministry responsible for social protection", "Ministère chargé de la protection sociale"),
    _o("trade", (DIETS,), "Ministry responsible for trade", "Ministère chargé du commerce"),
    _o("finance", None, "Ministry responsible for finance and planning", "Ministère chargé des finances et de la planification"),
    _o("statistics", (MONITORING,), "National statistics office", "Institut national de la statistique"),
    _o("working_group", (MONITORING,), "National Cadre Harmonisé / IPC technical working group", "Groupe de travail technique national Cadre Harmonisé / IPC"),
    _o("pm", (ACUTE, SITUATION, CHRONIC), "Office of the Prime Minister or the Presidency", "Primature ou présidence"),
]
PURPOSES = [
    _o("response", (ACUTE, SITUATION), "Agree the response plan, its size and its lead institution", "Arrêter le plan de réponse, son ampleur et l'institution qui le conduit"),
    _o("funds", (ACUTE, NUTRITION), "Release or request funds for the response", "Débloquer ou demander des fonds pour la réponse"),
    _o("prepare", (ACUTE, NUTRITION, DIETS, SITUATION), "Have staff, stocks and funds ready before they are needed", "Disposer du personnel, des stocks et des fonds avant qu'ils ne soient nécessaires"),
    _o("nutrition_plan", (NUTRITION,), "Set the priorities of the national nutrition plan", "Fixer les priorités du plan national de nutrition"),
    _o("diet_policy", (DIETS,), "Bring agriculture, trade and social policy behind access to healthy diets", "Faire converger les politiques agricoles, commerciales et sociales vers l'accès à une alimentation saine"),
    _o("transfers", (DIETS, CHRONIC), "Decide whether social transfers should be extended or adjusted", "Décider s'il faut étendre ou adapter les transferts sociaux"),
    _o("development", (CHRONIC, SITUATION), "Include food security objectives in the national development plan", "Inscrire des objectifs de sécurité alimentaire dans le plan national de développement"),
    _o("target", (NUTRITION, CHRONIC), "Keep or revise the national target", "Maintenir ou réviser l'objectif national"),
    _o("calendar", (MONITORING,), "Agree the calendar and coverage of the next analyses and surveys", "Arrêter le calendrier et la couverture des prochaines analyses et enquêtes"),
    _o("data_funds", (MONITORING,), "Secure funding for data collection", "Assurer le financement de la collecte de données"),
    _o("budget", None, "Set priorities for the next budget", "Fixer les priorités du prochain budget"),
    _o("coordinate", None, "Agree a common position between government and its partners", "Arrêter une position commune entre le gouvernement et ses partenaires"),
]
WHY_NOW = [
    _o("new_analysis", (ACUTE, SITUATION, MONITORING), "A new Cadre Harmonisé or IPC analysis has been released.", "Une nouvelle analyse Cadre Harmonisé ou IPC a été publiée."),
    _o("season", (ACUTE, NUTRITION, SITUATION), "Decisions are needed before the next lean season.", "Des décisions sont nécessaires avant la prochaine soudure."),
    _o("plan_due", (ACUTE, SITUATION), "The national response plan is being prepared or revised.", "Le plan national de réponse est en cours d'élaboration ou de révision."),
    _o("nutrition_due", (NUTRITION, DIETS), "The national nutrition plan is being prepared or revised.", "Le plan national de nutrition est en cours d'élaboration ou de révision."),
    _o("development_due", (NUTRITION, DIETS, CHRONIC, SITUATION), "The national development plan is being prepared or reviewed.", "Le plan national de développement est en cours d'élaboration ou d'examen."),
    _o("survey_due", (NUTRITION, MONITORING), "The next survey or analysis is being planned.", "La prochaine enquête ou analyse est en cours de planification."),
    _o("budget_due", None, "The next national budget is being prepared.", "Le prochain budget national est en cours de préparation."),
    _o("requested", None, "The government has asked for advice on this question.", "Le gouvernement a demandé un avis sur cette question."),
    _o("meeting", None, "A ministerial or regional meeting will take up this question.", "Une réunion ministérielle ou régionale examinera cette question."),
]
STAKES = [
    _o("late", (ACUTE, SITUATION), "If the response comes late, households could be forced to sell what they live from or to eat less.", "Si la réponse tarde, des ménages pourraient devoir vendre leurs moyens d'existence ou réduire leur alimentation."),
    _o("coverage", (ACUTE,), "If the plan is too small, people who need assistance could be left out.", "Si le plan est trop limité, des personnes ayant besoin d'assistance pourraient en être exclues."),
    _o("children", (NUTRITION, SITUATION), "Without action, children could suffer lasting harm to their growth and health.", "Sans action, la croissance et la santé d'enfants pourraient être durablement compromises."),
    _o("health_costs", (NUTRITION, DIETS), "Poor diets could raise health costs and hold back learning and work.", "Une mauvaise alimentation pourrait accroître les dépenses de santé et freiner l'apprentissage et le travail."),
    _o("inequality", (DIETS, CHRONIC), "Without support, the poorest households could fall further behind.", "Sans soutien, les ménages les plus pauvres pourraient être encore plus distancés."),
    _o("emergency", (CHRONIC,), "If long-term needs are not addressed, emergency assistance could be needed again and again.", "Si les besoins de long terme ne sont pas traités, l'aide d'urgence pourrait devoir être sans cesse renouvelée."),
    _o("blind", (MONITORING,), "Without recent data, funds could go where they are needed least.", "Sans données récentes, les fonds pourraient aller là où les besoins sont les moindres."),
    _o("comparison", (MONITORING,), "Without comparable analyses, it could stay unknown whether the situation improves or worsens.", "Sans analyses comparables, on pourrait ignorer si la situation s'améliore ou se dégrade."),
    _o("delay", None, "Delay could cost more than acting now.", "Attendre pourrait coûter plus cher qu'agir maintenant."),
]
READERS = [
    _o("parliament", None, "Members of parliament and its committees", "Parlementaires et commissions parlementaires"),
    _o("regions", None, "Regional and local authorities", "Autorités régionales et locales"),
    _o("un", None, "United Nations agencies and the humanitarian country team", "Agences des Nations Unies et équipe humanitaire de pays"),
    _o("donors", None, "Development partners and donors", "Partenaires de développement et donateurs"),
    _o("rec", None, "Regional economic communities and the African Union", "Communautés économiques régionales et Union africaine"),
    _o("civil", None, "Civil society and producer organisations", "Société civile et organisations de producteurs"),
    _o("technical", None, "Technical staff of ministries and statistics offices", "Personnel technique des ministères et des instituts de statistique"),
    _o("research", None, "Researchers and the media", "Chercheurs et médias"),
]
# {country} and {subject} are filled in by the page. Without a title, the brief is named after country, subject and month.
TITLES = [
    _o("priorities", None, "{country}: {subject}, priorities for action", "{country} : {subject}, priorités d'action"),
    _o("decisions", None, "{country}: {subject}, decisions needed", "{country} : {subject}, décisions à prendre"),
    _o("options", None, "{country}: {subject}, evidence and options", "{country} : {subject}, données et options"),
]
WAIVERS = [
    _o("none", None, "No figure has been published for this country", "Aucun chiffre n'a été publié pour ce pays"),
    _o("old", None, "The latest figure is too old for this decision", "Le dernier chiffre est trop ancien pour cette décision"),
    _o("scope", None, "This decision does not depend on this evidence", "Cette décision ne dépend pas de ces données"),
    _o("coverage", None, "The figure covers only part of the country", "Le chiffre ne couvre qu'une partie du pays"),
    _o("other", None, "The government uses its own more recent figure, which the brief will name", "Le gouvernement utilise son propre chiffre plus récent, que la note citera"),
]

OPTIONS = {"question": QUESTIONS, "owner": OWNERS, "purpose": PURPOSES, "why_now": WHY_NOW, "stakes": STAKES,
           "persona": READERS, "title": TITLES, "waiver": WAIVERS}
