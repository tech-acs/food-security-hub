"""The 2030 nutrition and hunger targets the Hub reads series against: the one definition used by the indicator
dictionary, the M1 overview (`sdg_targets`) and, through it, the web page's SDG section. Change it here only.

WHO's 2030 global nutrition targets (78th World Health Assembly, 2025; 2012 baseline) set stunting as a *number* of
children: 40% fewer than in 2012. SDG indicator 2.2.1 itself is the *prevalence* of stunting, which has no separate
numeric 2030 target here and is shown beside the count. "Below 5%" is strict: 5.0% does not meet it.
"""
VERSION = "who-gnt-2030/1.0.0"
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
     "cmp": "lt"},
    {"measure": "overweight_prevalence_modelled", "sdg": "2.2.2", "kind": "absolute", "value": 5,
     "baselineYear": 2012, "cmp": "lt"},
]


def out() -> dict:
    return {"version": VERSION, "target_year": TARGET_YEAR, "source": SOURCE, "source_url": SOURCE_URL,
            "targets": TARGETS}
