# Implementation status (durable checklist)

Last updated: 2026-12-21. Read this first when resuming work. Handoff summary: `docs/HANDOFF.md`;
remaining work: `docs/BACKLOG.md`; day-to-day running: `docs/OPERATING_GUIDE.md`.

**Production is live** (see `docs/DEPLOYMENT.md`): web https://food-security-hub.vercel.app, API
https://fsh-api-d889.onrender.com (Render, Frankfurt), loaded from the development database without its
accounts and test records; since then kept current by the scheduler (3,127,375 observation records in the
HANDOFF count).

## Context and decisions
- The GitHub repository `tech-acs/food-security-hub` was empty, so this is a new build following the prompt's
  recommended stack (FastAPI + SQLAlchemy/Alembic + PostGIS; Next.js TypeScript).
- Local PostGIS runs as compose project `fsh` on port **5434**. Ports 5433/6380 belong to a separate
  Water Hub stack that is deliberately left untouched.
- Jobs: an in-process scheduler (M7) plus CLI runs. The CLI has a quota circuit breaker and reaps
  interrupted runs.
- **Assumption:** WFP VAM market prices (HDX) are registered under family P01 (WFP). Confirm with WFP.
- **Assumption:** WFP `USD/LCU` is treated as local currency units per USD and flagged `direction_assumed`.
- REC memberships are a curated reference list with validity dates; CEN-SAD and IGAD carry verification notes.
- The pilot basket is **analyst-illustrative**, not an official MEB; an agreed national basket is needed (A08).
- **Review stages** default to `technical` only (`FSH_REVIEW_STAGES_DEFAULT`); a brief can require
  technical → statistical → policy. Self-review is refused unless `FSH_ALLOW_SELF_REVIEW=true` (dev only).
- **Watch rules are experimental.** They create alerts for analyst review and never trigger anything
  automatically. None has been evaluated against outcomes yet.

## Data loaded (authentic sources; first set 2026-12-09, 3.12M observations, DB 3.9 GB; later sources below)
| Dataset | Coverage | Records | Mode |
|---|---|---|---|
| WFP market prices (HDX) | 46 of 54; 8 publish none on HDX (BWA, COM, GNQ, MAR, MUS, STP, SYC, TUN) | ~2.40M | operational bulk download |
| FAOSTAT QCL Africa bulk | 54 countries, 20 staple items, 2000–2024 | 44,038 | operational bulk download |
| UN Comtrade annual HS 1001/1005/1006/1007, 2019–2024 | 54 reporters (gap rows where a reporter has not reported) | 35,932 | loaded in public preview; key set in Render 2026-12-16, so refreshes use the full API (a full re-run not yet confirmed) |
| World Bank WDI population (SP.POP.TOTL) | 54 | 1,404 | operational API |
| World Bank PIP poverty headcount and Gini | 51 | 546 | operational API |
| UNICEF/WHO/WB JME stunting, wasting, overweight | 54 | 3,745 | operational API |
| UNHCR refugees, asylum seekers, IDPs, stateless | 52 | 2,420 | operational API |
| WFP/HDX dekadal rainfall and anomalies (admin 1, CHIRPS-based) | 52; GAB and MUS publish none | 417,897 | operational bulk download |
| FAO ASIS agricultural stress index | 51; CPV, DJI and SYC files are header-only | 222,837 | operational bulk download (non-commercial licence) |
| Cadre Harmonisé (FSNWG file on HDX), from 2026-12-12 | 19 West and Central African countries (CAR as IPC), 2014 to Jan–May 2026; phases 1–5 and areas since adapter 1.1.0 | 1,114 (first load) | operational bulk download |
| ILOSTAT wages, from 2026-12-12 | 51 | 1,247 | operational SDMX (licence to confirm) |
| World Bank ASPIRE social protection, from 2026-12-12 | 48 | 541 | operational API (licence to confirm) |
| FAOSTAT food security and healthy-diet cost, from 2026-12-15 | 54 | 3,672 + 1,404 (local counts) | operational bulk download |
| CHIRPS v3 admin-1 rainfall (Hub-computed), from 2026-12-15 | 777 COD-AB units, 54 countries, 1991–2020 baseline | loading 12 dekads a run from 2021 | operational, computed from public rasters |
| ERA5-Land admin-1 temperature and soil moisture (Hub-computed), from 2026-12-16 | 777 units, 2021-01 to 2026-11 | 220,668 | operational, CDS key |
| UCDP organized violence, from 2026-12-16 | 54 (26 with deaths in the last 12 months) | GED 26.1 2010–2025, reloaded 2026-12-18; Candidate 2026 on the next run | operational API, token |
| IOM DTM baseline, built 2026-12-16 | not loaded | 0 | `planned`, restricted until IOM's licence is recorded |

