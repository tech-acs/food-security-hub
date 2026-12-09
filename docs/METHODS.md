# Scientific-method notes

Every analytical product is a deterministic function with executable eligibility rules
(`backend/app/analytics/`). A product run is persisted with its parameters, input observation IDs,
the exact values used, the release each value came from, and the method version. A failed eligibility
check never produces a number; it returns the failed checks and structured evidence gaps.

## Implemented (v1.0.0)

### Price change (`price_change`, M3)
`100 × (current / reference − 1)`

Eligible only when the two observations share market, commodity, grade, price type (retail/wholesale),
currency, and standardized unit, both are `observation` evidence (not forecasts), the reference is
non-zero, and reference precedes current. A missing standardized value (unrecognized unit) is ineligible.
Where a month has both a WFP `actual` and an `aggregate` record, the `actual` record is preferred and the
choice is visible in the run inputs.

### Basket cost (`basket_cost`, M3)
`Σ quantity_i × unit_price_i` over a defined basket, one currency, one price type, one period.
Each item's price unit denominator must equal the basket unit (kg, L, ...). An incomplete basket
reports its partial lines but **no total**.

### Purchasing power (`purchasing_power`, M3)
`resource value / basket cost`. For a market daily wage, also `labour days per basket = basket cost / wage`.

Requires resource evidence matched on currency, period, geography (market) and basis
(`per_worker_per_day`, `per_household_per_month`, `per_person_per_month`). Without it the product
returns `fallback = food_price_pressure_review` and a language rule forbidding affordability statements.
A non-food assumption is always recorded (default: food basket only).

## Unit standardization (`backend/app/pipeline/units.py`)
- Mass → per kg (G, KG, MT/TON, LB); volume → per L (ML, L, GALLON); counts kept per unit/head/bunch.
- `"100 KG"` price 8600 → 86 per kg; the transformation text is stored on every observation.
- Unrecognized units keep the original value; the standardized value is `null` with a reason.
- `Day` → wage per day (indicator `wage_rate`); `USD/LCU` → `exchange_rate`, interpreted as local
  currency per USD and flagged `direction_assumed` until confirmed with WFP documentation.

## Freshness
Computed at read time from the indicator's `stale_after_days` / `expire_after_days` and the
observation's period end: `current`, `stale`, `expired`, or `unknown`. Expired evidence stays
available as history.

## Validation (WFP adapter)
- Structural: required columns present, else the release is quarantined (schema-change alert).
- Row: parseable date, numeric non-negative price, identifiers present, ISO 4217 currency, unit present,
  no duplicate natural key. Row errors over 5% of rows quarantine the release.
- Warnings (rows retained, flagged): coordinates outside Africa, zero price, and values over 20× or
  under 1/20 of the series median (`range_outlier`).

## Defined, not yet implemented
`supplier_concentration` (HHI, 0–10,000), `import_bill_sensitivity` (mechanical scenario),
`ag_stress_exposure` (valid in-season area share), `population_exposure` (count-preserving, modelled).
Their definitions, inputs and failure behaviour are in `backend/app/analytics/registry.py`.
