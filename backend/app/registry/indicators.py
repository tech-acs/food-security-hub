"""Indicator definitions. IDs are stable API identifiers."""

INDICATORS: list[dict] = [
    dict(id="market_price", name="Market price of a commodity", module_id="M3", evidence_type="observation",
         definition="Price reported for a commodity at a named market, with explicit unit, price type (retail/"
                    "wholesale) and currency. Standardized to price per kg or per litre where the unit allows.",
         standard_unit="currency/kg", expected_cadence_days=31, stale_after_days=62, expire_after_days=365),
    dict(id="import_value", name="Import value by partner", module_id="M4", evidence_type="official_statistic",
         definition="Customs-reported import value (USD, CIF) by reporter, partner, HS code and year.",
         standard_unit="USD", expected_cadence_days=365, stale_after_days=730, expire_after_days=1825),
    dict(id="import_quantity", name="Import quantity by partner", module_id="M4", evidence_type="official_statistic",
         definition="Customs-reported net weight of imports by reporter, partner, HS code and year.",
         standard_unit="kg", expected_cadence_days=365, stale_after_days=730, expire_after_days=1825),
    dict(id="production_quantity", name="Crop production", module_id="M2", evidence_type="official_statistic",
         definition="Production quantity by commodity and crop year (FAOSTAT QCL element 5510).",
         standard_unit="t", expected_cadence_days=365, stale_after_days=730, expire_after_days=1825),
    dict(id="area_harvested", name="Area harvested", module_id="M2", evidence_type="official_statistic",
         definition="Area harvested by commodity and year (FAOSTAT QCL element 5312).",
         standard_unit="ha", expected_cadence_days=365, stale_after_days=730, expire_after_days=1825),
    dict(id="crop_yield", name="Crop yield", module_id="M2", evidence_type="official_statistic",
         definition="Production per harvested area (FAOSTAT QCL element 5412), as reported.",
         standard_unit="kg/ha", expected_cadence_days=365, stale_after_days=730, expire_after_days=1825),
    dict(id="export_value", name="Export value by partner", module_id="M4", evidence_type="official_statistic",
         definition="Customs-reported export value (USD, FOB) by reporter, partner, HS code and year.",
         standard_unit="USD", expected_cadence_days=365, stale_after_days=730, expire_after_days=1825),
    dict(id="export_quantity", name="Export quantity by partner", module_id="M4", evidence_type="official_statistic",
         definition="Customs-reported net weight of exports by reporter, partner, HS code and year.",
         standard_unit="kg", expected_cadence_days=365, stale_after_days=730, expire_after_days=1825),
    dict(id="population_total", name="Total population", module_id="M6", evidence_type="official_statistic",
         definition="Mid-year total population (agreed national denominator reference).",
         standard_unit="persons", expected_cadence_days=365, stale_after_days=730, expire_after_days=1825),
    dict(id="wage_rate", name="Daily wage rate (market-reported)", module_id="M3", evidence_type="observation",
         definition="Daily wage for a named labour category reported at a market (e.g. WFP 'Wage (casual labour)'). "
                    "Resource evidence on a per-worker-per-day basis; not household income.",
         standard_unit="currency/day", expected_cadence_days=31, stale_after_days=62, expire_after_days=365),
    dict(id="exchange_rate", name="Exchange rate (market-reported)", module_id="M3", evidence_type="observation",
         definition="Exchange rate as reported, with explicit direction (local currency units per USD) and "
                    "official/unofficial status preserved from the commodity label.",
         standard_unit="LCU/USD", expected_cadence_days=31, stale_after_days=62, expire_after_days=365),
    dict(id="household_resource", name="Household resources, wage or transfer value", module_id="M3",
         evidence_type="survey_estimate",
         definition="Matched household income/expenditure, wage or transfer value with its population basis "
                    "(per household or per person) and period. Required for affordability claims.",
         standard_unit="currency/month", expected_cadence_days=365, stale_after_days=730, expire_after_days=1095),
]

# Which registered datasets are expected to supply each indicator (used to explain gaps).
INDICATOR_SOURCES: dict[str, list[str]] = {
    "market_price": ["wfp-hdx-food-prices", "p05-planned", "p11-planned", "p12-planned"],
    "wage_rate": ["wfp-hdx-food-prices", "a08-planned"],
    "exchange_rate": ["wfp-hdx-food-prices", "a08-planned"],
    "import_value": ["comtrade-annual-bilateral"],
    "import_quantity": ["comtrade-annual-bilateral"],
    "production_quantity": ["faostat-bulk-qcl", "faostat-api"],
    "area_harvested": ["faostat-bulk-qcl"],
    "crop_yield": ["faostat-bulk-qcl"],
    "export_value": ["comtrade-annual-bilateral"],
    "export_quantity": ["comtrade-annual-bilateral"],
    "population_total": ["wb-wdi-population", "a05-planned"],
    "household_resource": ["a08-planned", "a06-planned", "wb-pip-poverty"],
}