Details per source (modes, checks, caveats): HANDOFF.md, *Sources and data modes*.

Earlier the World Bank APIs failed TLS from this host; they now work. ETH spot checks match the upstream
sources (population 2025 = 135,472,051; stunting 2019 = 36.78%; refugees hosted = 1,008,826).

## Milestones
### M1 Repository and foundations: done
- [x] Shared schema + Alembic migrations (now `0001`–`0016`; coverage materialized view in `0003`; newest-first observation index in `0007`)
- [x] 54 member States, 8 RECs with dated memberships, modules M1–M9, 21 source families, datasets
- [x] Roles: viewer (anonymous), analyst, reviewer, publisher, admin; restricted-data flag; country scope
- [x] UI shell (Next.js): nine module pages, profiles, evidence explorer, sources, EN/FR

### M2 Real vertical slice: done
- [x] WFP/HDX adapter, immutable snapshots, validation/quarantine, idempotent refresh, revisions → stale runs
- [x] Source-linked chart and evidence panel; 54 profiles with indicator-level coverage

### M3 Price and affordability workflow: done for the pilot scope
- [x] Price change, price pressure, basket cost, purchasing power with fallback, wage terms of trade
- [x] Versioned basket store; persisted runs with lineage; frozen evidence packs; draft briefs with
      automated claim verification and the affordability language rule
- [x] Workbench UI for the workflow
- [ ] Agreed national baskets/MEBs and household resource series (institutional dependency)

### M4 Supply and import-risk workflow: done for the pilot scope
- [x] Comtrade and FAOSTAT adapters; supplier concentration, import dependence, import-bill sensitivity,
      three-state reporting status, REC briefing → evidence pack → draft brief
- [x] Comtrade for all 54 reporters (2019–2024, preview mode, resumed across quota resets)
- [x] Workbench UI and trade-coverage grid

### M5 Review and publication: done for both pilot products
- [x] Server-enforced brief state machine (draft → in_review → changes_requested/approved → published →
      corrected/superseded); invalid transitions are refused with 409
- [x] Item-level human review per stage × section; ordered stages; no self-review; request changes needs a
      comment; approvals carry forward only for sections unchanged since the last reviewed version
- [x] Automated claim checks are reported separately and never count as human review
- [x] Publication blockers: approval, item hashes, claim check, frozen and non-restricted pack, open or disputed
      blocking verification requests, version already published
- [x] Versioned exports (HTML, PDF, DOCX, JSON, CSV), each rendered once per publication into the write-once
      object store with a SHA-256 (`X-Content-SHA256`); public exports withhold values whose licence does not
      allow redistribution
- [x] Corrections with a public notice; supersession; publication history
- [x] Verification requests (blocking or not), decision questions, decisions with revision history, actions
      with owners, due dates, evidence of completion and overdue/follow-up flags
- [x] UI: library, brief page, review workspace, verification panel, decision register
- [x] End-to-end on real data: IGAD wheat 2023 brief (published, corrected, superseded) and the test suite for both products
- [x] Review queue lists `in_review` briefs with per-stage assignments; views "Assigned to me", "Unassigned" and "All" (assignment is advisory: any reviewer may still respond)

### M6 Continental baseline and further modules: done for the sources reachable from this host
- [x] Population, poverty, nutrition and displacement baselines for 51–54 countries (table above)
- [x] Every one of the 54 profiles shows each indicator as available or missing, with the reason (last
      acquisition status and error, or "source publishes none")
