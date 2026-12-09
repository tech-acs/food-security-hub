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

### Price pressure (`price_pressure`, M3)
`100 × (current / mean(same calendar month in prior years) − 1)`, using only comparable observations from the
same series. At least 3 prior years are required. A `watch_flag` at ≥ 20% is an **experimental rule** that
only prompts analyst review; it is not an alert, and stays experimental until it has been evaluated.

### Baskets
Baskets are versioned records (`baskets`) with a kind (`official_meb`, `analyst_illustrative` or
`programme`), a basis, an owner institution, a source reference and a non-food assumption. A new version
never overwrites an old one. The pilot run uses an explicitly labelled *analyst-illustrative* Ethiopian
basket, because no agreed national MEB has been supplied yet.

### Supplier concentration (`supplier_concentration`, M4)
HHI = Σ (100 × partner value / allocated total)², on a 0–10,000 scale, with a declared value or quantity
basis. Partner coverage = allocated partners / reporter's World total. Below 90% coverage the run is
ineligible: unallocated flows ("areas nes" and similar) are reported, never silently dropped. Bands
(<1,500 unconcentrated, 1,500–2,500 moderate, >2,500 high) are a stated convention.

### Import dependence (`import_dependence`, M4)
`100 × imports / (production + imports − exports)`, quantities in tonnes for one year. FAOSTAT production
is combined with calendar-year Comtrade net weight. Rice is ineligible, because paddy production and mixed
HS 1006 trade are not comparable without a documented milled-equivalent factor. Stock changes are unknown.
If UN Comtrade returns no export record, the run is ineligible unless the analyst sets
`assume_zero_exports_when_unreported`. That assumption is stored on the run and printed in the brief.

### Import-bill sensitivity (`import_bill_sensitivity`, M4)
Baseline = reported quantity × unit value (USD/t, from value/quantity). Each scenario applies explicit
price, quantity and FX percentages. It is labelled a *mechanical sensitivity scenario, not a forecast*.
Local-currency figures are produced only when an exchange-rate observation is cited.

### Reporting status (M4 regional briefing)
Three distinct states: `reported` (World import value present), `not_reported_to_comtrade` (Hub snapshot
exists but has no record for the year) and `not_yet_acquired_by_hub`. Regional sums cover reporting
members only, count each country once, and are never presented as a regional total when any member is
missing.

### Evidence packs and draft briefs
- **Packs.** A pack freezes product-run outputs, eligibility and every input's provenance (release, checksum,
  licence) into a SHA-256-hashed snapshot. Stale runs, whose inputs were revised, cannot be packed. Source
  refreshes never change a frozen pack.
- **Drafts.** Drafts come from a versioned deterministic template (`deterministic-template/1.0.0`). Every
  number in Findings carries a claim reference `[cN]` → `{run_id, path}`.
- **Automated claim check.** It verifies three things:
  - each claim value equals the pack value;
  - each cited claim exists;
  - Findings has no uncited numbers, ignoring dates and entity names.

  It also enforces the language rule: no affordability wording without an accepted purchasing-power run.
  The check is automated and never completes human review.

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

## FAOSTAT flags
A → official statistic; X → official (external organization, flagged); E → modelled estimate (`fao_estimated`);
I → modelled estimate (`fao_imputed`); M → null value with reason. Former-boundary series (Sudan pre-2012,
Ethiopia PDR) are kept out of current-boundary country series, with a `boundary_change` warning.

## Defined, not yet implemented
`ag_stress_exposure` (valid in-season area share), `population_exposure` (count-preserving, modelled).
Their definitions, inputs and failure behaviour are in `backend/app/analytics/registry.py`.
