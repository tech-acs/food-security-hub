"""Analytical product definitions: question, inputs, method, units, uncertainty, version, failure behaviour."""

PRODUCTS: dict[str, dict] = {
    "acute_fi_situation": dict(
        module_id="M1", version="1.3.0", implemented=True,
        question="How many people are in Phase 3 or above now, and what is projected next?",
        required_inputs=["acute_fi_phase3plus and acute_fi_population_analysed per reference period (Cadre "
                         "Harmonisé or IPC)", "population_total (context only)"],
        method="latest current analysis of the usual area and the projection for a later period (the one in "
               "force, else the next to start, else the first to have expired); Phase 3+ "
               "as a share of the population of the areas analysed; the analysed population as a share of the "
               "national population (WDI) of the analysis's own year, for context. Each assessment carries its "
               "type (current analysis or projection), its validity for its reference period (active, upcoming, historical, expired "
               "projection) and its coverage (full, partial, unknown), by the M1 validity policy; the assessment "
               "in force today, if any, is given apart.",
        units="persons; % of population analysed", geography="country (areas analysed)", period="analysis period",
        uncertainty="Consensus classification; projections are scenarios. Partial-area analyses are flagged.",
        failure_behaviour="Ineligible without a current analysis. When no assessment's reference period covers "
                          "today the result says so (status none_valid, failed validity check) and the latest "
                          "analysis is shown as historical; an expired projection is never read as a forecast.",
    ),
    "assessment_timeline": dict(
        module_id="M1", version="1.3.0", implemented=True,
        question="Which periods have been analysed for a country, where are the gaps, and which periods can be "
                 "compared?",
        required_inputs=["acute_fi_phase3plus and acute_fi_population_analysed per reference period",
                         "the areas of each analysis (P-codes, else names)", "population_total (coverage only)"],
        method="every current and projected period on record, in order, with the cycle that produced it, its "
               "validity and its coverage of the national population of its own year (M1 validity policy); years without "
               "a current analysis listed. Each "
               "period is compared with the previous period of the same situation: areas in common, added and "
               "dropped (P-codes, else admin 1 and name), change in population analysed and coverage class; it is "
               "comparable only when at least 95% of the areas of both periods are common to both, the population analysed changed by at most 10% "
               "and the coverage class is the same, or differs while the share of the national population analysed "
               "moved by at most 5 percentage points (reasons listed otherwise).",
        units="persons; % of population analysed", geography="country (areas analysed)", period="analysis period",
        uncertainty="Each period shows the most recent cycle's figure; earlier figures stay as revisions.",
        failure_behaviour="Ineligible when no analysis is on record.",
    ),
    "nutrition_diet_profile": dict(
        module_id="M1", version="1.0.0", implemented=True,
        question="What do the latest nutrition, food-access and diet-cost indicators say for a country?",
        required_inputs=["JME survey and modelled nutrition series", "FAOSTAT undernourishment and FIES",
                         "FAOSTAT cost and affordability of a healthy diet"],
        method="latest value per series with its own period and source; change against the same series about "
               "five years earlier. Survey and modelled series are separate lines.",
        units="% (per indicator); PPP$ per person per day", geography="country", period="per series",
        uncertainty="Survey intervals and FIES confidence intervals are carried; FAO values are 3-year averages.",
        failure_behaviour="Ineligible without a nutrition value and a food-access or diet-cost value.",
    ),
    "source_comparison": dict(
        module_id="M1", version="1.0.0", implemented=True,
        question="How do the acute, experience-based, chronic and economic-access measures compare by year?",
        required_inputs=["CH/IPC current analyses", "FIES moderate or severe and severe", "undernourishment",
                         "healthy-diet unaffordability"],
        method="one row per measure, one column per year (last six years with data); FAO 3-year windows are "
               "placed on the year they are centred on, CH/IPC on the year's latest current analysis. No "
               "averaging, reconciliation or ranking.",
        units="% (each measure on its own base)", geography="country", period="annual columns",
        uncertainty="Different constructs, populations and periods; each cell keeps its own source and period.",
        failure_behaviour="Ineligible with fewer than two measures in the window.",
    ),
    "price_change": dict(
        module_id="M3", version="1.0.0", implemented=True,
        question="How much has the price of a commodity changed at a market between two periods?",
        required_inputs=["market_price at current period", "market_price at reference period, same series"],
        method="100 x (current / reference - 1), computed only when market, commodity, grade, price type, "
               "currency and standardized unit are identical. Zero or missing reference -> ineligible.",
        units="percent", geography="market", period="monthly",
        uncertainty="Inherits source price-collection uncertainty; WFP 'aggregate' or 'forecast' flags are carried.",
        failure_behaviour="Returns an ineligible result with the failing comparability checks; no number is shown.",
    ),
    "basket_cost": dict(
        module_id="M3", version="1.0.0", implemented=True,
        question="What does a defined food basket cost at a market in a period?",
        required_inputs=["basket definition (commodity, quantity, unit)", "compatible market_price per item"],
        method="sum(quantity x unit price) over basket items, all in one currency, price type and period.",
        units="currency per basket", geography="market", period="monthly",
        uncertainty="Missing items make the basket incomplete; partial totals are never presented as full cost.",
        failure_behaviour="Lists missing or incompatible items; result marked ineligible.",
    ),
    "purchasing_power": dict(
        module_id="M3", version="1.0.0", implemented=True,
        question="Can matched household resources, wages or transfers cover the basket?",
        required_inputs=["basket_cost result", "household_resource matched on population, period, currency and basis"],
        method="resource value / basket cost on a consistent household or per-person basis; non-food assumptions recorded.",
        units="baskets per period (ratio)", geography="country or admin area", period="monthly",
        uncertainty="Depends on representativeness of the resource source; recorded per input.",
        failure_behaviour="Without matched resource evidence, the product falls back to a food-price pressure review "
                          "and affordability language is blocked.",
    ),
    "price_pressure": dict(
        module_id="M3", version="1.0.0", implemented=True,
        question="Is a price unusually high for the season compared with prior years?",
        required_inputs=["current market_price", ">= 3 prior same-month observations, same comparable series"],
        method="100 x (current / mean(same month in prior years) - 1); watch flag at >= 20% (experimental rule).",
        units="percent", geography="market", period="monthly",
        uncertainty="Short baselines are sensitive to single years; years used are listed.",
        failure_behaviour="Ineligible with fewer than 3 comparable baseline years.",
    ),
    "import_dependence": dict(
        module_id="M4", version="1.0.0", implemented=True,
        question="What share of apparent supply of a commodity is imported?",
        required_inputs=["production (t, FAOSTAT)", "imports (t, Comtrade)", "exports (t, Comtrade)", "same year"],
        method="100 x imports / (production + imports - exports); explicit apparent-supply denominator.",
        units="percent", geography="country", period="annual",
        uncertainty="Stock changes unknown; crop-year vs calendar-year alignment assumed and stated.",
        failure_behaviour="Ineligible when any quantity is missing or classifications are not comparable (e.g. rice).",
    ),
    "supplier_concentration": dict(
        module_id="M4", version="1.0.0", implemented=True,
        question="How concentrated are a country's import origins for a commodity?",
        required_inputs=["import_value or import_quantity by partner, one basis, one period"],
        method="HHI = sum(partner share^2) on a declared basis, 0-10,000 scale; partner coverage reported.",
        units="HHI (0-10,000)", geography="country", period="annual",
        uncertainty="Mirror-data gaps and unallocated partners reported as coverage.",
        failure_behaviour="Ineligible when partner coverage is below the configured threshold.",
    ),
    "import_bill_sensitivity": dict(
        module_id="M4", version="1.0.0", implemented=True,
        question="How would an import bill change under explicit price, quantity or currency assumptions?",
        required_inputs=["import quantity", "compatible price", "exchange rate with direction"],
        method="quantity x price x FX conversion for baseline and each scenario; a mechanical sensitivity scenario.",
        units="USD and local currency", geography="country", period="annual",
        uncertainty="Scenario, not a forecast; assumptions are displayed with every number.",
        failure_behaviour="Missing or incompatible inputs listed; no scenario value produced.",
    ),
    "ag_stress_exposure": dict(
        module_id="M5", version="1.0.0", implemented=True, input_status="no operational raster input",
        question="What share of valid in-season agricultural area is under stress?",
        required_inputs=["stress raster (e.g. VHI)", "crop or pasture mask", "season window", "threshold",
                         "cell areas"],
        method="100 x affected valid in-season agricultural area / total valid in-season agricultural area "
               "(area weighted; app.analytics.exposure.agricultural_stress_exposure).",
        units="percent of valid area", geography="admin area", period="dekadal",
        uncertainty="Valid-area fraction reported; below the minimum (default 80%) the product is ineligible.",
        failure_behaviour="Ineligible when the valid-area fraction is below the configured minimum; coverage is "
                          "reported, the percentage is not. Raster reading needs a GDAL/rasterio stack (backlog); "
                          "FAO ASIS publishes the equivalent ASI per admin 1, used as attributed evidence.",
    ),
    "population_exposure": dict(
        module_id="M6", version="1.0.0", implemented=True, input_status="no operational raster input",
        question="How many people live within a documented hazard footprint?",
        required_inputs=["dated population-count raster (persons per cell)", "hazard footprint as cell overlap fraction"],
        method="sum(count x fractional overlap) over valid cells; count preserving; labelled modelled exposure "
               "(app.analytics.exposure.population_exposure).",
        units="persons (modelled)", geography="admin area", period="event or season",
        uncertainty="Modelled estimate; never substituted into an official assessment denominator.",
        failure_behaviour="Ineligible for density surfaces, population dates too far from the hazard year, "
                          "misaligned grids or insufficient valid cells.",
    ),
    "rainfall_anomaly_summary": dict(
        module_id="M5", version="1.1.0", implemented=True,
        question="How does recent rainfall across a country compare with its long-term average?",
        required_inputs=["1- or 3-month rainfall anomaly per admin unit from one series: CHIRPS v3 processed by the "
                         "Hub (1991-2020 average) where available, else CHIRPS v2 via WFP (1989-2018)",
                         "admin unit pixel counts"],
        method="pixel-weighted mean anomaly over admin units of one series; area share below 75% (deficit) and "
               "above 125% (surplus) of average. The two series are never mixed in one run.",
        units="% of long-term average (baseline in the run)", geography="country", period="dekadal",
        uncertainty="CHIRPS is a satellite-station blend; preliminary dekads are flagged and later revised.",
        failure_behaviour="Ineligible when units with values cover < 90% of the country's pixels.",
    ),
}
