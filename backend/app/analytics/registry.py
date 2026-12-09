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
    "supplier_concentration": dict(
        module_id="M4", version="1.0.0", implemented=False,
        question="How concentrated are a country's import origins for a commodity?",
        required_inputs=["import_value or import_quantity by partner, one basis, one period"],
        method="HHI = sum(partner share^2) on a declared basis, 0-10,000 scale; partner coverage reported.",
        units="HHI (0-10,000)", geography="country", period="annual",
        uncertainty="Mirror-data gaps and unallocated partners reported as coverage.",
        failure_behaviour="Ineligible when partner coverage is below the configured threshold.",
    ),
    "import_bill_sensitivity": dict(
        module_id="M4", version="1.0.0", implemented=False,
        question="How would an import bill change under explicit price, quantity or currency assumptions?",
        required_inputs=["import quantity", "compatible price", "exchange rate with direction"],
        method="quantity x price x FX conversion for baseline and each scenario; a mechanical sensitivity scenario.",
        units="USD and local currency", geography="country", period="annual",
        uncertainty="Scenario, not a forecast; assumptions are displayed with every number.",
        failure_behaviour="Missing or incompatible inputs listed; no scenario value produced.",
    ),
    "ag_stress_exposure": dict(
        module_id="M5", version="1.0.0", implemented=False,
        question="What share of valid in-season agricultural area is under stress?",
        required_inputs=["stress raster", "crop mask", "season flag", "threshold"],
        method="affected valid in-season area / total valid in-season area x 100.",
        units="percent of valid area", geography="admin area", period="dekadal",
        uncertainty="Valid-pixel fraction reported; below minimum coverage -> ineligible.",
        failure_behaviour="Ineligible when valid-area fraction is below the configured minimum.",
    ),
    "population_exposure": dict(
        module_id="M6", version="1.0.0", implemented=False,
        question="How many people live within a documented hazard footprint?",
        required_inputs=["dated population-count raster", "hazard footprint"],
        method="Count-preserving aggregation of population within the footprint; labelled modelled exposure.",
        units="persons (modelled)", geography="admin area", period="event or season",
        uncertainty="Modelled estimate; never substituted into an official assessment denominator.",
        failure_behaviour="Ineligible without a dated count surface or documented footprint.",
    ),
}
