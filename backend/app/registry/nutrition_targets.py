"""The 2030 nutrition and hunger targets the Hub reads series against: the one definition used by the indicator
dictionary, the M1 overview (`sdg_targets`) and, through it, the web page's SDG section. Change it here only.

WHO's 2030 global nutrition targets (78th World Health Assembly, 2025; 2012 baseline) set stunting as a *number* of
children: 40% fewer than in 2012. SDG indicator 2.2.1 itself is the *prevalence* of stunting, which has no separate
numeric 2030 target here and is shown beside the count. "Below 5%" is strict: 5.0% does not meet it. Anaemia in women (50%
less than in 2012) and low birthweight (30% less) are read on the prevalence, as the WHO/UNICEF paper on extending the
targets states; exclusive breastfeeding is to reach at least 60%.

Kampala CAADP targets (African Union, 2026-2035): zero hunger; stunting, wasting and overweight each 25% lower; 60% of the
population able to afford a healthy diet. The African Union states no baseline year. ECA's reading, decided on 2027-01-02:
baseline 2025, end year 2035. A reduction is read only against a value of 2025 itself, never of a year near it.
"""
VERSION = "who-gnt-2030/1.1.0"
TARGET_YEAR = 2030
SOURCE = "WHO global nutrition targets 2030 (World Health Assembly, 2025)"
SOURCE_URL = "https://www.who.int/publications/i/item/B09485"
STUNTING_REDUCTION_PCT = 40
STUNTING_BASELINE_YEAR = 2012

TARGETS = [
    # kind "absolute": reach `value`; "relative": reach `value` x the baseline-year value.
    # cmp "lt": strictly below the target; "le": at or below it.
    {"measure": "undernourishment_prevalence", "sdg": "2.1.1", "kind": "absolute", "value": 2.5,
     "baselineYear": 2015, "cmp": "lt"},
    {"measure": "stunted_children_modelled", "sdg": "2.2.1", "kind": "relative",
     "value": round(1 - STUNTING_REDUCTION_PCT / 100, 2), "baselineYear": STUNTING_BASELINE_YEAR, "unit": "number",
     "cmp": "le", "prevalence_measure": "stunting_prevalence_modelled"},
    {"measure": "wasting_prevalence", "sdg": "2.2.2", "kind": "absolute", "value": 5, "baselineYear": 2012,
     "cmp": "lt", "survey": True},
    {"measure": "overweight_prevalence_modelled", "sdg": "2.2.2", "kind": "absolute", "value": 5,
     "baselineYear": 2012, "cmp": "lt"},
    # sdg None: a WHO target that is not an SDG indicator. cmp "ge": at least the target (a higher value is better).
    {"measure": "anaemia_women_prevalence", "sdg": "2.2.3", "kind": "relative", "value": 0.5, "baselineYear": 2012,
     "cmp": "le"},
    {"measure": "low_birthweight_prevalence", "sdg": None, "kind": "relative", "value": 0.7, "baselineYear": 2012,
     "cmp": "le"},
    {"measure": "exclusive_breastfeeding_rate", "sdg": None, "kind": "absolute", "value": 60, "baselineYear": 2012,
     "cmp": "ge", "survey": True},
]

KAMPALA_VERSION = "kampala-caadp-2035/1.0.0"
KAMPALA_YEAR, KAMPALA_BASELINE_YEAR, KAMPALA_REDUCTION_PCT = 2035, 2025, 25
KAMPALA_SOURCE = "Kampala CAADP Declaration and CAADP Strategy and Action Plan 2026-2035 (African Union, 2025)"
KAMPALA_SOURCE_URL = "https://au.int/en/documents/20241230/caadp-strategy-and-action-plan-2026-2035"
_K = {"baselineYear": KAMPALA_BASELINE_YEAR, "targetYear": KAMPALA_YEAR, "exactBaseline": True}
_LESS = round(1 - KAMPALA_REDUCTION_PCT / 100, 2)
KAMPALA_TARGETS = [
    {"measure": "undernourishment_prevalence", "kind": "absolute", "value": 2.5, "cmp": "lt", **_K},
    {"measure": "stunting_prevalence_modelled", "kind": "relative", "value": _LESS, "cmp": "le", **_K},
    {"measure": "wasting_prevalence", "kind": "relative", "value": _LESS, "cmp": "le", "survey": True, **_K},
    {"measure": "overweight_prevalence_modelled", "kind": "relative", "value": _LESS, "cmp": "le", **_K},
    # 60% able to afford a healthy diet, read on the published share that is not
    {"measure": "healthy_diet_unaffordable_pct", "kind": "absolute", "value": 40, "cmp": "le", **_K},
]


def out() -> dict:
    return {"version": VERSION, "target_year": TARGET_YEAR, "source": SOURCE, "source_url": SOURCE_URL,
            "targets": TARGETS}


def kampala_out() -> dict:
    return {"version": KAMPALA_VERSION, "target_year": KAMPALA_YEAR, "baseline_year": KAMPALA_BASELINE_YEAR,
            "baseline_basis": "eca_reading", "source": KAMPALA_SOURCE, "source_url": KAMPALA_SOURCE_URL,
            "targets": KAMPALA_TARGETS}
