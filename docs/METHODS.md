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

  It also enforces the language rule: no affordability wording without an accepted purchasing-power run
  (M1 briefs: see *M1 country briefs*).
  The check is automated and never completes human review.

### Human review and publication (M5, `backend/app/services/review.py`)
- **States.** draft → in_review → (changes_requested ↔ draft) → approved → published.
  - Later versions are drafted beside the live publication.
  - Publishing a later version marks the earlier publication `corrected` or `superseded`.
  - A published brief can be marked `superseded` by a different published brief.
  - The server enforces every transition; the UI only reflects them.
- **Review items.**
  - There is one item per configured stage (technical, statistical, policy; default technical) and per section.
  - Stages are answered in order.
  - Only the reviewer role or higher can respond, and authors cannot clear their own brief
    (`FSH_ALLOW_SELF_REVIEW=false`).
  - Requesting changes needs a comment.
- **Edits.**
  - An edit or redraft creates a new version with its `changed_sections`.
  - Approvals carry forward only for unchanged sections (`carried_forward_from`); the changed sections' clearances
    become `invalidated`.
  - A new evidence pack always reopens Findings.
  - An edit that fails the automated claim check returns the brief to draft.
- **Publication** needs the publisher role and all of the following:
  - state approved;
  - every current item approved and matching the content hash;
  - a passing claim check;
  - a frozen, non-restricted pack;
  - no open or disputed blocking verification request.

  Corrections also need a notice.
- **Fixed content.**
  - HTML, PDF, DOCX, JSON and CSV are rendered once at publication from one document model
    (`exports.build_document`).
  - Each file is stored write-once with a SHA-256 checksum, and downloads are re-verified against it.
  - Source refreshes set `evidence_status.updates_available`; they never change published content.
- **Exports** carry sources, units, input periods, assumptions, the automated check result and the human review
  record.
  - Public CSV/JSON withhold raw source values whose redistribution is not confirmed (e.g. UN Comtrade, FAO ASIS).
    Their provenance and checksum are kept.
  - Claim values are Hub calculations and are always included.
- **Verification requests** record a question to a data owner about specific claims or observations.
  - The Hub does not send them.
  - An open or disputed blocking request prevents publication.
- **Decisions and actions** are separate records, each with its own history.
  - An action needs follow-up evidence before it can be marked done.
  - It needs a note when blocked or cancelled.
  - Marking an action done records follow-up; it does not establish causal impact.

## M5 climate and M6 baseline products
### Rainfall anomaly summary (`rainfall_anomaly_summary`, M5)
- **Input.** One rainfall series per country, never mixed:
  - **CHIRPS v3, Hub-computed** (`chirps-v3-admin1`): 1- or 3-month rainfall as % of the 1991-2020 average;
    used when the country has v3 data.
  - **CHIRPS v2, WFP** (`wfp-hdx-rainfall`): % of the 1989-2018 average; kept as stored history only (since
    2026-12-16). It is used only when a caller asks for it by dataset id; the climate panel, the summary and
    W-RAIN-01 read v3, so a country without v3 data has no rainfall summary rather than a v2 one.
  - The two baselines differ, so a v2 value and a v3 value are not comparable. The output names its series and
    baseline, and so do watch rule W-RAIN-01 (1.1.0) and the alert text.
- **Calculation.**
  - Pixel-weighted mean over units (weights: `n_pixels`).
  - Area share below 75% of average (deficit) and above 125% (surplus).
- **Coverage rule.** Units with values must cover at least 90% of the country's pixels. Otherwise the product is
  ineligible and only the coverage is reported.
- **Revisions.** Preliminary dekads are flagged. When WFP replaces them, the record key stays the same, so the
  pipeline records a revision and marks dependent runs stale.
- **Excluded data.**
  - CHIRPS-GEFS forecast rows: no local skill evaluation exists.
  - Admin-2 rows: not loaded by default (`ADMIN_LEVELS`).

### CHIRPS v3 admin-1 rainfall (`chirps-v3-admin1`, method `chirps-v3-admin1/1.0.0`)
WFP has not published admin-1 statistics for CHIRPS v3, so the Hub computes them from the public dekadal rasters.
- **Rasters.** CHIRPS v3.0 dekadal COGs (0.05°) on Source Cooperative (`wfp/chirps-dekad`, and
  `chirps-dekad-prelim` for the latest dekads). Only the Africa window is read (26°W-64°E, 47°S-38°N). The grid
  is checked on every read; a change of size, origin, cell size or nodata stops the load.
- **Units.** OCHA COD-AB global admin 1 (HDX `cod-ab-global`, CC BY-IGO, P-codes), clipped to the UN BNDA
  country polygons, so no unit crosses a UN border. Western Sahara and the undetermined areas belong to no unit.
  - Why not geoBoundaries: the open release mislabelled Ethiopia's regions (6 polygons for 11 regions), and its
    country files carry mixed licences (ODbL, CC BY-SA). COD-AB covers all 54 countries with one licence.
  - Each 0.05° cell belongs to the unit that holds its centre. Sliver cells along borders go to the nearest
    unit of the same country. A unit too small to hold a cell centre gets its representative-point cell, when
    no other unit holds it.
  - 777 units, 1,012,354 cells (`backend/app/registry/data/chirps3/`, built by
    `backend/scripts/build_chirps_admin1.py`). Jwaneng (Botswana) holds no cell and has no value. North Islands
    (Mauritius) has no valid CHIRPS cell.
- **Unit rainfall.** The mean of the unit's valid cells (nodata excluded), in mm per dekad.
- **Baseline.** 1991-2020, per unit and dekad of the year: the mean over the years of the unit's dekadal mean
  (`backend/scripts/build_chirps_lta.py`, from the 1,080 final v3 rasters). A dekad needs at least 25 valid
  years, else that unit has no baseline for it. WFP's own v3 long-term average is not public (its bucket refuses
  access), so the Hub's baseline is its own and is named as such.
- **Anomaly.** 100 × the unit's rainfall over the window ÷ the unit's baseline over the same dekads: 3 dekads
  for 1 month, 9 for 3 months. It is a ratio of totals, not an average of dekadal percentages.
  - `low_baseline` flags a window whose baseline is under 10 mm (1 month) or 30 mm (3 months): a large
    percentage of a few millimetres means little.
  - `prelim` flags values from the preliminary rasters. The final raster replaces them under the same record
    key, so the pipeline records a revision and dependent runs go stale.
- **Loading in chunks.** The first load starts at 2021-01-01 and adds 12 dekads a run. While the newest stored
  dekad is more than 45 days old (catching up), a run carries on after it and re-reads none; the refresh job
  repeats, up to 20 runs. Once current, each run re-reads the last 7 dekads stored, to pick up the final rasters
  (they replace the preliminary ones 4-5 dekads later) and corrections, plus any new dekads.
- **Memory.** Two rasters are read at a time, GDAL's block cache is capped at 32 MB, and each 12 MB window is
  masked in place. The runner holds each run's incoming and re-read rows as objects, about 10 MB per target
  dekad, so the chunk sizes above are set by memory. On 2026-12-15 a run of 30 target dekads (12 re-read) with
  four parallel reads ran the 512 MB API host out of memory and restarted the service. Measured locally on full-size
  rasters (peak working set of the job process): that run 540 MB; the first chunk that succeeded in production
  325 MB; a catch-up run now 273 MB; a refresh once current 303 MB.
- **Checks.** The zone file's checksum is stored with every release and must match the baseline file's.

### ERA5-Land admin-1 temperature and soil moisture (`era5-land-admin1`, method `era5-land-admin1/1.0.0`)
Drought and heat context next to CHIRPS v3 rainfall. Rainfall stays with CHIRPS; ERA5-Land precipitation is not read.
- **Source.** Copernicus CDS `reanalysis-era5-land-monthly-means`, `monthly_averaged_reanalysis`, variables
  `2m_temperature` and `volumetric_soil_water_layer_1` (0-7 cm), Africa window only (`area` 38, -26, -47, 64),
  GRIB. CC BY 4.0 (since 2 July 2025): "Contains modified Copernicus Climate Change Service information [year]",
  DOI 10.24381/cds.68d2bb30. Key `FSH_CDS_API_KEY` (CDS personal access token, `PRIVATE-TOKEN` header). The
  account must accept the dataset licence on its CDS page, or the API answers 403.
- **Grid.** ERA5-Land values sit on multiples of 0.1°, each standing for the cell ±0.05° around it. On the
  CHIRPS window (origin 26°W, 38°N, 0.05°) every ERA5-Land cell covers exactly 2 × 2 CHIRPS cells, offset by one
  CHIRPS cell: no resampling.
- **Units.** The CHIRPS v3 zone grid (same COD-AB units clipped to the UN polygons), coarsened, not redrawn.
  - Each 0.1° cell goes to the unit holding most of its four sub-cells. Zone 0 (no unit) wins only with 3 or 4
    of them, so coastal cells stay with their unit. Ties between units go to the lower unit index.
  - A unit that wins no cell (16 islands and city regions, e.g. Banjul, Praslin, Mjini Magharibi) shares the cells
    it overlaps, weighted by its sub-cells. Its values carry `shared_cells`. Jwaneng (Botswana) holds no CHIRPS
    cell, so it has no value here either.
  - 760 units hold 253,575 cells. Western Sahara and the undetermined areas stay zone 0. The derived grid is
    checksummed; the baseline file must match it.
- **Values.** The mean of the unit's valid cells. Temperature K → °C (`temperature_2m_monthly_c`); soil moisture
  in m³/m³ (`soil_moisture_l1_m3m3`). A unit with no valid cell (sea or inland water only) gets a missing value
  with its reason, never zero.
- **Baseline.** 1991-2020, per unit and calendar month: the mean and standard deviation (ddof 1) of the unit's
  30 monthly means (`backend/scripts/build_era5_land_lta.py`, 30 CDS jobs, run by hand with the key). A month
  needs at least 25 valid years. Without the committed file the adapter stops with a next step.
