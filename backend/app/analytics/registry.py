"""Analytical product definitions: question, inputs, method, units, uncertainty, version, failure behaviour."""

PRODUCTS: dict[str, dict] = {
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
        module_id="M5", version="1.0.0", implemented=True,
        question="How does recent rainfall across a country compare with the 1989-2018 average?",
        required_inputs=["1- or 3-month rainfall anomaly per admin unit (CHIRPS via WFP)", "admin unit pixel counts"],
        method="pixel-weighted mean anomaly over admin units; area share below 75% (deficit) and above 125% "
               "(surplus) of average.",
        units="% of 1989-2018 average", geography="country", period="dekadal",
        uncertainty="CHIRPS is a satellite-station blend; preliminary dekads are flagged and later revised.",
        failure_behaviour="Ineligible when units with values cover < 90% of the country's pixels.",
    ),
}