- [x] Climate: dekadal rainfall anomalies (admin 1) and ASIS agricultural stress; country rainfall anomaly
      summary product (pixel-weighted, ineligible below 90% coverage)
- [x] Raster methods implemented and tested: area-weighted agricultural stress exposure and count-preserving
      population exposure. **No operational raster input yet** (see blocked dependencies)
- [x] Forecast gating: local numerical forecasts need evaluated, leakage-free hindcast skill; attributed
      outlooks stay contextual
- [x] Seasonal outlook (2026-12-30): NOAA NMME rainfall and temperature probabilities per admin-1 unit for five seasons, in
      the climate panel. Its skill is tested per country and season since 2026-12-30 (METHODS)
- [x] Documented watch rules W-PRICE-01 (v1.1.0), W-TRADE-01 and W-FCST-01 (experimental), W-RAIN-01 and W-ASI-01
      (v2.0.0, tested on past harvests 2026-12-30). None triggers a decision by itself. Alerts are idempotent and older rule versions retire their open
      alerts. Open alerts in December 2026, before the new rule versions: price 367, ASI 35, rainfall 5, trade 3
- [x] UI: early-warning queue and rule list, climate panel, baseline indicators, continental coverage grid
- [x] ETH profile fix (React #441): `/countries/ETH` renders in production with no error states (2026-12-10)
- [x] 375 px layout of `/early-warning` checked in a browser (no horizontal overflow, 2026-12-10)
- API gaps found by the UI: no `attrs` on observations; no total count on paginated lists other than
  `/observations` (which caps its count at 10,000 and reports `total_capped`); alert counts
  ignore filters; climate units carry admin codes without names; matrix cells have no `missing_reason`
- [x] CHIRPS v3 admin-1 rainfall computed by the Hub (2026-12-15): 777 OCHA COD-AB units clipped to the UN
      polygons, 1991-2020 baseline built from the 1,080 final rasters, anomalies as ratios of unit totals,
      first load from 2021 in chunks of 12 dekads. The WFP v2 series stays as history (separate baseline)
- [x] ERA5-Land admin-1 monthly temperature and soil-moisture anomalies (2026-12-16), Hub-computed on the CHIRPS
      v3 units with a 1991–2020 baseline; shown in the climate panel. The WFP v2 rainfall series left the panel
- [x] Wages and social protection context (2026-12-12): ILOSTAT minimum wage and average earnings, ASPIRE
      coverage and adequacy (per worker or per programme; they do not unblock household affordability, B3)
- [ ] IPC API (key needed, for acute malnutrition; CH and IPC national figures load from HDX files), JRC ASAP warnings (HTTP 403)
- [x] Vegetation health (NOAA STAR), population (WorldPop) and water use (FAO WaPOR) per admin-1 unit, on a map (2026-12-30).
      The rasters are read once and only the unit figures are kept
- [x] Rainfall and crop-stress rules tested against national cereal yields (2026-12-30)
- [ ] Price, trade and forecast rules tested against outcomes; the crop and rainfall rules against food crises (needs a reference event set)

### Module 1 food security and nutrition (phase A 2026-12-15; review fixes and features to 2026-12-23)
Method: METHODS.md, *M1 food security and nutrition products* and the sections after it. Changes by date:
HANDOFF.md. Screenshots `22`–`22zl`, `m5`, `m6` (`22zd`–`22zg`: review and publication; `22zh`–`22zl`: Mali and Burkina Faso
admin-1, nutrition by group).

- [x] FAOSTAT bulk adapters, no account: Food Security indicators (undernourishment, FIES moderate-or-severe
      and severe with confidence bounds) and Cost and Affordability of a Healthy Diet (latest release)
- [x] Four products with eligibility checks and stored runs: acute situation (CH/IPC, full-coverage analyses
      only, projected next), assessment timeline, nutrition and diet profile, measures side by side (context
      only, never averaged or ranked)
- [x] `GET /api/v1/food-security/{iso3}/summary`; panel on the M1 module page and the country profile (EN/FR)
- [x] M1 page redesigned as an interactive dashboard (2026-12-16): filters (country, comparison group,
      administrative level, indicator, period, assessment type; shareable URL), executive summary tiles with
      change and validity, situation map (hover, select, UN boundaries and disclaimer, table and CSV), acute
      timeline chart, food access, nutrition and healthy-diet trend charts, ranked and then-and-now comparison,
      rule-based findings (EN/FR), data and methodology last with the technical outputs folded away;
      `GET /api/v1/food-security/overview`, `?group=` on the summary
- [x] Situation map with 12 layers (2026-12-16): official area classification, people by phase (graduated
      symbols), share by phase, seven measure choropleths, change over time (diverging), assessment coverage;
      current/projected, year slider, comparison year side by side, source and validity note, PNG and PDF export
      with the UN disclaimer
- [x] Complete acute classification (2026-12-16): people and % for Phases 1-5, 3+ and 4+, current and projected,
      with a map for each; areas by official phase with Famine (area) kept apart from Catastrophe (households);
      areas table and `GET /api/v1/food-security/{iso3}/areas` (CH adapter 1.1.0)
- [x] Conflict context (2026-12-17): section 5 of the dashboard, UCDP deaths and events over the last 12 months
      against the 12 before, a 36-month chart, type of violence, admin-1 areas with most deaths, findings (never
      a concern); UCDP adapter 1.1.0 replaces the faulty first load (zeros for 51 member States) by itself
- [x] M1 validity policy (2026-12-17, `m1-validity/1.0.0`): each CH/IPC assessment has a type (current or
      projection), a validity (active, upcoming, historical, expired projection) and a coverage (full, partial,
      unknown). Partial-coverage analyses stay out of the map, ranking and medians unless included (`partial=1`).
      Shares kept to 4 decimals and rounded once for display; coverage of 100% or more shown as "≥100%"
- [x] Coverage against the population of the analysis's own year (2026-12-31, `m1-validity/1.2.0`,
      `acute_fi_situation` 1.2.0, `assessment_timeline` 1.3.0), also on the landing map; runs record the population
      observations used. Two periods differ in coverage only when the class differs and the share moved by more
      than 5 points. Classes and comparability that changed: M1_COVERAGE_CHANGE_2026-12-31.md
