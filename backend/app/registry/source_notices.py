"""Published releases the Hub knows of but does not hold as structured data: the register behind M1's source notices
and behind the check that the newest published CH cycle is the one imported.

An entry is a transcription of a public document: rounded figures as published, never observations. It never enters a
series, a map, a median or a finding. Nothing here is public until a reviewer has compared the entry with its document
and approved it on the site (app.services.notices); editing an entry changes its fingerprint, so it needs a new review.

`transcribed_from` says how far an entry was checked when it was written: "document" (figures read in the document
itself) or "secondary" (figures taken from the 2026-12-24 M1 release review, the document not yet compared).
Kinds are kept apart on the page because they measure different things:
- acute_food_insecurity: a CH/IPC cycle. `periods` are compared with the loaded analyses; once every period is
  loaded the notice retires by itself and the loaded totals are reconciled with the published, rounded ones;
- survey: a nutrition survey, never joined to the JME survey or modelled series;
- acute_malnutrition: an IPC AMN analysis: areas by phase, with its own periods and denominator, not people in need;
- outlook: a link to a third party's projection (FEWS NET), never used as official CH areas. Its data are loaded apart
  (app.adapters.fews_net).
"""

NOTICES: list[dict] = [
    {
        "id": "nga-ch-2026-11",
        "iso3": "NGA",
        "kind": "acute_food_insecurity",
        "dataset_id": "fsnwg-cadre-harmonise",
        "title": {"en": "Cadre Harmonisé, Nigeria, November 2026 cycle",
                  "fr": "Cadre Harmonisé, Nigéria, cycle de novembre 2026"},
        "publisher": "CILSS / AGRHYMET with the Nigeria Cadre Harmonisé analysis cell",
        # the exact release date is not stated in what was read; this is the date of the published file
        "document_date": "2026-10-31",
        "links": [
            {"label": {"en": "CILSS summary (PDF)", "fr": "Synthèse du CILSS (PDF)"},
             "url": "https://agrhymet.cilss.int/wp-content/uploads/2026/10/snapshop_Nigeria_nov26.pdf"},
            {"label": {"en": "State booklet with phase tables (PDF)",
                       "fr": "Livret par État avec les tableaux de phases (PDF)"},
             "url": "https://agrhymet.cilss.int/wp-content/uploads/2026/10/Booklet_CH_Nigeria_nov2026.pdf"},
        ],
        "periods": [
            {"situation": "current", "start": "2026-10-01", "end": "2026-12-31", "phase3plus": 26_800_000,
             "population_analysed": 214_200_000, "rounded_to": 100_000},
            {"situation": "projected", "start": "2027-06-01", "end": "2027-08-31", "phase3plus": 33_500_000,
             "population_analysed": 214_200_000, "rounded_to": 100_000},
        ],
        "scope": {"en": "26 states and the Federal Capital Territory. The totals include displaced people in Borno, Sokoto "
                        "and Zamfara (756,815 in October to December 2026; 891,228 projected for June to August 2027).",
                  "fr": "26 États et le Territoire de la capitale fédérale. Les totaux comprennent les personnes "
                        "déplacées de Borno, Sokoto et Zamfara (756 815 d'octobre à décembre 2026 ; 891 228 projetées "
                        "de juin à août 2027)."},
        "caveat": {"en": "Rounded figures from a summary document. The states and population groups covered differ from "
                         "earlier cycles, so this is not a year-on-year change.",
                   "fr": "Chiffres arrondis tirés d'un document de synthèse. Les États et les groupes de population "
                         "couverts diffèrent des cycles précédents : ce n'est pas une évolution annuelle."},
        "rights": "Public document of CILSS; figures cited with attribution, the document is linked and not copied.",
        "transcribed_from": "document",
    },
    {
        "id": "nga-ndhs-2024",
        "iso3": "NGA",
        "kind": "survey",
        "dataset_id": "unicef-jme-nutrition",
        "title": {"en": "Nigeria Demographic and Health Survey 2024",
                  "fr": "Enquête démographique et de santé du Nigéria 2024"},
        "publisher": "National Population Commission, Federal Ministry of Health and Social Welfare, ICF",
        "document_date": "2025-10-17",
        "links": [
            {"label": {"en": "Final report, chapter 11 (PDF)", "fr": "Rapport final, chapitre 11 (PDF)"},
             "url": "https://health.gov.ng/wp-content/uploads/2025/10/"
                    "NDHS-2024-Final-Report_Disseminated17102025.pdf#page=347"},
            {"label": {"en": "Survey summary (PDF)", "fr": "Résumé de l'enquête (PDF)"},
             "url": "https://dhsprogram.com/pubs/pdf/SR294/SR294.pdf#page=14"},
        ],
        # table 11.1 totals; intervals are the report's R-2SE and R+2SE (appendix B, table B.2)
        "survey": {"year": 2024, "fieldwork": {"start": "2023-12", "end": "2024-05"}, "interval": "+/- 2 SE",
                   "estimates": [
                       {"measure": "stunting_prevalence", "value": 39.5, "lower": 37.7, "upper": 41.4, "n": 10396},
                       {"measure": "wasting_prevalence", "value": 8.4, "lower": 7.7, "upper": 9.1, "n": 10506},
                       {"measure": "overweight_prevalence", "value": 1.4, "lower": 1.1, "upper": 1.7, "n": 10506}]},
        "scope": {"en": "Children under 5 measured in the survey households, national sample.",
                  "fr": "Enfants de moins de 5 ans mesurés dans les ménages de l'enquête, échantillon national."},
        "caveat": {"en": "The survey report's own estimates. JME re-analyses surveys to one standard, so its figure for "
                         "the same survey can differ; the two are never joined in one trend, nor with the modelled "
                         "series.",
                   "fr": "Estimations du rapport d'enquête. Le JME réanalyse les enquêtes selon une même norme : son "
                         "chiffre pour la même enquête peut différer. Les deux ne sont jamais réunis dans une même "
                         "tendance, ni avec la série modélisée."},
        "rights": "Public report; figures cited with attribution.",
        "transcribed_from": "document",
    },
    {
        "id": "nga-ipc-amn-2026-10",
        "iso3": "NGA",
        "kind": "acute_malnutrition",
        "dataset_id": None,
        "title": {"en": "IPC acute malnutrition analysis, northern Nigeria, October 2026 to September 2027",
                  "fr": "Analyse IPC de la malnutrition aiguë, nord du Nigéria, octobre 2026 à septembre 2027"},
        "publisher": "IPC Nigeria Technical Working Group",
        "document_date": None,
        "links": [{"label": {"en": "IPC report (PDF)", "fr": "Rapport IPC (PDF)"},
                   "url": "https://www.ipcinfo.org/fileadmin/user_upload/ipcinfo/docs/"
                          "IPC_Nigeria_Acute_Malnutrition_Oct2026_Sep2027_Report.pdf"}],
        "areas": {"start": "2026-10-01", "end": "2026-12-31", "unit": "LGA", "analysed": 193, "serious_or_worse": 43},
        "scope": {"en": "Local government areas analysed in northern Nigeria, not the whole country.",
                  "fr": "Zones de gouvernement local analysées dans le nord du Nigéria, et non tout le pays."},
        "caveat": {"en": "This classifies areas by acute malnutrition in children. It is a different scale from CH food "
                         "insecurity, with its own periods and denominator, and does not count children who need "
                         "treatment.",
                   "fr": "Classement des zones selon la malnutrition aiguë des enfants. L'échelle diffère de celle de "
                         "l'insécurité alimentaire du CH, avec ses propres périodes et son propre dénominateur ; elle "
                         "ne compte pas les enfants à traiter."},
        "rights": "Public document of the IPC; figures cited with attribution.",
        "transcribed_from": "secondary",
    },
    {
        "id": "nga-fewsnet-2026-11",
        "iso3": "NGA",
        "kind": "outlook",
        "dataset_id": None,
        "title": {"en": "FEWS NET acute food insecurity outlook, Nigeria",
                  "fr": "Perspectives FEWS NET de l'insécurité alimentaire aiguë, Nigéria"},
        "publisher": "FEWS NET",
        "document_date": None,
        "links": [
            {"label": {"en": "November 2026 to May 2027", "fr": "Novembre 2026 à mai 2027"},
             "url": "https://fews.net/nigeria-acute-food-insecurity-classification-november-2026-may-2027"},
            {"label": {"en": "September 2026 to January 2027", "fr": "Septembre 2026 à janvier 2027"},
             "url": "https://fews.net/nigeria-acute-food-insecurity-classification-september-2026-january-2027"}],
        "scope": {"en": "Links to FEWS NET's own pages. M1 shows its maps and population ranges in a section "
                        "of their own.",
                  "fr": "Liens vers les pages de FEWS NET. M1 présente ses cartes et ses fourchettes de "
                        "population dans une section distincte."},
        "caveat": {"en": "FEWS NET's analysis is IPC-compatible but is not the Cadre Harmonisé consensus, and its map "
                         "areas are not official CH boundaries.",
                   "fr": "L'analyse de FEWS NET est compatible avec l'IPC mais n'est pas le consensus du Cadre "
                         "Harmonisé, et ses zones ne sont pas des limites officielles du CH."},
        "rights": "Linked only.",
        "transcribed_from": "document",
    },
]