- **Anomalies.**
  - `temperature_2m_anomaly_c`: unit mean minus its baseline, in °C.
  - `soil_moisture_l1_anomaly_pct`: 100 × unit soil moisture ÷ its baseline (100 = normal). Why a percentage:
    it is the convention of the CHIRPS anomalies shown next to it, and it reads directly ("20% drier than
    normal"). A z-score is not more robust here: desert soils have tiny interannual spread too.
  - Both keep the standardized anomaly (z-score against the 30 yearly values) as an attribute.
  - `low_baseline` flags a soil-moisture baseline under 0.05 m³/m³: a percentage of a near-dry soil means little.
- **Preliminary data.** ERA5-Land-T (expver 0005, about 5 days after the month) carries `prelim`. The final data
  (expver 0001) replace it about two months later under the same record key, so the pipeline records a revision.
  expver is read from each GRIB message header; if unreadable, the 3 newest published months count as `prelim`.
- **Loading in chunks.** One CDS job per calendar year in the run. First load from 2021-01, 6 months a run
  (about 19,000 records), repeated by the refresh job while the newest stored month is over 100 days old. Once
  current, each run re-reads the last 4 months stored plus any new ones. Fields are read one at a time (3 MB
  each); GDAL's cache is capped at 32 MB.
- **In the climate panel** (`GET /api/v1/climate/{iso3}/summary`, key `temperature_soil`; `era5_summary` in
  `backend/app/services/climate.py`). Latest month per unit, national figures and the national series of the
  last 24 months, from non-restricted rows only.
  - National temperature and its anomaly: unit means weighted by the unit's valid cell count.
  - National soil moisture % of average: 100 × Σ w·value ÷ Σ w·baseline, a ratio of weighted sums, over the
    units without `low_baseline`. When those units are fewer than half of the units with a value
    (`SM_PCT_MIN_SHARE` = 0.5), the country gets no national percentage that month, and the panel says how many
    units it would have covered (Egypt, 9 of 27, and Mauritania, 1 of 15, in November 2026). The same rule applies
    to each month of the national series. The excluded units keep their percentage in the per-unit table, flagged.
  - "Warmer / cooler / drier / wetter than usual": standardized anomaly of 1 or more (z ≥ 1 or ≤ −1) against
    the unit's 30 yearly values for the calendar month. Each count is out of the units assessed: those with a
    z-score, and for soil moisture without `low_baseline`.
  - Charts: columns diverging from 0 °C and from 100 %, one axis each; warm/dry take the warm pole of the map
    palette, cool/wet the cool pole; preliminary months are pale with a dashed outline and say "prelim." in the
    tooltip and table. The CC BY attribution line ("Contains modified Copernicus Climate Change Service
    information 2026") is shown under the panel whenever ERA5-Land values are.

### Seasonal outlook (`noaa-nmme-seasonal`, method `noaa-nmme-seasonal/1.0.0`, A03, 2026-12-30)
NOAA's forecast, averaged per admin-1 unit. The Hub neither makes nor corrects it.
- **Source.** NOAA Climate Prediction Center, North American Multi-Model Ensemble (NMME): one netCDF file per variable and
  issue month (`{prate|tmp2m}.{YYYYMM}.prob.adj.seas.nc`), no key, about the 7th or 8th of the month. US National Weather
  Service information is in the public domain; NOAA asks users to cite Kirtman et al. 2014.
- **What it gives.** The probability that a three-month season falls in the lower, middle or upper third of the models' past
  forecasts, for rainfall and temperature. One third each means no signal.
- **Which season a band is.** Measured, because NOAA's pages do not say. The file's `target` counts months since January 1960
  and is the first month of the season. Its first band starts in the issue month; NOAA's own "season 1" map agrees with the
  second band (99% of the coloured cells, against 79% for the first), and its seasons 2 and 5 with the third and sixth. The
  Hub stores those five seasons only. A file whose months, grid or sums differ is refused.
- **Calibrated files.** The `adj` files are the ones NOAA maps as "PAC calibrated"; the uncalibrated ones are not read.
- **Units.** The mean of the 1° cells (about 110 km) a unit lies in, weighted by its CHIRPS 0.05° cells in each; the grids
  nest exactly. Small neighbouring units share the same forecast. A unit with a value on less than half of its area is
  missing with the reason: 1 to 8 desert units a season for rainfall, 68 mostly coastal units for temperature (December 2026).
- **Categories.** A third is favoured from 40% (where NOAA's maps start to colour) when the opposite one is under a third;
  "near normal" when it reaches 40% and both outer ones are under a third; otherwise "no clear signal".
- **Dry seasons.** Rainfall chances are not counted where the unit's 1991-2020 rainfall for the season is under 30 mm.
- **Country figures** are shares of area per category. Probabilities are not averaged over a country: the chance for the
  whole is not the mean of the chances of its parts.
- **Storage.** 7,770 records a month (777 units × 5 seasons × 2 variables), evidence type `forecast`. The value is the chance
  of below-normal rainfall or of above-normal temperature; all three chances, the issue and the season are in `forecast`.
  Each issue adds records and keeps the earlier ones. Freshness follows the issue: stale after 50 days, expired after 80.
- **Past skill.** Tested per country, season and lead (*Skill of the seasonal outlook*, below). The panel says for each season
  whether the outlook did better than chance here before. It is not used in M1 briefs.

### Skill of the seasonal outlook (`nmme-skill/1.0.0`, 2026-12-30)
- **Question.** Did NOAA's rainfall chances do better than giving each third the same chance, in this country, for this season
  and this many months ahead? The rules were fixed in `backend/scripts/build_outlook_skill.py` before any score was computed.
- **Forecasts.** 429 of 432 monthly issues from 1991 to 2026 (January to March 2018 are damaged at NOAA). Issues of 1991-2018 are
  re-runs of the past (development). Issues from 2019 are the forecasts NOAA really published (confirmation).
- **Observations.** CHIRPS v3 three-month totals per admin-1 unit, set against the unit's own thirds of 1991-2020. Units in their
  dry season (normal under 30 mm) are left out.
- **Score.** Ranked probability skill score (RPSS), area-weighted per country and year. The year is the unit of testing.
- **Confirmed** only when all four hold: development RPSS ≥ 2%; sign-flip test over years with Benjamini-Hochberg p < 0.05 over
  every country and season at that lead; ROC area for "below normal" ≥ 0.60; RPSS above 0 on at least 5 published years.
- **Result, one month ahead.** 72 of 435 tested country-seasons are confirmed, in 30 countries; 213 are not tested (dry season or
  too few years). Median RPSS of the confirmed ones: 5.6% on past re-runs and 5.3% on published forecasts, which is modest.
  Three months ahead: 55, in 26 countries. Strongest pattern: October-December rains in East Africa.
- **Reliability.** Where the published forecasts gave 50-60% for a dry season, it happened 61% of the time.
- **Limits.** Published forecasts cover 5 to 8 years per season. NOAA does not say whether the calibration of its re-runs leaves
  out the year being forecast, which could flatter the first part; the confirmation part guards against that.
- **Rebuild.** `python scripts/build_outlook_skill.py fetch`, then `score`; the result is `app/registry/data/nmme_skill.json`.

### Second seasonal outlook (`c3s-seas5-seasonal`, planned)
- **Source.** ECMWF SEAS5 (system 51) from the Copernicus Climate Data Store: 51 members, against its own 1993-2016 re-runs.
- **Method.** In each 1° cell, the share of members in each third of the re-runs; then the same unit means, categories and
  dry-season rule as the NOAA outlook, for three seasons. The panel shows it under NOAA's and reports on what share of the
  area the two agree.
- **Status.** Built and tested on synthetic files. Not loaded: the owner of the CDS account must first accept the licences of the two
  datasets on the Copernicus site. Its own past skill is not tested.

### Vegetation, water and population per admin-1 unit (2026-12-30)
- **Vegetation health** (`noaa-star-vhi`): NOAA STAR's weekly blended VHI from the VIIRS satellites, 4 km. Stored: the mean, and the
  share of the unit under 35 (stress). All land counts, not only cropland. It does not depend on MODIS.
- **Water used by the land** (`fao-wapor-aeti`): FAO WaPOR v3 yearly actual evapotranspiration, 2018 on. Read from the file's own reduced copy (about 1.3 km), which
  gave the same mean as the 300 m cells within 0.1% on a test area in Ethiopia. Stored: millimetres, and % of
  the unit's own average of the years held. WaPOR v3 states no licence in its catalogue: the Hub applies the stricter reading
  (attribution, non-commercial) until FAO confirms.
- **Population** (`worldpop-admin1`): WorldPop Global 2015-2030 (R2025A, CC BY 4.0, an alpha release), counts summed over 1 km units.
  2026 totals are within about 2.5% of the World Bank's 2025 figure in 52 countries. Two differ more: Togo +14%, Senegal -10%.
- **Map.** `GET /api/v1/climate/{iso3}/admin1-map`. "People in stressed units" sums the estimated population of the units with a large
  stressed share: exposure to dry vegetation, not people in need.

### World Bank food price estimates (`wb-rtfp-national`, 2026-12-30)
- National food price index and its change over a year, from the Real Time Food Prices files (CC BY 4.0), 26 member States. A model
  fills the gaps between market reports, so these are stored as modelled estimates and shown apart from market prices.

### Agricultural stress (FAO ASIS, attributed)
- **What it is.** The percentage of cropland with mean VHI below 35 (season 1, admin 1).
- **How it is stored.** As an attributed modelled estimate.
- **Interpretation.** Environmental stress only. It does not establish crop loss, yield or a food-insecurity phase.

### Agricultural stress exposure and population exposure (raster methods)
Both live in `backend/app/analytics/exposure.py`. They are implemented and tested, but have no operational
raster input: vegetation and population are read per admin-1 unit (above), not kept as grids.
- **Stress exposure.**
  - Weighted by true lat/lon cell area.
  - Reports the masks, season, threshold and valid-area fraction.
  - Ineligible when valid in-season agricultural area is below 80%: the coverage is reported, the percentage is
    not.
- **Population exposure.**
  - Sums count × fractional overlap, so counts are preserved.
  - Refuses density surfaces, population surfaces more than 5 years from the hazard year, and misaligned grids.
  - Labels results as modelled exposure.

### Forecast gating (`forecast_trigger_policy`)
- **Local numerical forecasts** (Hub-generated) may trigger automatically only when all of these hold:
  - an evaluated hindcast exists for the same season and lead;
  - calibration is separated from evaluation (no leakage);
  - the hindcast does not overlap the initialization year;
  - skill meets the minimum.
- **Attributed outlooks** (IPC/CH projections, FEWS NET, RCOFs, NOAA's NMME) stay contextual and are never suppressed.

### Watch rules (M7, `backend/app/services/watch.py`)
The rule definitions are served at `GET /api/v1/watch/rules` with their inputs, logic, thresholds and limitations.

- **W-PRICE-01 v1.1.0, seasonal food-price anomaly.**
  - Inputs: WFP market prices, food categories only (fuel and non-food items are excluded), one comparable series
    per market × commodity × grade × price type × currency × unit.
  - The country's latest month with prices must be within 120 days.
  - Anomaly = 100 × (latest price / mean of the same calendar month in the previous 5 years − 1). At least 3 of
    those 5 years are needed.
  - The country median anomaly over all eligible food series that month stands in for the general food-price
    movement (inflation and depreciation). It is not a CPI deflator.
  - Item alert: anomaly ≥ 20% and ≥ 10 points above the country median. Warning: ≥ 50% and ≥ 20 points above.
  - Country alert "broad food-price increase": median ≥ 20% (warning ≥ 50%) over at least 10 series.
  - v1.0.0 compared each series with its own history only and included fuel. It flagged 632 alerts, mostly
    general inflation. Its open alerts were retired when v1.1.0 was evaluated (367 alerts).
- **W-TRADE-01 v1.0.0, concentrated, import-dependent staple.** Import dependence ≥ 50% and supplier HHI ≥ 2,500
  in the same accepted runs (country, commodity, year). This is structural context, not a shock signal.
- **W-RAIN-01 v2.0.0, lasting, widespread 3-month rainfall deficit.** In at least 6 dekads since 1 January, ≥ 40% of the area is
  below 75% of its 1991–2020 three-month average. Units in their dry season (normal under 30 mm) do not count. ≥ 90% pixel
  coverage; latest dekad within 45 days.
- **W-ASI-01 v2.0.0, lasting, widespread cropland stress.** In at least 6 dekads since 1 January, ≥ 50% of the reporting admin-1
  regions have ASI ≥ 25% of cropland. FAO ASIS season 1, latest dekad within 45 days.
- **W-FCST-01 v1.0.0, seasonal forecast.** Only for seasons whose skill is confirmed in the country (above): ≥ 40% of the area outside
  its dry season has a ≥ 50% chance of rainfall in the driest third. Outlook issued within 50 days. The two limits are not tested
  against harvests, so the rule stays experimental.
- **Test of the rain and stress rules (`rule-evaluation/1.0.0`, 2026-12-30).** Reference: a national cereal yield at least 10% under the
  median of the five years before (FAOSTAT). The versions above were chosen on the first half of the years and judged on the
  second half only. Peirce score = hit rate − false-alarm rate: 0 is guessing, 1 is perfect; 90% range in brackets.

  | Rule | Years judged | Bad harvests with an alert | Ordinary years with an alert | Alerts without a bad harvest | Peirce score |
  |---|---|---|---|---|---|
  | W-RAIN-01 1.x (old) | 2005-2024 | 97.6% | 95.4% | 83.0% | 0.02 (0.00 to 0.05) |
  | W-RAIN-01 2.0.0 | 2015-2024 | 60.2% | 33.3% | 74.2% | 0.27 (0.19 to 0.37) |
  | W-ASI-01 1.0.0 (old) | 2015-2024 | 98.7% | 97.6% | 84.3% | 0.01 (-0.01 to 0.03) |
  | W-ASI-01 2.0.0 | 2020-2024 | 60.0% | 22.7% | 77.3% | 0.37 (0.21 to 0.48) |

  The old rules were on in almost every year, good or bad, so they carried no information. The new ones carry some, but about three alerts in
  four are still not followed by a bad harvest. A bad harvest is not a food crisis: conflict and prices are not in the reference.
- **Status.** W-RAIN-01 and W-ASI-01 are evaluated; the others are experimental. All prompt analyst review only and never trigger
  automatically.
- **Alerts.**
  - One alert per rule version × geography × commodity × period.
  - Re-evaluation updates the values but keeps the analyst's status and history.

### Baseline sources (M6)
- **WDI SP.POP.TOTL.** Mid-year population, in persons. The upstream key `population:<iso3>:<year>` links records
  that share the same WPP origin.
- **PIP.** Poverty headcount at the API's default line (US$3.00/day, 2021 PPP), stored as %, plus the Gini index
  (0-100). Interpolated or extrapolated rows are stored as modelled estimates.
- **JME** (`unicef-jme/1.3.0`, 2026-12-23; breakdowns since 1.1.0, 2026-12-19; numbers since 1.3.0).
  - Survey and modelled series use separate indicator ids and are never mixed.
  - National totals, with their published 95% intervals, under the original ids.
  - Breakdowns under their own ids, so a group is never read as a national total: survey estimates by sex,
    residence, wealth quintile (Q1 poorest to Q5 richest), mother's education and (since 1.2.0) age in months
    (`stunting|wasting|overweight_prevalence_by_group`), and the modelled stunting and overweight series by sex
    (`*_modelled_by_sex`). `attrs.dimension` and `attrs.group` name the group; the key includes both.
  - One SDMX request per dimension with every other dimension at its total, and a row is kept only if every
    other dimension is at its total, so no cross-tabulation (wealth within urban, say) is read as a group.
  - Age: JME publishes overlapping bands (6-month bands, 12-month bands, 0-23 and 24-59 months). Only one
    partition of 0-59 months is requested and read: 0-5, 6-11, 12-23, 24-35, 36-47 and 48-59 months, so no
    child is counted in two rows. Any other band in a response is refused. Some older surveys have no 0-5
    band; their table then starts at 6-11.
  - Under-five population (`population_under5`, persons): UNICEF DM dataflow `DM_POP_U5`, from UN World
    Population Prospects (UNIT_MULTIPLIER applied; projected years flagged `dm_pred`). The weight of the
    population-weighted group estimate of the modelled stunting and overweight series (M1 dashboard, below).
    UNICEF DM publishes it up to 2023, a year behind the modelled series.
  - Number of stunted children (`stunted_children_modelled`, since 1.3.0): JME modelled
    `NT_ANT_HAZ_NE2_MOD_NUMTH`, national totals only, published in thousands with 95% bounds and stored in
    children (UNIT_MULTIPLIER applied). The series SDG 2.2.1 is read against (below). The sum of the 54 member
    States matches UNICEF's own ECA total (`SDGRC_ECA_ALL`): 61.66 million in 2012 and 64.77 million in 2024,
    within 0.01 million.
  - Licence: CC BY 3.0 IGO per UNICEF's HDX mirror; data.unicef.org refuses automated reads of its terms, so
    redistribution stays `unknown` until confirmed (B5).
- **UNHCR.**
  - Stocks are by country of asylum.
  - Requests use `cf_type=ISO`, because UNHCR codes differ from ISO3.
  - A "-" is stored as null with a reason; zeros are kept as values.
- **Encoding.** Some ASIS country files (CMR, CAF, CIV, MAR) are Windows-1252, so the adapter falls back to that
  encoding.

### UCDP organized violence (`ucdp-ged`, method `ucdp-ged/1.2.0`, A07)
- **Source.** UCDP API `gedevents` with the token in `FSH_UCDP_TOKEN` (header `x-ucdp-access-token`), asked one
  member State at a time by Gleditsch-Ward code (`Country`), every page. CC BY 4.0; the GED and Candidate
  citations travel in each release's metadata.
- **The first load was wrong, and is replaced (2026-12-17).** Method 1.0.0 listed the 54 codes in one request.
  Its first load (2026-12-16, during UCDP's API maintenance) received events for Gambia, Mali and Senegal only
  (about 1,500 events for 2022-2025, where tens of thousands are expected), and stored zeros for the other 51
  member States. The API's own totals matched what it sent, so the completeness check passed. Method 1.1.0:
  - asks each member State separately, and fails the run if one is refused after others answered;
  - refuses a bundle with events in fewer than 15 member States (a GED chunk) or 8 (a Candidate release), and
    stores nothing: real UCDP data for Africa has events in about 30 member States in any four-year window;
  - counts a year as loaded only if it was stored by the current method version, so the scheduler reloads
    2010-2025 by itself (four years per run) and the rows are updated in place, with revisions where values
    change;
  - while any of a country's rows still comes from 1.0.0, the conflict section shows "being reloaded" and
    no figure.
- **Every admin-1 area (method 1.2.0, 2027-01-01).** 1.1.0 kept each month's ten admin-1 units with most deaths
  (`admin1_top`), so area totals were lower bounds. 1.2.0 keeps every unit with an event (`admin1_units`); the counts are
  the same. The scheduler reloads the history by itself. Until every month of the 12-month window is reloaded, the
  figures of 1.1.0 stay on the page, `areas_complete` is false and the page says the area totals are lower bounds.
- **Releases.**
  - The latest yearly GED (`<yy>.1`, to the end of the previous year) is read from 2010, four years per run.
  - The months after it come from UCDP Candidate: the latest quarterly release (`<yy>.01.<yy>.<mm>`, cumulative
    from January), then each later monthly release (`<yy>.0.<m>`), until one is missing.
  - Monthly releases overlap: an event is kept once, from the latest release that has it.
  - Candidate rows carry the `candidate` flag. They are preliminary: UCDP drops some events, adds others and
    may change code status and deaths. When the yearly release covers those months, the record keys stay the
    same, so changed values are recorded as revisions and unchanged ones simply lose the flag.
  - A new yearly release reloads the whole history, four years at a time.
- **Values.** Per member State and calendar month (by `date_end`, as UCDP's own date filters work):
  - `conflict_events` is the number of events;
  - `conflict_fatalities` is the sum of UCDP best estimates.
  - Every covered month gets a row, and a month with no event is stored as 0. UCDP codes every lethal event of
    organized violence it finds, so 0 is a value, not a gap. Months not yet released have no row.
  - Attributes: low and high estimates, civilian deaths, events and deaths by type of violence, events not yet
    "Clear", events dated only to the month or more widely, events located only to the country, and every
    admin-1 unit with an event.
- **Boundaries (UN practice).**
  - Events coded to Morocco south of 27°40′N are Western Sahara, and are excluded from every country's count.
    So are precisely located events (where_prec ≤ 3) in a cell outside every member State's admin-1 units
    inside the Western Sahara, Halaib triangle, Bir Tawil or Ilemi areas.
  - Each exclusion is a warning in the run's quarantine log, with counts by coded country.
  - Admin-1 attribution uses the CHIRPS v3 zone grid, which is COD-AB admin 1 clipped to the UN polygons. It
    applies to events located to admin 1 or better whose cell is in the coded country. Points on a coast left
    outside the simplified polygons count at country level only.
- **Not a measure of** conflict intensity beyond lethal events: protests, non-lethal violence and displacement
  are not in GED.
- **In Modules 1 and 6** (section *Conflict context* of Module 1 and *Conflict* of Module 6, one component and one answer: `conflict` in `GET /api/v1/food-security/{iso3}/summary`;
  `backend/app/services/conflict.py`). Context only: it is not a measure of food insecurity and no causal link
  is drawn.
  - Windows: the last 12 months stored for the country against the 12 months before. A window with a month not
    stored has no total. Tiles: deaths (best estimate, with the summed low-high estimates), events and civilian
    deaths; the change in deaths is shown by its sign and never called worse or better.
  - A 36-month column chart of deaths (one series, UCDP Candidate months pale with a dashed outline), deaths and
    events by type of violence, and the admin-1 areas by deaths: the first ten, then every
    area in a table that opens.
  - Findings: `conflict_12m` (or `conflict_none`) is always a finding, never a concern; `conflict_candidate` is a
    limitation when some of the 12 months are Candidate data. The country CSV includes the 36 months.

### IOM DTM baseline (`iom-dtm-baseline`, method `iom-dtm-baseline/1.0.0`, A07)
- **Source.** DTM API v3 displacement endpoints (`https://dtmapi.iom.int/v3/displacement/admin0`, `admin1`,
  `country-list`, `operation-list`), key in `FSH_DTM_API_KEY` (header `Ocp-Apim-Subscription-Key`), as IOM's
  `dtmapi` client documents them. One run (scope AFRICA) asks for each member State on DTM's country list, by
  ISO3 (`Admin0Pcode`), reporting dates from 2015. The API gives IDPs present (`numPresentIdpInd`) only: there is
  no returnee figure, so none is stored.
- **Restricted display.** DTM terms forbid redistribution without IOM's written permission. Every value is stored
  `restricted` (flag `restricted_licence_pending`) until the data-sharing licence is recorded:
  `FSH_DTM_PUBLIC_DISPLAY=true` and `FSH_DTM_LICENCE_REFERENCE` set (the flag alone is not enough).
  - Restricted rows are invisible to anonymous users, public API keys and accounts without restricted access in
    the evidence API, profiles, coverage, the availability matrix, the landing page, exports, data requests and
    AI evidence packs.
  - The decision is part of the stored bundle, so the next run after a change is a new release. Existing rows
    follow it in place (`restricted` is refreshed like the other metadata, without a revision).
  - Once public, rows carry the licence reference and IOM's citation ("International Organization for Migration
    (IOM), [month, year], Displacement Tracking Matrix (DTM)") with the endpoint URL.
- **Values.**
  - Only baseline assessments (`assessmentType` BA, or none given) are kept; other types are dropped and
    counted in a warning.
  - v3 rows split one figure by displacement reason and origin. Rows of one operation, unit, round and
    reporting date are summed, with the split kept as attributes. Rows without a figure are flagged
    `incomplete_breakdown`; if none has a figure the record is missing with a reason, never 0.
  - Per member State and per DTM admin-1 unit, only the latest round of each operation is kept (latest
    reporting date, then highest round). Period = the reporting date.
  - Keys are country / unit / operation / reporting date: a later round with the same reporting date revises
    the stored value. Each operation is its own record. Operations in one country may overlap and are never
    summed.
- **Boundaries (UN practice).** Rows coded to Western Sahara are never Morocco's, and they are dropped, as are
  rows for non-members and Moroccan admin-1 rows for Laayoune-Sakia El Hamra or Dakhla-Oued Ed-Dahab. Admin-1 rows for areas of undetermined status (Abyei, Halaib, Bir Tawil, Ilemi) are
  dropped. The admin-0 total, as DTM publishes it, is then marked `includes_undetermined_area`. Each drop is a
  warning in the quarantine log. Admin-1 names and pcodes are DTM's, not matched to other boundary sets.
- **Not comparable with** UNHCR's `idps_unhcr` (IDPs of concern to UNHCR). Field names and the summing of
  breakdown rows are taken from IOM's client and its example output. Check the first live run against DTM's
  published country totals.

## M1 food security and nutrition products (`backend/app/analytics/food_security.py`)
All four are computed from accepted observations. The dashboard computes them on request; `run_product` can
store one as a product run with its inputs. Endpoint: `GET /api/v1/food-security/{iso3}/summary`.

### M1 validity policy (`backend/app/analytics/validity.py`, `m1-validity/1.2.0`, 2026-12-31)
One rule set, read by every component: the map, comparisons, the executive summary, findings, products and
exports. The overview serves it as `validity_policy`, and pages read it from there. It replaces three
conflicting rules:
- the map's "stale after 18 months";
- the products' 548-day recency check;
- the product definition's 18-month text.

- **Acute figures (CH/IPC) apply to their reference period only.** Each assessment has three attributes, never
  merged into one status:
  - *Assessment type:* current analysis or projection.
  - *Validity:*
    - `active`: today falls within the period.
    - `upcoming`: the period has not started.
    - `historical`: a current analysis whose period has ended.
    - `expired_projection`: a projection whose period has ended.
  - *Coverage:*
    - `full`: the source does not flag the analysis partial, and it covers at least 80% of the national
      population.
    - `partial`: flagged `partial_area_coverage`, or under 80%.
    - `unknown`: no national population to compare with.
  - *Change of coverage between two periods (1.2.0):* the class differs and the share moved by more than 5
    percentage points; the class alone when either period has no share (see *Comparability between assessments*).
  - *National population used (1.2.0):* World Bank WDI, for the year in which the middle of the reference period
    falls. With no value for that year, the nearest year held; of two equally near, the earlier. A projection for
    2027 uses the latest year held. Each analysis gives the year as `national_population_year`. Until 1.1.0 every
    analysis was divided by the latest population, which understated the coverage of older ones: Ethiopia's
    May-June 2021 analysis covers 46.1% of the 2021 population, not 42% of the 2025 one. The classes that changed
    are listed in [M1_COVERAGE_CHANGE_2026-12-31.md](M1_COVERAGE_CHANGE_2026-12-31.md).
- **Evidence age.** `evidence_age_days` (days since the period ended) is reported beside each assessment. It
  never decides whether a figure applies.
- **Assessment in force.** `acute_fi_situation` gives `valid_now`: an analysis of the usual area whose period
  is running, a current analysis first, then a projection. It also gives `upcoming`, the next such period to
  start, and `status` (`valid` or `none_valid`).
  - With nothing in force, the latest broadly covered analysis is shown as history, and the executive summary
    says so. For example, Nigeria on 24 December 2026: "No active CH/IPC assessment is loaded in M1. The latest
    broadly covered assessment recorded 27.2 million people in Phase 3 or above during September–December
    2025. A subsequent projection estimated 36.1 million for June–August 2026. Both reference periods have
    ended."
  - The `validity` check fails in that case; the result stays eligible.
  - When the latest current analysis has ended and a projection is in force, the projection heads the acute card of
    the executive summary, labelled as a projection. The ended analysis stays beneath it with its period. The change
    between them is shown only when the populations analysed differ by at most 10%. A current analysis still in force
    always keeps the card.
- **Projection read beside the current analysis** (`projected`): the one in force; else the next to start; an expired
  one only when no later projection is on record. Example: Madagascar on 31 December 2026 reads October 2026 –
  February 2027, not the expired June–September projection.
- **Expired projections forecast nothing.**
  - A projection whose period has ended gives no projected rise or fall. It is never a concern, and the
    executive summary shows no "worse" change for it.
  - It is a limitation (`acute_projection_expired`), and its figure is shown as history.
  - A rise counts as a concern only when the projection's period is running or still to come.
- **Comparisons.**
  - The map, the ranking and the change layer leave out partial-coverage analyses by default. A filter switch
    includes them (`partial=1` in the URL), drawn dashed and marked.
  - A median counts broad-coverage values only (code `full`, written `broad` on the page and in exports), and the page says how many countries it uses and how many it
    leaves out.
  - The coverage (with the share of the national population) is written beside every acute value in the
    ranking.
  - The ranking follows the period filter. Sections 1 and 2 of Module 1 always show the latest
    evidence, and section 1 says so.
- **Other measures** (survey, modelled and FAO series) keep their indicator's freshness: stale after
  `stale_after_days`, expired after `expire_after_days`, counted from the end of the period
  (`app.services.status.freshness`), as before.
- **Periods running past today** (`period_status`, 2027-01-02). A projection still running or to come reads `projection`; a
  CH/IPC analysis of the current situation whose period is running reads `current`; an outlook is as fresh as its issue. Any
  other period ending after today stays `future_dated` ("dated after today"): its basis is not confirmed.
- **Precision.** Shares are kept to 4 decimals in the API and rounded once, for display:
  - one decimal, or two below 0.1%;
  - a positive share under 0.01% reads "<0.01%". Nigeria's 10,277 people in Phase 5 in June–August 2026 are
    0.0047% of the population analysed, previously shown as 0%.

  Series values and confidence bounds are sent as stored, trimmed only of float noise (6 decimals). Before, the
  trend series rounded bounds to 2 decimals and the page rounded them again: Ethiopia's 2024 modelled stunting
  bound of 31.147 showed as 31.2 in the trend table and 31.1 in the profile.

- **Dates (1.1.0).** An analysis published before its period starts does not replace the latest evidence, and a
  projection is never carried into the months between two periods.

### Published releases the Hub does not hold (source notices, `backend/app/services/notices.py`, 2026-12-24)
A published release can exist before a structured file does. `app/registry/source_notices.py` lists such releases
as transcriptions of a public document: rounded figures, periods, scope and links.
- A notice is never data: it enters no series, map, median or finding.
- An M1 country brief quotes the approved notices under *Evidence gaps and limitations*, as published but not held. They
  are frozen in the evidence pack; each figure cites the notice and is marked `source_notice` in the exports. If a
  notice is withdrawn or edited before publication, publishing is refused until the brief is redrafted. If that happens
  later, or its release is loaded as data, the brief shows that an update is available.
- It is public only after a reviewer has compared it with its document and approved it on the page. Any edit changes
  its fingerprint, so it needs a new review.
- `release_gaps` compares the newest listed cycle with the loaded analyses after each Cadre Harmonisé refresh and in
  the System Monitor. Once every period of a notice is loaded, the notice retires and the loaded totals are compared
  with the published, rounded ones.
- "Data held" on the page gives the source file's publication date, the last import and the period covered, apart
  from validity. "No active assessment is loaded in M1" never means that none was published.
- `duplicate_assessments` reports the same analysis loaded from two distributors. IPC's own file on HDX gives
  36,927,543 people for Nigeria in June-August 2026, against 36,120,304 in the FSNWG file the Hub loads, so the two
  are not interchangeable.

### WHO 2030 nutrition targets (`backend/app/registry/nutrition_targets.py`, `who-gnt-2030/1.1.0`)
One versioned definition, read by the indicator dictionary, the API and the page. Stunting: 40% fewer stunted children
than in 2012, read on the number of children and shown beside the SDG 2.2.1 prevalence. Wasting and overweight:
strictly below 5%. Since 1.1.0: anaemia in women 50% and low birthweight 30% lower than in 2012, both read on the
prevalence (WHO/UNICEF paper on extending the targets), and exclusive breastfeeding at 60% or more.

### Kampala CAADP targets (`nutrition_targets.py`, `kampala-caadp-2035/1.0.0`)
Zero hunger (read as undernourishment below 2.5%); stunting, wasting and overweight in children 25% lower, read on the
prevalence; 60% of the population able to afford a healthy diet (read as at most 40% unable).
- **Baseline 2025, end year 2035.** The African Union states no baseline year, and no published results framework that sets
  one was found. This is ECA's reading, decided on 2027-01-02, and the page says so.
- A reduction is read only against a value of 2025 itself, never 2024 or 2026. Until it exists there is no target value and
  the status reads *no status yet*. Wasting needs a survey of 2025.
- An absolute target already met reads *target met* before a later value exists.

### Food consumption and reduced coping (`fao-diem-food-security`, `fao-diem-fs/1.0.0`, 2026-12-24)
FAO DIEM household surveys, aggregated file on HDX (CC BY 4.0): share of households with poor and borderline food
consumption, and the mean reduced Coping Strategies Index with FAO's interval, per surveyed admin-1 or admin-2 unit
and round. `GET /api/v1/food-security/{iso3}/household-surveys` gives the latest round.
- FAO publishes no national figure and the Hub computes none. Households are those of the monitored areas, mostly
  agricultural. Rounds are not compared, because the areas change. Without a round on record, the panel says so, and that
  this is a gap in the evidence, not a sign that food consumption is adequate.
- The file does not explain its group codes. They were checked against the score columns: `fcg_1` (poor) falls and
  `fcg_3` (acceptable) rises with the mean food consumption score.
- A blank group beside published ones is read as no household in it. A unit published twice in one round is refused.
  Under 30 households: `small_sample`.
- FAO's FIES columns are not loaded: they would be read as SDG 2.1.2.

### IPC analyses outside the Cadre Harmonisé (`ipc-hdx-afi`, `ipc-hdx-afi/1.0.0`, 2026-12-24)
IPC national totals and areas since 2021, from its open file on HDX (CC0): 18 member States and the Central African
Republic.
- **One source per country.** Cadre Harmonisé countries are read from the FSNWG file only. The Central African Republic
  is in both: IPC's file is read, and FSNWG's only for periods that ended before IPC's first one.
- **National totals are IPC's own**, not sums of areas, which differ from them by up to about 4%.
- **One correction.** Where phases 1 to 5 add up to over 2% less than the population published as analysed, their sum
  is the population analysed. This applies to one analysis in 338: Sudan, June-September 2026, where the file repeats
  47.5 million beside phases covering 8.3 million. The published number is kept and the load gives a warning.
- **Several analyses of one period:** the latest, unless it covers under half the population of another one.
- **Part of a country.** An analysis covering under half the largest population analysed within a year of it is flagged
  `partial_area_coverage` (Uganda's refugee-hosting areas, Sudan's projections). It never stands for the country. If it
  is the only one in force, the page says so in a separate sentence.
- **Areas.** The file gives people by phase but no official phase, so none is shown. Areas with zeros in every phase
  were not analysed and are left out.
- **Landing map.** Only analyses covering at least 80% of the national population of their own year and ended within 24 months are
  coloured.

### FEWS NET's own assessment (`fewsnet-hdx-classification`, `fewsnet-population-estimates`, 2026-12-25)
FEWS NET is an independent early warning network. Its phases are IPC-compatible, but they are not a Cadre Harmonisé or IPC
result, so they have their own indicators and their own section in M1. No CH/IPC figure, map, product, median, comparison,
ranking or SDG reading uses them.
- **Size of the maps.** Outlines are nearly all of `GET /food-security/{iso3}/fews-net`. They are sent as relative steps on
  the stored grid, so no point moves, and with `?scenario=` only for one map; the page opens with the map whose period
  is running (`shown`) and loads another when the reader chooses it. Without `scenario` every outline is sent.
- **When no CH/IPC assessment is in force** (`acute_fi_situation` has status `none_valid`, or the country has no CH/IPC
  analysis), FEWS NET's own assessment is also shown, under its own name, in three places. With an assessment in force,
  FEWS NET stays in its own section only.
  - *What is shown* (`fews_net` in the country summary, `fews_net_summary`): the highest phase of the current scenario in the
    latest report, its period and whether it has ended, and the population range for the latest month estimated as current.
    That month can differ from the map's (Ethiopia on 31 December 2026: map of October 2026, range of January 2026), so it is
    always named. The range is never reduced to one number. Without a current map, the
    range is shown alone and no phase is stated, as long as its month ended at most 120 days ago (`FEWS_RANGE_RECENT_DAYS`,
    the indicator's own limit for stale): Chad and Sudan on that date, but not Mauritania (2024) or Rwanda (2023).
  - *Executive summary:* the acute card opens with it, labelled IPC-compatible and not a CH/IPC consensus classification.
    The latest CH/IPC analysis stays beneath it with its age and coverage.
  - *Findings:* `fews_net_current` (`fews_net_range` for a range alone), with links to its observations, and the limitation `fews_net_ended` when its period has
    ended. The limitation `acute_none_valid` is kept.
  - *Briefs:* the assessment is frozen in the evidence pack beside the product runs, with its observations. Each figure is
    cited and checked like any other. A later revision of these observations is reported as an update.
- **Phase maps** (`fewsnet-classification/1.0.0`, indicator `fewsnet_highest_phase`): one GeoJSON per country on HDX. One
  observation per country, scenario (current, near term, medium term) and reporting month. Its value is the highest phase
  mapped, which is not the phase of the country; the shapes are in its attributes.
  - Shapes are rounded to 0.02 degree and cut to the UN country outline; borders are the UN lines.
  - Camps and settlements are kept apart from the zones. Parks and unmapped areas carry no phase.
  - The assistance mark means the phase would likely be at least one worse without current or planned food assistance.
  - Maps whose analysis started more than 24 months ago are not loaded. The page shows the latest report only and says
    when a period has ended.
- **Population ranges** (`fewsnet-population/1.0.0`, indicator `fewsnet_phase3plus_range`): people in Phase 3 or above per
  month. The value is the lower end and the range is in `uncertainty`; an open range has no upper end. A month estimated
  twice takes the newer report. A month shows the
  current estimate, or the projection when no current one was published (December 2024 to May 2025, and the months ahead).
- **Failures**: up to 3 files may fail in a run; they are named in a warning and those countries keep their earlier
  figures. With more failures the run is refused.

### Acute food insecurity situation (`acute_fi_situation`)
- **Input.** Cadre Harmonisé and IPC national analyses: people in Phase 3 or above and the population analysed,
  current and projected.
- **Which analysis.** The latest current analysis that covers the usual area. Analyses flagged
  `partial_area_coverage` (for example Nigeria's Jan-May 2026 update, about 2% of the population) are listed
  separately, never shown as the national situation.
- **Projection.** The first full-coverage projection whose period starts after the current one.
- **Shares.** Phase 3+ as a share of the population analysed, plus the population analysed as a share of the
  national population (WDI) of the analysis's own year, so a reader sees how much of the country the analysis
  covers. `national_population` and `national_population_year` in the output are those of the latest current
  analysis. A stored run lists every population observation its analyses used (method 1.2.0).
- **Validity (method 1.1.0).** By the M1 validity policy above. Each output analysis carries
  `assessment_type`, `validity`, `coverage` and `evidence_age_days`, with `status`, `valid_now` and `upcoming`
  beside them. Method 1.0.0 marked a current period stale 548 days after it ended.
- **Phases (since CH adapter 1.1.0, 2026-12-16).** For each analysis, the people in Phases 1 to 5, Phase 3+ and
  Phase 4+, each with its share of the population analysed (`phases`, `phase_share_pct`). Totals are the sums
  over the areas analysed, kept as published: where the source's phase columns do not add up to its population
  analysed, nothing is rescaled. `phases_complete` is false when a phase column is missing.
  *One Phase 3+ figure (2027-01-02):* `phases["3+"]` is the analysis's own total (`phase3plus`), the one in the headline,
  never a second figure summed from Phases 3 to 5; the two differ by rounding in some analyses. Where the total is above
  zero and Phases 3 to 5 are all zero, or more people were analysed and Phases 1 and 2 are both zero, the source gave no
  detail: those phases are null and shown as missing, not as zero (nine analyses of the Central African Republic, 2014 to 2016).
- **Household Catastrophe and area Famine are kept apart.** Phase 5 for people is *Catastrophe*: households
  facing it can be counted in an area of any phase. Phase 5 for an area is *Famine*, an official area
  classification. The output carries both: `phases["5"]` (people in Catastrophe) and `areas_by_phase["5"]` /
  `famine_areas` (areas classified Famine), plus `highest_area_phase` and `areas_analysed`. They are never added
  together or used for each other.
- **Areas.** `GET /api/v1/food-security/{iso3}/areas?situation=&period_start=&period_end=` lists each area of an
  analysis with its admin-1 name, P-code, level, official phase, population analysed and people by phase (404
  when there is no such analysis). The FSNWG file publishes no boundaries, so `boundaries` is null: areas are
  tabled, never mapped. A Hub-drawn area map would need the analysis cell's own boundaries. Admin-1 sums are
  drawn instead (see "M1 subnational (admin-1) view").

### Assessment timeline (`assessment_timeline`)
Every analysis period on record, by system and cycle, with the years in the range that have no current
analysis. Since 1.1.0, each period carries its validity and coverage by the policy above.

**Comparability between assessments (method 1.2.0, 2026-12-17).** A change in Phase 3+ between two analyses
says something about the situation only if both analyses looked at the same areas and the same population.
Each period therefore carries `comparability` against the previous period of the same situation (a current
analysis against the previous current analysis, a projection against the previous projection):
`previous` (its start/end), `areas_common`, `areas_added`, `areas_dropped`, `areas_overlap_pct`, `same_areas`,
`population_change_pct`, `comparable` and `reasons`. An area is identified by its P-code, or by its admin-1 name
and area name where it has none. A period is comparable only when at least 95% of the areas of the two periods
together are common to both (`COMPARABLE_AREA_OVERLAP_PCT`), the population analysed changed by no more than 10%
(`COMPARABLE_POPULATION_CHANGE_PCT`: population growth and revised estimates move it a little every year; a larger
change means a different area or population base) and the coverage did not change.

*Change of coverage (method 1.3.0, 2026-12-31).* `coverage_changed` is given only when the coverage class (full,
partial, unknown) differs from the previous period's and `analysed_share_of_national_pct` moved by more than 5.0
percentage points (`COMPARABLE_COVERAGE_CHANGE_PP`; exactly 5.0 is not a change; the shares compared are the
published ones, with one decimal). A country that steadily covers about 80% would otherwise cross the line between
two periods although its coverage hardly moved. When either period has no share, a different class alone gives
`coverage_changed`. The 80% threshold and each analysis's own class are unaffected.

When a period is not comparable, `reasons` lists `areas_added`, `areas_dropped`, `population_changed` or
`coverage_changed`; the first
period of each situation has `first_period`, and an analysis loaded before its areas were kept has
`areas_unknown`. The counts of added and dropped areas are always reported, also when the overlap is enough. Why
not identical sets: a large analysis adds or drops a few of its hundreds of areas almost every cycle (Nigeria has
about 550), so with identical sets only 1 of Nigeria's 34 periods was comparable; with the 95% overlap, in the
local data on 2026-12-17, Nigeria has 13 comparable periods of 32, Senegal 32 of 36, Cameroon 17 of 19, Burkina
Faso 21 of 32 and Chad 18 of 37. The page shows the reasons rather than hiding a change; a change between periods
that are not comparable is never read as a trend. The other outputs of the timeline are unchanged.

### M1 subnational (admin-1) view (`GET /api/v1/food-security/{iso3}/subnational`, `m1-subnational/1.1.0`)
The CH file publishes analysed areas with their own names and P-codes, and no boundaries. The Hub draws an
analysis at admin 1 only, as the sum of the areas it can place, and says what it cannot place
(`backend/app/analytics/subnational.py`, `backend/app/services/subnational.py`).
- **Boundaries.** OCHA COD-AB global admin 1 (HDX `cod-ab-global`, CC BY-IGO), for the 19 countries with CH or
  IPC areas. Each unit is clipped to its country's UN BNDA_simplified polygon, so no unit crosses a UN border,
  Western Sahara and the undetermined areas are in no unit, and the country outline stays the UN one. The units of
  a country are simplified together (coverage simplification, 0.02 degree, as the country fills), so neighbours
  keep one shared edge. Paths use the projection of `frontend/lib/geo/africa.json` exactly (equirectangular, 10
  px per degree, origin 26W 38.5N, 0.1 px), so they overlay the country map; country borders are still drawn
  from the UN lines on top, never from these polygons. Built by `scripts/build_admin1_map.py` into
  `backend/app/registry/data/admin1/admin1_ch.json` (281 KB, 297 units), which records source, licence, the
  COD-AB version and date of validity per country and the projection. The response carries the UN map
  disclaimer.
- **Crosswalk (CH admin 1 to COD-AB admin 1).** By verified identifiers, never by similarity: (1) a unit whose
  extent changed after the CH areas were defined is refused (`BOUNDARY_CHANGES`); (2) an explicit override,
  each with its reason (`NAME_OVERRIDES`); (3) the P-code candidate: CH codes are country 2 letters and a 2-digit
  admin 1 (`NG08...` gives `NGA.008`), kept only when the normalized names agree; (4) where the two numberings
  differ, the exact normalized name, when it designates one COD-AB unit of the country (COD-AB's own names in
  its other languages count: Tombouctou for Timbuktu); (5) otherwise unmatched, with the reason
  (`pcode_name_mismatch`, `no_boundary_unit`, `ambiguous_name`, `boundary_changed`, `no_admin1_name`).
  Normalized names are casefolded, without accents, without the words state, region, province, prefecture and
  district, and without hyphens, apostrophes and spaces. An admin 1 that stays unmatched can still be placed
  through its first subdivisions (level `adm1_5`) when they are themselves COD-AB units by the same rule
  (Nouakchott Nord, Ouest and Sud, analysed under one CH "Nouakchott").
- **Overrides (2026-12-17).** Mauritania: Guidimakha = Guidimagha (MRT.010), Hodh Ech Chargi = Hodh Chargui
  (MRT.001), spellings. Sierra Leone: Western = Western Area (SLE.005). The Gambia: the CH names the eight LGAs
  (Banjul, Basse, Brikama, Janjanbureh, Kanifing, Kerewan, Kuntaur, Mansa Konko), COD-AB the same units by their
  region names (GMB.001 to GMB.008, the P-code numbers agree).
- **Boundary changes refused at admin 1.** Burkina Faso (COD-AB holds the 17 regions of the 2025 reform; the CH
  uses the 13 former regions). Mali (COD-AB holds the 2023 regions; the former Kayes, Koulikoro, Sikasso,
  Segou, Mopti, Tombouctou and Gao lost Nioro, Kita, Dioila, Nara, Bougouni, Koutiala, San, Douentza, Bandiagara,
  Taoudenni and Menaka). Both are now placed one level down (below). Central African Republic (the CH's Mambere-Kadei,
  Ouham Pende and Ouham predate Mambere, Lim-Pende and Ouham-Fafa). Ghana (an analysis that still lists Brong
  Ahafo uses the regions before 2019, so Northern, Volta and Western are not placed for it).
- **Redrawn regions: Mali and Burkina Faso (2026-12-19, `m1-subnational/1.1.0`).** The CH still names the former
  regions, but its areas are the former cercles (Mali) and provinces (Burkina Faso). Each such area is placed in
  the new region that wholly contains it, from a table built offline (`scripts/build_reform_crosswalk.py`,
  `registry/data/admin1/reform_crosswalk.json`), before the admin-1 crosswalk:
  - *Inputs.* COD-AB per country (HDX `cod-ab-mli` v1 valid from 2025-09-04, `cod-ab-bfa` v1 valid from
    2025-08-01; CC BY-IGO): the new regions and their small units (Mali's 160 new cercles, Burkina Faso's 351
    communes). geoBoundaries gbOpen ADM2 (2017; Mali from DNCT, DNP and OCHA; Burkina Faso from the World Bank;
    CC BY 4.0): the 50 former cercles and 45 former provinces.
  - *Test.* Each new small unit is placed in the former unit containing a point inside it. A former unit is
    nested when all its small units carry one region and at least 90% of its area lies there (a check on the
    two sets' different line work). Dire, which holds no small unit's inner point, is placed on area alone
    (100% in Timbuktu; the rule asks for 98%).
  - *Result.* Burkina Faso: all 45 provinces nest (the 2025 regions are made of whole provinces), plus four
    sub-areas named by inspection (the urban parts of Kadiogo and Houet in 2022; Yagha without Sebba, and Sebba,
    in 2023). Mali: 46 of 50 cercles nest, plus Taoudenit (the region, listed as one area since 2021) and the two
    parts of Koro (2021). Four cercles were split by the reform and are never apportioned: Bla (Yangasso went to
    San), Kati (Ouelessebougou to Bougouni), Tenenkou (Nampala to Segou) and Tombouctou (its north is
    Taoudenni). Tombouctou is placed in Timbuktu only for analyses that list Taoudenit apart; before 2021 it is
    split.
  - *Display.* A split area is counted as not placed (`split_areas`), and each region it touches carries
    `incomplete_areas` and a dotted outline. In the latest Mali analyses, Kati, Tenenkou and Bla hold about
    2.5 million of 25.6 million people analysed, so Koulikoro, Segou, Mopti, Bougouni and San are incomplete.
    Whole-region rows (level adm1) are never placed this way: a former region is not a new one.
  - *Check.* Placed plus special-group populations equal the population analysed in every Burkina Faso
    analysis, including the 2022 ones that list Kadiogo beside its urban part (disjoint parts).
- **Result (local data, 2026-12-19).** All CH admin-1 names matched in Benin, Cameroon, Cabo Verde, Cote
  d'Ivoire, Guinea, Guinea-Bissau, Liberia, Niger, Nigeria, Senegal, Togo, Chad, Sierra Leone, The Gambia and
  Ghana (Brong Ahafo excepted); Mauritania 12 of 13 (Nouakchott through its wilayas); CAR 14 of 17. Mali: all
  20 regions have a value, five of them incomplete; Burkina Faso: all 17 regions, every area placed.
- **Aggregation.** Per analysis and unit: the people in each phase and the population, summed over the areas
  placed in the unit; areas without a population are left out and counted (`areas_without_population`); shares
  are 100 x people / population, to 4 decimals (`share_phase3plus_pct`, `phase_share_pct` for 1 to 5, 3+ and 4+).
  This is computed by the Hub from the areas' figures and labelled so: CH classifies areas, not admin-1 units,
  and `highest_area_phase` (the highest official area phase in the unit) is context only. `whole_admin1_row`
  says the CH analysed the unit as one area; `possible_overlap` flags a whole-unit row next to rows inside it.
  `partial_admin1` is true when the unit has no whole-unit row and its population analysed is under half
  (`PARTIAL_ADMIN1_SHARE`) of its median over the country's analyses. Each analysis carries the same validity,
  coverage and `in_force` annotation as the summary (M1 validity policy), its unplaced areas and population
  (`unmatched_areas`, `unmatched_population`) and the admin-1 names refused for a boundary change.
- **Special population groups.** Internally displaced people, refugees, returnees, camps and sites are analysed
  by the CH beside the areas that host them, so adding them to an admin-1 sum would count people twice and draw
  a group as a territory. An area is a special group when its accent-folded name or code contains IDP(s), PDI,
  deplace(s), refug..., returnee(s), retourne(s), rapatrie(s), camp(s), site(s), host communit... or communaute(s)
  hote(s) as a word, or when it is listed in `SPECIAL_NAMES` (Sayam Forage, a refugee camp in Diffa). Found on
  2026-12-17: Nigeria (IDP sites by LGA and state, codes `_IDP`/`_IDPs`; refugees in Benue, Cross River, Taraba),
  Burkina Faso (provincial IDP groups, `_IDP`), Chad (old and new refugees, returnees and IDPs per region),
  Mauritania (Mbera camp refugees and refugees out of camp, one of them with a geographic-looking code, MR0709),
  Niger (Abala, Mangaize, Taberey Berey and Sayam Forage camps), CAR (Birao camp). Urban/rural and
  accessible/limited-access splits are places and stay in the sums. Special groups are returned apart
  (`special_groups`: name, admin 1, code, group, population, people by phase, official phase) and are never
  combined with IOM DTM displacement figures.
- **Empty answers.** A country without areas or without boundaries returns 200 with no units, no analyses and a
  `reason`. The response is cached ten minutes per data fingerprint; the geometry once per process.
- **Limitations.** Areas below admin 1 (CH admin 2 and 3) are not drawn: the Hub holds no boundary set carrying
  the CH area codes, and COD-AB admin-2 codes are not the CH ones. Three CAR prefectures stay refused until the
  CH adopts the new units or a verified admin-2 crosswalk exists (as built for Mali and Burkina Faso). Areas
  without an admin-1 name (17 CAR rows) are counted,
  not placed.

### Readiness of the M1 products (`GET /api/v1/modules/M1`)
M1 results are computed on request and never persisted, so counting persisted runs always showed "no eligible
result". Readiness now evaluates each product for every member State, as the dashboard does
(`evaluate_products`), and gives, per product:
- the time of the last calculation;
- how many countries are eligible or not, out of those with any input;
- the checks that failed, with the number of countries;
- the reasons for each ineligible country;
- the method version and the validity policy;
- the input datasets, with their releases and latest retrieval;
- the review status: "not reviewed" until a country brief is published (see *M1 country briefs*);
- the publication status: the number of current M1 country brief publications, else "not published".

All rows are loaded in one query, and the result is kept per day and data fingerprint, so a new load or a
revision recalculates it. Products whose runs are persisted report the same fields from their runs.

### M1 country briefs: review and publication (`food_security_situation`, 2026-12-18)
The dashboard computes M1 results on request and never reviews them. A result is reviewed only in a country
brief, which follows the same rules as the M3 and M4 briefs (*Evidence packs and draft briefs*, review and
publication in `services/review.py`).
- **Preparing.** An analyst calls `POST /api/v1/food-security/{iso3}/brief` (button in section 7 of the M1
  page). The four M1 products are persisted as runs with their inputs, frozen into one evidence pack and drafted
  by the deterministic template. A country where no product is eligible is refused (422): there is nothing to
  review. Ineligible products are kept in the pack and listed under evidence gaps.
- **Template.** Findings, each figure cited to the pack:
  - the current CH/IPC analysis and the projection (people and share in Phase 3 or above, the population
    analysed, Phase 4 or above, the share of the national population covered, areas in Phases 4 and 5), each
    with its cycle, its reference period and its validity in words ("reference period ended", "projection period
    ended", "in force", "not started yet");
  - the change in Phase 3+ share against the previous current analysis, only when the two are comparable (M1
    comparability rule); otherwise a gap says why no change is stated;
  - each nutrition, food-access and diet-cost series with its period and evidence type, and the value about
    five years earlier; FAO values below the reporting threshold read "below 2.5%";
  - the measures side by side for the latest year of each, as context only.

  Gaps: no analysis in force today, later partial-coverage analyses (never national figures), ineligible
  products. Assumptions: the products' interpretation and comparison rules.
- **Language rule.** An M1 brief may name FAO's published healthy-diet measures (cost of a healthy diet and the
  share unable to afford one): a sentence that cites one of them, and the methods and sources lists (the FAO
  dataset is called "Cost and Affordability of a Healthy Diet"), pass. Any other affordability wording fails the
  claim check as in the M3 briefs.
- **Where it shows.** Drafts and briefs in review are internal (`GET /api/v1/food-security/{iso3}/briefs` lists
  every state for analysts, published briefs only for others). The country summary carries the latest published
  brief (`brief`); the M1 page shows it, or says the figures on the page are not reviewed. Readiness counts the
  published briefs (stage "published").

### M1 policy briefs (`m1-policy-brief/1.0.0`, 2026-12-30)
A policy brief answers one decision question for one country. It is an M1 country brief with a framed decision, so its
evidence, claim check, review and publication follow the rules above; what follows is added. The property protected is
that the brief never says more than its evidence. Code: `registry/policy_briefs.py` (plans, checklist),
`services/policy_brief.py` (rules), `services/brief_checks.py` (checks); page: `components/policy/`.
- **Decide first.** Question, owner, purpose and "why now" are stored before any evidence is read. Owner, purpose and
  "why now" are optional for the public edition and for a look back at a past period.
- **Ready-made answers.** Every field of the decision is a list with "Write my own…" (`registry/policy_options.py`, English
  and French). Only questions the brief can answer are listed: M1 measures the national situation, not causes, the effect
  of a programme, or which district comes first. Each question names the evidence it needs; where M1 lacks it for the
  country the question is greyed with the reason. `GET /food-security/{iso3}/policy-evidence` gives the kinds of evidence
  held and their periods, never a figure, so the decision still comes before the evidence. "Recent" acute analysis: ended
  at most 183 days ago, as in the checks. Lists of reasons ("why now") are not checked against the country: the author
  chooses what is true.
- **Purpose of the edition.** A decision now, preparing for the coming season, a plan or budget: same rules. Only a look
  back at a past period relaxes them.
- **Evidence plan.** Each subject (acute response, nutrition, healthy diets, long-term food insecurity, overall situation,
  monitoring and data) ranks the four M1
  products as required, strongly recommended or optional. Lowering a required one needs a written reason.
- **Frozen evidence.** One hashed pack; a product without a result is a named gap. The pack also freezes the comparison
  with the previous published brief on the same country and subject. Only like is compared with like: the same unit,
  source and evidence type, and CH/IPC analyses that are comparable. Otherwise the brief says "not compared" and why.
- **Judgment.** Implications and up to eight recommendations are written by people. A recommendation may cite only
  figures that the findings or implications present. AI may suggest text: it fills unsaved boxes, and a suggestion that
  fails its check is left out with the reason. Adopted recommendations stay marked as suggested by AI. Implications and
  recommendations are separate steps and are saved separately.
- **Corrections by AI.** For a check that a change of wording can settle, AI proposes complete new texts for the parts
  concerned. The server first tries them on the brief: a text that would make any check worse is left out with the reason, and
  the checks still open afterwards are named. The author sees each correction beside the present text, may change it, and
  accepts it; only then is a version saved (`ai_fix`, with the request and the checks on record). Checks on the evidence or
  its age offer a rebuild instead. A waived product and a part larger than its whole have no automatic correction.
- **Rebuild.** New evidence keeps the judgment and moves its citations to the same measures in the new pack.
- **Checks.** About 21, each pass, attention or to fix, with its section and what to do: figures, gaps, wording (Famine
  only where areas are classified, projections worded as projected, an ended period not called current, "most" only above
  half, shares of the population analysed, causes), framing, parts within wholes, and the age of the evidence (attention
  after 45 days, to fix after 75). When the last acute period has ended, the implications must say so (attention until
  they do); more than 183 days after its end no wording helps. "Most" is a majority only: "the most recent analysis" passes.
- **Sign-off and clearance.** The author confirms every section of one content hash; any edit voids it. The reviewer
  approves each section, answers a 12-point checklist, judges each product, and then authorizes the release separately.
  A brief cleared by its author says so in every edition.
- **Editions.** One-page note (its length measured on the PDF), summary, full technical brief and public edition, stored
  together at publication. A cleared brief that fails checks added later keeps its clearance and says which.

### Child nutrition by population group (`GET /api/v1/food-security/{iso3}/nutrition-groups`, 2026-12-19)
- **What.** Per measure (stunting, wasting, overweight), one survey's national total and its groups by sex,
  age band (since 2026-12-21), residence, household wealth and mother's education; and the JME modelled series by sex for its latest year.
- **Which survey.** The latest survey that gives sex, residence and wealth together; else the latest survey with
  any breakdown. Later surveys with fewer breakdowns are counted (their totals are in the trend chart). Nigeria
  shows its 2018 DHS, not the 2021 food consumption survey, which gives boys and girls only.
- **Rule.** Groups are compared within the survey only, never across surveys or with the modelled series; the
  95% intervals are shown, and groups whose intervals overlap may not differ. The page shows a table, with a
  bar per group for reading.
- **Age bands.** They compare children of different ages in one survey, not the same children as they grow, and
  are 6 or 12 months wide; the page says so. The profile differs by country: stunting is lowest before 12
  months and peaks at 24-35 months in Nigeria (DHS 2018: 18.7% at 0-5, 47.2% at 24-35), Mali, Ethiopia and
  Kenya, at 12-23 months in Burkina Faso; wasting peaks at 6-11 months in Nigeria, Mali and Burkina Faso, but not
  in Kenya or Ethiopia. Read each country's own rows.

### Nutrition and diet profile (`nutrition_diet_profile`)
- **Rows.** Stunting, wasting and overweight under 5 (survey and JME-modelled series on separate rows),
  undernourishment, FIES moderate-or-severe and severe, healthy-diet cost and the share unable to afford it.
- **Earlier value.** The same dataset and window length about five years before, when there is one.
- **Eligibility.** Needs a nutrition value and a food-access or diet-cost value.

### Measures side by side (`source_comparison`)
- **Table.** Phase 3+ share (CH/IPC), FIES moderate-or-severe and severe, undernourishment and healthy-diet
  unaffordability, over the six years ending at the latest year with data.
- **Placement in time.** A FAO 3-year average sits on its middle year (2021-2023 → 2022). CH/IPC shows the year's
  latest full-coverage current analysis.
- **Rule.** The measures answer different questions over different populations and periods. They are shown
  together for context only: never averaged, reconciled or ranked. Partial-coverage CH/IPC analyses are left out.
- **Eligibility.** Needs at least two measures with values.

### M1 dashboard: cross-country view and key findings
- **Endpoints.** `GET /api/v1/food-security/overview` returns every member State's series for the 13 M1 measures
  (compact points) and its CH/IPC analyses, with each measure's map classes and their basis. `GET
  /api/v1/food-security/{iso3}/summary` adds the country's full series and its findings. Its `group` parameter has no effect
  since 2027-01 (an unknown id is still a 404).
- **Scope and order of the page** (2027-01). Module 1 shows outcomes in people only, in seven sections: situation now, acute
  food insecurity (with FEWS NET's current assessment and FAO's household surveys), chronic hunger and food access, nutrition,
  latest status map, progress to targets, interpretation with data and methods. Conflict, the cost of a healthy diet, the
  outlooks and the comparison each leave one figure and a link (`LinkedModules.tsx`). The anchors of the earlier sections
  still land on the section or line that replaced them, and the earlier URL parameters still work. The map gives each
  country's latest value with its period and validity, listed by name: no rank and no median.
- **Map classes.** Child nutrition uses the WHO-UNICEF prevalence thresholds (de Onis et al. 2019);
  undernourishment uses the FAO Hunger Map classes, its two lowest merged. Every other measure uses the Hub's
  fixed bands, and the legend says so. Hatched means no accepted value.
- **Which value a country shows.** "Latest available" is each country's own latest point; a chosen year shows
  only points of that year. For CH/IPC, the latest analysis of the chosen type, not of partial coverage unless
  the reader includes those (validity policy above).
- **Comparison between countries** (`compareGroup` in `frontend/lib/m1.ts`, used by Module 8; Module 1 only says how many countries it can compare).
  One function gives the ranking, the median and the countries left out, each with its reason.
  - CH/IPC: only analyses whose reference period ended within the last 18 months, or 12 for a stricter comparison
    (`win=12` in the URL), counted back from the date of the data; a period running or to come is inside. Full-coverage
    values only in the median. The small CH/IPC map follows the same window.
  - Other measures keep the five-year rule: a value over five years older than the newest in the group is shown, and is not
    counted in the median. An 18-month window would remove nearly every child survey.
  - A median needs at least three values. With a year chosen, every value is that year's and the window does not apply.
  - Module 8 also sets the chosen country beside the median of its group on every measure. The difference is stated, never
    called better or worse.
  - The median is computed here only. The findings of Module 1 no longer use one.
- **Module 1 data in other modules** (2027-01-01). Module 3 shows the cost and affordability of a healthy diet, Module 6
  conflict, Module 7 the CH/IPC projections and FEWS NET's scenarios, and Module 8 the comparison. They read the same
  answers as Module 1 (`summary`, `fews-net`, `overview`), so a figure shown in two modules is computed once. The indicator
  `healthy_diet_cost_ppp` belongs to Module 3.
- **Findings** (`key_findings`, deterministic rules, no model, no generated text: the page words each coded item
  in EN or FR). Outcomes in people only: none on conflict, on the cost of a healthy diet or on a group median.
  - *Findings:*
    - the CH/IPC analysis in force (`acute_current`), or the latest broadly covered one, as history
      (`acute_latest`);
    - once that analysis has ended, a projection in force that differs from it by less than 10%
      (`acute_projected_similar`);
    - a prevalence 2 points or more lower than about five years earlier in the same series.
  - *Concerns:*
    - a projection in force or to come at least 10% above the current Phase 3+ population;
    - a prevalence 2 points or more higher in the same series;
    - child nutrition in the WHO-UNICEF high or very high class.
  - *Limitations:*
    - no CH/IPC assessment in force (`acute_none_valid`);
    - an expired projection (`acute_projection_expired`);
    - an analysis covering under 80% of the national population, or later partial analyses;
    - a survey more than five years old, said once per survey (the name the source gives it) for all the measures it gave;
    - values FAO reports only below a threshold;
    - measures with no value.
- **Situation map layers.** Every layer is drawn per member State on the UN polygons, with the UN disclaimer on
  the map and on its PNG and PDF exports, and a table of the same values under it.
  - *Order of authority.* The acute layers are listed in this order:
    1. Official subnational phases: not drawn, because the sources publish no area boundaries.
    2. *Share in a phase*: choropleth on the Hub's fixed bands. The default layer, read for the national
       situation.
    3. *People in a phase*: graduated circles, area proportional to people, for Phases 1-5, 3+ or 4+.
    4. *Most severe area phase*: context only.
  - *Most severe area phase (context only):* the country takes the most severe official phase of any area it
    analysed, in the IPC colours. The tooltip gives the count of areas per phase. It is not the country's phase.
    Nigeria, September–December 2025, had 483, 88 and 4 areas in Phases 2, 3 and 4, and the whole country
    showed Emergency. So the layer carries a permanent warning: on the page, in the tooltip, at the top of the
    PNG and PDF export notes, and in its CSV. It is a summary of official area classifications, never an area
    map (see *Areas*).
  - *Measures:* undernourishment, FIES moderate-or-severe and severe, stunting, wasting, adult obesity, healthy-diet
    unaffordability and cost, on the classes above.
  - *Change over time:* the indicator chosen in the filters, between the year shown and a comparison year, each
    country's own values, on a diverging scale with a grey "little change" class (percentage points: under 1 /
    5 or more; people: under 10% / 50% or more; PPP dollars: under 0.1 / 0.5 or more). A country needs a value
    in both periods.
  - *Assessment coverage:* one of
    - an assessment of the usual population in force (period running or to come);
    - the latest assessment's period has ended;
    - analyses of part of the population only;
    - projection only;
    - none loaded: countries in neither the Cadre Harmonisé nor the IPC file. This is a gap in the
      Hub, not an absence of food insecurity.
  - *Controls:* current or projected, a year slider (each country's latest at the right end), a comparison year
    with the two periods side by side, and a source and validity note per layer.
- **Cache and size.** The overview is built from one query and cached for ten minutes per process and data
  fingerprint (database, row count, last ingestion run), so a new load is never hidden. API responses over 1 KB
  are gzip-compressed (the overview is about 500 KB of JSON, 45 KB compressed).

### M1 dashboard: views added on 2026-12-17 (frontend, `frontend/lib/m1.ts`)
- **Change and significance are two lines.** Each summary card shows the direction of change (worse, better,
  little change) and, on its own line, whether it is beyond the published uncertainty:
  - *beyond the uncertainty* only when both values carry an interval and the two intervals do not overlap;
  - *within the uncertainty* when they overlap;
  - *not tested* when either value has no interval. Non-overlap is a conservative reading, not a formal test.
- **Reference period and expiry.** Every card and acute value names its reference period; acute assessments add
  the days since the period ended (or until it ends), counted from the overview's `as_of` date.
- **Population-weighted group estimates.** Only where every value is a share of one population, and only in a
  year where the countries with a value hold at least 80% of the group's share of that population:
  - PoU, FIES moderate or severe, FIES severe and healthy diet unaffordable (shares of the whole population):
    weighted by each country's latest total population (World Bank WDI `population_total`, served in the overview
    as `population`).
  - Modelled stunting and overweight (shares of children under five, one JME estimate per country and year,
    since 2026-12-21): weighted by the under-five population of the same year (`population_under5`, served by
    year). A year with no under-five population yet is weighted by the latest earlier year, at most two years
    back, and the chart names the weight year (2024 is weighted by 2023 today).
  - Not computed for survey stunting, wasting and overweight (surveys fall in different years by country, so each
    year would average a different set of countries; the JME publishes regional wasting from its own model),
    CH/IPC (analyses cover different areas and periods) or the diet cost (a price, not a share). Elsewhere the
    group line is the median, labelled as such.
  - Checked on 2026-12-21 against UNICEF's own figures for the ECA groups (`SDGRC_ECA_*` in the NUTRITION
    dataflow): stunting 2012 and 2024 within 0.15 points for every group with a UNICEF figure, except ECOWAS
    (UNICEF counts 12 members after the withdrawals of Burkina Faso, Mali and Niger; without them the Hub gets 29.37
    against 29.34; the Hub keeps the ECAStats snapshot of 15 and its note) and mineral-rich (membership differs:
    32.85 against 32.07). Overweight 2024 agrees within 0.15 except where North Africa is included: UNICEF's
    regional figure (8.3 for North Africa, 9.3 for AMU) is lower than the weighted mean of its own published
    country estimates (9.1, 11.6); UNICEF's regional figures are dated April 2026, later than the March 2025
    country estimates the Hub holds. Africa 2024: stunting 30.2 (UNICEF 30.3), overweight 4.6 (4.5).
- **Country × year heatmap, regional trends, scatter, small multiple maps.** Each uses the map's classes; the
  scatter pairs each country's latest value of a food-access and a nutrition measure (the two periods can differ)
  and states it shows an association, not a cause. Every map keeps the UN disclaimer; every chart has a table.
- **SDG 2 progress.** The global nutrition targets for 2030 as WHO adopted them (WHA78, 2025; 2012 baseline), and
  SDG 2.1 (corrected on 2026-12-23: the Hub had used the 2019 WHO-UNICEF discussion paper's −50% and <3%):
  - 2.1.1 undernourishment below 2.5% (FAO reports lower values as "<2.5"), baseline 2015;
  - 2.2.1 stunting: a 40% reduction in the *number* of stunted children under five from 2012, read against the
    JME modelled numbers with their 95% bounds (a baseline of 100,000 gives 60,000). A country whose prevalence
    falls while its child population grows can stay off track. A country without JME numbers reads
    *insufficient data*: the prevalence is never used in their place;
  - 2.2.2 wasting and overweight: reduce and maintain below 5%, baseline 2012. "Below" is strict: 5.0% does not
    meet it.
  - Status: *target met* (the latest value meets the target), *target met, but worsening* (met, and 0.5 points or more worse
    than the baseline: Ethiopia's overweight), *on track* (on or better than the required path for its
    year), *off track*, or *insufficient data* (no baseline and later point, a survey past its indicator's stale age, or any
    value past its expiry: low birthweight ends in 2020). The required path, a straight line
    from the baseline to the target in 2030, is a Hub method. Every status carries the year of the observation it
    rests on. Where the latest value's 95% interval contains the target, the page says the status rests on the
    point estimate (Ethiopia's 2024 overweight, 3.3% [2.0–5.6]); a met target says one estimate does not show the
    level has been maintained; a survey series past its indicator's stale age (Ethiopia's 2019 wasting survey)
    gives no status since 2027-01-02. A reading of the series, not
    an official SDG assessment.
- **Acute evidence counts.** Every acute map layer states, for the comparison group,
  how many countries have CH/IPC assessments (usable as history), how many the map shows by default (full
  coverage, or partial ones when included) and how many have an assessment whose reference period covers the
  as-of date. An expired or missing assessment is never shown as a zero. In the definitions table (section 7),
  acute measures read "applies during its published reference period" (the validity policy); the registry's day
  cutoffs are shown for the other measures only, as data age.
- **Map tools.** Zoom (buttons, Ctrl or Cmd and the wheel), drag to pan, reset, zoom to the selected country, and
  a second indicator beside the first, each map on its own classes. A coverage warning names how many member
  States have no value for the layer and period.
- **Relief basemap (optional, off by default).** Natural Earth GRAY_50M_SR grey shaded relief (1:50m, public
  domain), cropped to the map frame at 20 px per degree, masked to land with the UN polygons and stretched so flat
  land is white; drawn with a multiply blend over the fills, so a fill keeps its class colour on flat ground. It
  carries no borders or names: the UN lines stay the only borders. Built by `backend/scripts/build_relief.py`
  into `frontend/public/relief/`; credited on the map and in exports.
- **Phase history and phase changes.** 100% stacked columns of the population analysed by phase (last 16
  assessments drawn, the table lists all), and the percentage-point change per phase between consecutive
  assessments of the same type, each with the comparability check (above).

### FAOSTAT food security and diet cost (`faostat-bulk-fs`, `faostat-bulk-cahd`)
- **Files.** FAOSTAT bulk downloads (no account): Food Security indicators (Africa) and Cost and Affordability
  of a Healthy Diet (latest release only).
- **Flags.** A and X are official values; E is a modelled estimate. O, L and Q are stored as missing, with
  the reason.
- **Thresholds.** FAO publishes small values as "<2.5" or "<0.1". These are stored as the threshold, flagged
  `below_threshold`, and displayed as "below 2.5", never as 2.5.
- **FIES.** The published confidence bounds are kept with each value.
- **Numbers of people** (adapter 1.1.0, 2027-01-02). The number is the source's own (millions × 1,000,000), never computed
  from the share and a population. Module 1 shows it beside a share only when both are of the same period (`peopleAt`).
  Wasting has a share only. Numbers of undernourished, of FIES moderate or severe and of CH/IPC Phase 3+ are never added up;
  severe is already counted in moderate or severe.
- **FIES by sex.** Shares and numbers for adult women and adult men have their own indicator ids (`*_by_sex`, `attrs.group`
  F or M). The two numbers do not add up to the national one, which counts children too. The page says that one sex is more
  affected only when the two published intervals do not overlap (`sexGap`).
- **Adult obesity.** Share and number of adults aged 18 or more, one value per calendar year: WHO estimates that FAO
  republishes (flag X), without an interval in this file. Map classes are the Hub's fixed bands (5, 10, 20 and 30%). No finding
  is drawn from it: the findings keep to the measures listed above. The terms of the WHO figures are to be confirmed.
- **Licence.** CC BY 4.0 (FAO statistical databases).

### Women's anaemia, infant feeding and low birthweight (`unicef-women-infant-nutrition`, adapter `unicef-feeding/1.0.0`)
- **Files.** UNICEF SDMX, national totals only: anaemia in women 15-49 (WHO model, 2000-2023), low birthweight (UNICEF-WHO
  model, 2000-2020), and surveys of exclusive breastfeeding (0-5 months), minimum dietary diversity and minimum acceptable
  diet (6-23 months). The number of women with anaemia comes from WHO GHO (thousands x 1,000), since UNICEF has none.
- **Two surveys in one year.** Only the one UNICEF marks as preferred (`DATA_SOURCE_PRIORITY` 1) is stored; the number left
  out is a warning of the load.
- **WHO check on anaemia.** WHO's own share for the same country and year is kept in `attrs.who_value`. A difference of 0.1
  point or more is flagged `who_differs`, and the page gives both figures. Where only WHO has a value it is used and
  flagged `who_fallback`. When WHO cannot be reached the page says that no check was made. On 2027-01-02 all 1,296 values agreed.
- **Direction.** For breastfeeding and the two diet indicators a higher value is better (`worse: "down"`): a rise reads as an
  improvement and the darkest map class marks the lowest values.
- **Map classes.** The Hub's fixed bands for all five. WHO's public health classes for anaemia are 5, 20 and 40%; the Hub adds 30%.
- **Findings.** No trend or level finding is drawn from these indicators. An old survey and a missing value are stated as
  limitations, as for the others.
- **Validity.** The general rules: low birthweight, which ends in 2020, is shown as out of date.
- **Terms.** UNICEF's reuse terms and the WHO terms are to be confirmed.

## Unit standardization (`backend/app/pipeline/units.py`)
- Mass → per kg (G, KG, MT/TON, LB); volume → per L (ML, L, GALLON); counts kept per unit/head/bunch.
- `"100 KG"` price 8600 → 86 per kg; the transformation text is stored on every observation.
- Unrecognized units keep the original value; the standardized value is `null` with a reason.
- `Day` → wage per day (indicator `wage_rate`); `USD/LCU` → `exchange_rate`, interpreted as local
  currency per USD and flagged `direction_assumed` until confirmed with WFP documentation.

## Re-processing an unchanged snapshot
A snapshot with the same checksum as the last accepted one is normally skipped (`no_change`). It is processed
again when any of its stored observations carries an older `method_version` than the adapter's: a new adapter
method then reaches existing records without a new download. Values that did not change are not revisions; their
flags and attributes are refreshed in place (`metadata_refreshed`). First use: CH adapter 1.1.0 (areas and phases)
on 2026-12-16.

## Freshness
Computed at read time from the indicator's `stale_after_days` / `expire_after_days` and the
observation's period end (for a seasonal outlook, from its issue month): `current`, `stale`, `expired`, or `unknown`. Expired evidence stays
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

## Map boundaries
Every map (landing explorer, `/countries`, profiles, `/baseline`, commodity pages, overview) draws the same
geometry, `frontend/lib/geo/africa.json`, through one component (`frontend/components/map/UnBoundaries.tsx`).
- **Source**: UN Geospatial. Country areas from BNDA_simplified "current" (Google Earth Engine
  `UN/Geodata/BNDA_simplified/current`); border lines from BNDL_simplified (public UN ArcGIS service), each
  segment with the type the UN gives it. Fetched and validated on 2026-12-14: 55 units (54 member States and
  Western Sahara), 3 areas of undetermined status, 153 segments in the frame.
- **Licence**: non-commercial use, credit to the United Nations, depiction in line with UN policy. Every map
  carries the UN disclaimer verbatim and credits UN Geospatial.
- **Rules**: borders are drawn from the UN lines (solid international, dashed undetermined, dash-dot special),
  never from polygon edges; country polygons are fills only. Western Sahara is its own unit and never part of
  Morocco. The Halaib Triangle, Bir Tawil and the Ilemi area are attributed to no country. Only segments with an
  African side are drawn. The UN data types every African segment international or undetermined (Western
  Sahara's borders included); the map follows it and does not restyle any line.
- **Simplification**: lines keep every UN vertex (projected to 10 px per degree, rounded to 0.1 px). Fills are
  lightened by 0.02 degrees, which the border line covers.
- **Not used for statistics**: no Hub figure is computed over these polygons. The simplified outline leaves
  some coastal capitals outside their country (Dakar 19.9 km, Conakry 12.2 km, Monrovia 8.3 km), so any future
  per-country count of people or assets should use admin-1 unions and keep the UN geometry for display.
- **Rebuild**: fetch with the `un-africa-boundaries` scripts, validate, then
  `python scripts/build_africa_map.py <folder>` (needs shapely). The 2026-12-14 inputs are in
  `data/un_boundaries/` (not in git).

## Country groupings
Which countries are in a group, and which groups a country is in, come from one registry,
`backend/app/registry/data/country_groups.json`, served at `GET /api/v1/country-groups`. It is the Hub's only
source of REC and regional membership: the REC pages and REC profiles, the *Region or grouping* filters (landing
page, Countries, Overview and its CSV export), the data-request form (*Add a grouping*), the country tables and
profiles, the briefs feed and the regional supply briefing all read it.
- **Source**: ECAStats country classifications, as a snapshot (taken for the ECA Water Hub). 30 groups in three
  categories: the five ECA Subregional Offices, the eight Regional Economic Communities, and 17 other ECAStats
  groupings (Africa 54, B5, ECA focus countries, island economies, land-locked, land-locked LDCs, LDC,
  mineral-rich, oil and non-oil producing, oil and non-oil LDCs, Sahel, SIDS, small island states, SACU,
  Sub-Saharan Africa). Cite ECAStats when the groupings are reused.
- **Rules**: membership is many-to-many, stored as ISO3 lists per group; each group declares its count, and the
  count, the members and the documented identities are checked at start-up and in `tests/test_country_groups.py`
  (LDC = oil LDC + non-oil LDC; Africa = oil + non-oil producing; Sub-Saharan Africa = Africa minus the North
  Africa SRO; SIDS = small island states + Guinea-Bissau; the five SROs partition the 54). Near-synonyms stay
  separate groups (SIDS, small island states, island economies; ECCAS and the Central Africa SRO; ECOWAS and the
  West Africa SRO). The Sahel group counts whole countries, not the climate belt. Western Sahara belongs to no
  grouping.
- **Snapshot caveats**: EAC (7), ECOWAS (15), CEN-SAD (24) and LDC (33) are snapshot classifications and carry a
  note, shown wherever the group is shown: today's EAC has 8 members (Somalia joined in 2024), ECOWAS 12
  (Burkina Faso, Mali and Niger left on 29 January 2025), and secretariat sources list 28 for CEN-SAD. IGAD carries
  a note on Eritrea's changing participation. The dated record of these changes stays in
  `backend/app/registry/countries.py` as history only; nothing reads it for membership. Refresh the ECAStats
  snapshot as a whole and say so; never update one group quietly.
- **Scope**: choosing a group filters the map or ticks its members in a form; it does not compute a regional
  aggregate.

## Backlog (requirements not yet met)
- **Raster grids** (rather than unit means) of vegetation and population would need raster tiles in the object store. The API
  now has rasterio, used for CHIRPS v3.
- **Advanced methods** each need their own data and validation:
  - crop-yield prediction;
  - corridor nowcasting;
  - household targeting;
  - causal simulation;
  - new crisis-prediction models.