- [x] Readiness of the four M1 products for every member State (2026-12-17): last calculation, eligible and
      ineligible counts with failed checks, method and input versions, review and publication status
      (acute 19, profile 53, comparison 50)
- [x] Admin-1 view (2026-12-17, `GET /api/v1/food-security/{iso3}/subnational`, `m1-subnational/1.0.0`): CH
      area figures summed into COD-AB admin-1 units clipped to the UN polygons (19 countries, 297 units;
      `backend/scripts/build_admin1_map.py`), matched by P-code and name together, unplaced areas listed with
      a reason; IDP, refugee, returnee and camp groups listed apart and never added to a unit
- [x] Comparability between consecutive CH/IPC periods (2026-12-17): at least 95% of areas in common,
      population analysed within 10%, same coverage class (`assessment_timeline` 1.2.0)
- [x] Dashboard features (2026-12-17, deployed 2026-12-18, `634ee1a`):
      - executive summary: mini trends, reference period, CI tooltip, direction of change apart from
        significance (intervals not overlapping), cards that set the indicator on the map and the comparison;
      - map: zoom, pan, reset, zoom to country, optional Natural Earth relief (no borders), titles above
        compared maps, a second indicator side by side, a coverage warning;
      - acute: Phase 1–5 history (stacked), change per phase with the comparability check, days since or until
        the end of each reference period;
      - regional patterns: country × year heatmap, regional trends with a population-weighted estimate only
        where valid (four whole-population shares, countries with a value holding ≥80% of the group's
        population), food access vs nutrition scatter, four small maps;
      - SDG 2 progress (2.1.1, 2.2.1, 2.2.2): chart per measure and a status per country (target met, on
        track, off track, insufficient data)
