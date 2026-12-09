"""Pilot commodity crosswalk between trade (HS) and production (FAOSTAT) classifications.

`supply_comparable` states whether HS trade quantities and FAOSTAT production quantities may be
combined in a supply denominator without a conversion factor. Rice is not comparable: FAOSTAT
production is paddy while HS 1006 mixes paddy, husked, milled and broken rice.
"""

CROSSWALK: dict[str, dict] = {
    "wheat": dict(name="Wheat", hs="1001", fao_item=15, supply_comparable=True,
                  note="HS 1001 includes durum, seed and meslin; FAOSTAT item 15 is wheat grain."),
    "maize": dict(name="Maize", hs="1005", fao_item=56, supply_comparable=True,
                  note="HS 1005 includes seed maize; FAOSTAT item 56 is maize (corn) grain."),
    "sorghum": dict(name="Sorghum", hs="1007", fao_item=83, supply_comparable=True,
                    note="HS 1007 grain sorghum; FAOSTAT item 83."),
    "rice": dict(name="Rice", hs="1006", fao_item=27, supply_comparable=False,
                 note="FAOSTAT production is paddy; HS 1006 mixes processing stages. A documented milled-"
                      "equivalent conversion is required before computing supply or dependence."),
}

# FAOSTAT production items loaded for the M2 baseline (bounded list; extend deliberately).
FAO_ITEMS = {15: "Wheat", 56: "Maize (corn)", 27: "Rice", 83: "Sorghum", 79: "Millet", 44: "Barley",
             125: "Cassava, fresh", 116: "Potatoes", 122: "Sweet potatoes", 137: "Yams", 489: "Plantains and cooking bananas",
             176: "Beans, dry", 187: "Peas, dry", 191: "Chick peas, dry", 201: "Lentils, dry", 195: "Cow peas, dry",
             236: "Soya beans", 242: "Groundnuts, excluding shelled", 156: "Sugar cane", 6: "Teff"}
FAO_ELEMENTS = {5510: "production_quantity", 5312: "area_harvested", 5412: "crop_yield"}
FAO_FIRST_YEAR = 2000

FAO_FLAG_EVIDENCE = {
    "A": ("official_statistic", []),
    "X": ("official_statistic", ["external_organization_figure"]),
    "E": ("modelled_estimate", ["fao_estimated"]),
    "I": ("modelled_estimate", ["fao_imputed"]),
    "": ("official_statistic", []),
}