- [x] Implementation review of 2026-12-23: SDG 2.2 targets corrected to WHO's adopted 2030 targets (−40% stunted
      children, wasting and overweight below 5%, strict), statuses with their year, interval and stale-survey
      qualifiers; acute history kept apart from applicability (assessments, shown, in force on the as-of date);
      one validity policy in section 13; availability notices built from the data; one interval in every
      table; ranking names the year; UCDP "latest available"; group and year persist through quick changes;
      CSVs carry the population analysed
- [ ] From that review, still to do: test the PDF and PNG exports' contents and the signed-in review workflow with
      a test brief; IPC direct ingestion (B1); WFP consumption and coping, FAO DIEM, official
      admin-2 polygons (licences)
- [x] SDG 2.2.1 by number of children (2026-12-23, `unicef-jme/1.3.0`): read against JME's modelled numbers of
      stunted children (half the 2012 number by 2030) instead of the prevalence proxy; the 54 countries sum to
      UNICEF's ECA total within 0.01 million. Loaded in production 2026-12-23 from a workstation (1,350 rows, 0
      errors): the full JME load restarted the 512 MB API container when run on Render
- [x] SDG status table (2026-12-23, `3579d1f`, `a21d822`): collapsed to the group's status counts and the selected
      country, with a button to show every member of the comparison group; counts shown as icon and number with a
      key (words kept for screen readers); headers wrap, so the French table fits the page. Checked in production
      (Nigeria with Africa in English and with West Africa in French)
- [x] IPC outside the CH countries (B1, 2026-12-24): adapter `ipc-hdx-afi` on the open HDX file, no key. 18 countries
      plus the Central African Republic. One source per country; the landing map now leaves out analyses covering under
      80% of the population or ended over 24 months ago
- [x] Approved source notices quoted in M1 briefs (2026-12-25)
- [x] FEWS NET phase maps and population ranges in their own M1 section, apart from CH/IPC (2026-12-25)
- [x] FEWS NET's own assessment in the executive summary, the findings and the briefs when no CH/IPC assessment is in force,
      never set against CH/IPC figures (2026-12-31)
- [ ] IPC acute malnutrition: request `FSH_IPC_API_KEY`. The admin-1 map covers the CH countries only (the IPC file
      has no area codes and no phase per area)
- [x] UCDP reload (2026-12-18): GED 2010–2025 reloaded; a pipeline bug (revisions kept the old method label)
      hid 32 member States until migration `0016` repaired the labels. All 54 shown, checked in production
- [ ] UCDP Candidate 2026 months: load on the next weekly run (about 2026-12-25); check they arrive
- [ ] DTM displacement figures: adapter built, rows stored restricted until IOM's licence is recorded (B9)
- [x] Food consumption and reduced coping per surveyed area (2026-12-24, FAO DIEM, `fao-diem-food-security`)
- [ ] National food consumption and coping, HungerMap LIVE (WFP agreement, B10)
- [x] Release review of 2026-12-24 (Nigeria): source notices with a reviewer step, release-gap check, availability
      apart from validity, one versioned target definition, selected-year coverage counts, export columns
- [ ] Approve the four Nigeria source notices in production (reviewer; the IPC AMN one is not yet checked against its
      document)
- [x] JME breakdowns (2026-12-19, `unicef-jme/1.1.0`): survey stunting, wasting and overweight by sex,
      residence, wealth quintile and mother's education, modelled series by sex, under-five population; table
      "Who is most affected" in the nutrition section and `GET /api/v1/food-security/{iso3}/nutrition-groups`.
      Loaded in production 2026-12-19 (18,828 rows, 0 errors)
- [x] Age-group breakdowns (2026-12-21, `unicef-jme/1.2.0`): 0-5 to 48-59 months, one non-overlapping
      partition, in the same table; loaded in production 2026-12-21 (53 countries)
- [x] Population-weighted regional child-nutrition figure (2026-12-21): modelled stunting and overweight
      weighted by the under-five population of the same year (2024 by 2023, the latest published), drawn only
      where the countries with a value hold at least 80% of the group's children under five. Matches UNICEF's own
      ECA group figures within 0.15 points for stunting (ECOWAS and mineral-rich differ by membership); survey
      series keep the median
- [x] Mali and Burkina Faso in the admin-1 view (2026-12-19, `m1-subnational/1.1.0`): former cercles and
      provinces placed in the region that wholly contains them (`scripts/build_reform_crosswalk.py`). Burkina
      Faso 17 of 17 regions, all areas; Mali 20 of 20, five marked incomplete because Bla, Kati and Tenenkou were
      split by the 2023 reform
- [ ] CH area (admin-2) maps: the CH file publishes no area boundaries, so areas are tabled and summed to
      admin-1
- [x] Review and publication of M1 results (2026-12-18): country briefs (`food_security_situation`) drafted from
      the four products frozen in an evidence pack (`POST /api/v1/food-security/{iso3}/brief`, button in
      section 7), every figure cited; the ordinary review and publication rules; the M1 page links the
      published brief or says the figures are not reviewed; readiness counts published M1 briefs
- [x] M1 policy briefs (2026-12-30): decision framing, evidence plan, checks, sign-off, checklist, release authorization
      and four editions; decision fields chosen from lists tied to the evidence held; author, reviewer and publisher steps tested in a browser on real Nigeria data (local)
- [x] Policy briefs on one page (2026-12-30): nine steps, implications and recommendations apart, AI corrections of failed
      checks accepted by a person, figure cards with a preview
- [x] M1 redesign, step 3a (2027-01-01): healthy diet cost in M3, conflict in M6, published outlooks in M7, comparison of
      countries in M8 with an 18- or 12-month CH/IPC window and the countries left out; UCDP 1.2.0 keeps every admin-1 area
- [x] M1 redesign, step 3b (2027-01-02): Module 1 in seven sections, each moved panel leaving a figure and a link; findings on
      outcomes in people only, group median computed in M8 only; earlier anchors and URL parameters still work
- [x] M1 redesign, numbers (2027-01-02): number of people beside each share (undernourishment, FIES, stunting, healthy diet),
      FIES by sex, adult obesity (FAOSTAT FS adapter 1.1.0, same file)
- [x] M1 redesign, UNICEF indicators (2027-01-02): anaemia in women (with a WHO check and the number of women), exclusive
      breastfeeding, minimum dietary diversity, minimum acceptable diet, low birthweight; WFP HungerMap, IPC acute malnutrition
      and DHS regional stunting registered as not connected
- [x] M1 redesign, targets (2027-01-02): Kampala CAADP targets (baseline 2025, end year 2035, ECA's reading); WHO 2030 targets for
      anaemia, low birthweight and breastfeeding; "met, but worsening"; no status from a survey past its age limit
- [x] M1 redesign, remaining fixes (2027-01-02): one Phase 3+ figure in the headline and the phase table; phases without
      detail shown as missing; one limitation per old survey; countries without a household survey round; periods past today
      labelled as projections only when they are
- [ ] First M1 country briefs reviewed and published in production (needs reviewers and a publisher)
- [ ] Confirm the JME licence in a browser (B5); ECA map clearance for the UN boundaries and the COD-AB
      admin-1 use
- [ ] AI interpretation of M1 (deferred by decision on 2026-12-17; findings stay rule-based)
- [x] Capacity: the full JME load fits beside the API again since it works in parts (peak 182 MB, 2026-12-24)

### M7 AI, operations and handoff: done (operator follow-ups: email, off-site backup routine)
- [x] Interactive benchmark (`scripts/bench.py`, results below); ingestion throughput recorded
- [x] `watch-evaluate` CLI for scheduled evaluation
- [x] Deployment configuration: `render.yaml` (API + PostGIS + disk), Vercel frontend, production dump and
      batched, resumable restore scripts (`docs/DEPLOYMENT.md`)
- [x] **Deployed 2026-12-09/10.** Render: `fsh-api` (`0.5c-512mb`, 10 GB disk) and `fsh-db` (Postgres 16,
      `0.5c-1g`, 15 GB). Vercel: `frontend`. Data restored with matching counts (3,124,473 observations),
      208 of 208 source snapshots on the disk, 1 admin, 407 open alerts (price 367, ASI 35, rainfall 5).
      All 30 public pages return 200 without error states, EN and FR; CORS checked from the Vercel origin
- [x] Deploy fixes found on the way: blank and plain-URL CORS values, the module registry JSON excluded by an
      unanchored `data/` ignore rule, plan IDs, and an evidence explorer that took 20–50 s unfiltered
      (index `0007` + capped count: 0.22 s on Render)
- [x] `fsh-db` inbound access from anywhere removed (2026-12-11): the database is reachable only from Render
- [x] Admin sign-in on production confirmed by the user (2026-12-10)
- [x] Local deploy files removed (2026-12-10); re-create the dump with `prod_dump.sh` when needed
- [x] **Scheduler** in the API process (advisory lock, one job at a time, each in a subprocess): source
      refreshes at ¼ of each cadence, watch rules daily, metrics daily, weekly backup, monthly restore test;
      admin "run now"; job history in `job_runs` (`0008`)
- [x] **Monitoring** on Admin → Operations: source lag (late/overdue), failed jobs and ingestion runs, schema
      change suspects, disk use, backup age, restore-test result, scheduler heartbeat
- [x] **Backups**: `pg_dump` + object-store archive + manifest (checksums, row counts, migration), newest 3
      kept. The image installs the PGDG client matching the server major (16); tools are chosen by server
      version. Production backup 2026-12-10: 104 s, dump 261 MB, objects 75 MB (208 files)
- [x] **Restore test**: restores the newest set into a scratch database, compares counts, checksums and
      snapshot files, drops it. Two production failures fixed on the way: pg_restore 17 against a 16 server
      (`transaction_timeout`), and `spatial_ref_sys` rows a managed-Postgres role cannot write.
      **Passed on production 2026-12-10**: 778 s in total (restore 692 s), all six checks green
      (checksums, row counts incl. 3,124,473 observations, migration, 208 snapshot files); scratch database
      dropped. A third fix on the way: the scratch drop now blocks new connections and retries, because
      a provider session on the new database cannot be terminated by the service role
- [x] **Overview** alerts, deadlines and insight cards
- [x] **Optional AI assistance** (`0009`): draft, explain, translate, questions from a frozen evidence pack
      only; cited numbers checked against the pack; restricted packs never sent; monthly token and cost
      budget; every request logged in `ai_requests`; applying a draft creates an ordinary version that still
      needs review. Off by default; **enabled in production since 2026-12-11** (Anthropic, monthly budget cap)
- [x] **Maps**: coverage share on `/countries`, locator on profiles, indicator freshness on `/baseline`,
      year-on-year price change on commodity pages. UN Geospatial boundaries since 2026-12-14 (BNDA_simplified areas, BNDL_simplified typed lines), UN
      disclaimer, built by `backend/scripts/build_africa_map.py` (method and licence: METHODS.md, *Map boundaries*)
- [x] **Commodity view** (`0010` materialized view): index of commodities and a per-commodity page across 54
      countries with the main series, latest price and median year-on-year change
- [x] **Users and permissions** (`0011`): admin list/create/edit/reset, one-time temporary passwords, forced
      change at first sign-in, self-service password change, sessions end on any password change, self-lockout
      refused, all changes audited
- [x] **Sign-in rate limiting** (`0012`): 5 failures per account and 30 per address within 15 minutes →
      HTTP 429 with `Retry-After`; a success or an admin reset clears the account; failures audited; attempts
      stored as hashed emails and pruned after 30 days by the metrics job
- [x] **Administration console** (2026-12-15, `0015`): request access with address confirmation and admin
      approval, invitations, password reset, server-side sign-out and session revocation, no account
      enumeration; public data-request form with admin triage and two-step fulfilment (*Collect*, then
      *Send*); partner API keys (shown once, hashed, hourly limit, revocable); System Monitor (request ids,
      errors grouped into issues, job runs, deployments, health checks, source freshness, *Report a problem*);
      registered-user analytics; audited CLI
- [ ] Outgoing email on `fsh-api` (`FSH_SMTP_*`): not configured; the console works without it (copy links,
      download files). Operator action, HANDOFF next task 1
- [x] **Landing page and country groupings** (2026-12-14/15): interactive map on UN Geospatial boundaries,
      30 ECA groupings (ECAStats snapshot, with caveats) used across REC pages, profiles, filters and exports
- [x] Off-site backup copies (2026-12-14), checksums verified; still on the operator's workstation, to move to
      ECA storage with a monthly routine (BACKLOG P1-2)
- [x] Screenshots (`docs/screenshots/`, desktop and 375 px), operating guide, backlog, handoff document
- [x] Mobile check at 375 px: overview, KEN profile, early warning and a commodity page have no horizontal
      overflow (production, 2026-12-10)

## Benchmarks (local dev host, 3.12M observations, DB 3.9 GB; median of 20 calls)
| Query | first call ms | median ms | p95 ms |
|---|---|---|---|
| country list (54) | 119 | 15 | 24 |
| country profile ETH | 28 | 11 | 17 |
| availability matrix | 40 | 22 | 25 |
| observations page (100) | 288 | 274 | 441 |
| series | 55 | 23 | 39 |
| price_change run (persisted) | 126 | 31 | 38 |
| watch rules | 6 | 2 | 3 |
| climate summary ETH | 59 | 38 | 42 |
| publications list | 14 | 7 | 8 |
| watch alerts page (50) | 27 | 18 | 27 |
| review queue | 12 | 7 | 8 |
| decision register summary | 14 | 9 | 10 |

- The observations page slowed from 150 to 274 ms median as the table grew from 2.45M to 3.12M rows.
  On the smaller production database the unfiltered page took 20–50 s (a full count plus a full sort).
  Since `0007` it uses the newest-first index and counts at most 10,000 matches: 0.05–0.22 s on Render.
  Since 2026-12-11 the explorer pages with keyset cursors (`after`/`before` on `(period_start, id)`), so depth
  no longer matters: locally, 2M rows deep fell from 2.6 s (offset) to 27 ms.
- Production (Render, warm connection from the office): country profile, matrix and series under 0.7 s;
  the full unfiltered `/commodities` list takes about 17 s (not used by any page without a country filter).
- Watch evaluation of all rules over 54 countries takes 6.5–13.7 s (price rule dominates).
- Ingestion: WFP about 870 rows/s; FAOSTAT 44k rows in 30 s; rainfall 418k rows across 54 country files;
  Comtrade is rate- and quota-bound (about 7 calls per reporter, 429 retries).

## Blocked dependencies
| Dependency | Blocker | Next step |
|---|---|---|
| UN Comtrade (full) | Key set in Render 2026-12-16 | Confirm a full re-run of `refresh:comtrade-annual-bilateral` |
| IPC API | HTTP 401 without a key | Only acute malnutrition still needs a key, `FSH_IPC_API_KEY` (B1). Acute food insecurity comes from the open HDX file |
| IOM DTM display | Terms forbid redistribution without IOM's written permission | Record the licence in `FSH_DTM_PUBLIC_DISPLAY` and `FSH_DTM_LICENCE_REFERENCE` (B9) |
| HungerMap LIVE, consumption and coping | No public API | WFP data agreement or DataBridges access (B10) |
| FAOSTAT API | HTTP 401 without a token | Bulk downloads in use; token optional |
| JRC ASAP warnings | HTTP 403 from this host | Retest from the deployment network or request access |
| Licences to confirm | PIP, JME, UNHCR (believed CC BY), ILOSTAT, ASPIRE; ASIS is non-commercial | Confirm terms; public exports already withhold non-redistributable values |
| Official baskets/MEBs, household resources | Institutional (A08) | Agreed baskets and resource series from NSOs/ministries |
| Watch-rule evaluation | No reference set of past events | Agree a reference event set with analysts, then evaluate hit and false-alarm rates |
