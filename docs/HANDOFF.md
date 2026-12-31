# Handoff: ECA Food Security Hub

Status on 2026-12-16. All seven milestones are built and deployed; the landing page and overview were reworked on 2026-12-11 (see *Changes on 2026-12-11*); Cadre Harmonisé, ILOSTAT wages and World Bank ASPIRE were connected on 2026-12-12; on 2026-12-14 the landing page became interactive, every map moved to UN Geospatial boundaries and a fresh backup was copied off the server (see *Changes on 2026-12-14*); on 2026-12-15 an administration console went live (accounts, invitations, data requests, API keys, System Monitor), em dashes and underlines were removed from the visible text, the landing page was simplified (bold links, single border line, contacts), the ECA country groupings (ECAStats) were added and then made the only REC and regional membership everywhere (REC pages, Countries and Overview filters, supply briefing), map borders were made visible (white lines) and the landing page was shortened (headline figures in the hero, FAQ in one closed block) (see *Changes on 2026-12-15*); on 2026-12-16 the UCDP, IOM DTM and ERA5-Land adapters were built and the M1 situation map gained 12 layers and the full Phase 1-5 classification (see *Changes on 2026-12-16*). This page summarizes what works and what
does not. Details: [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md) (checklist and benchmarks),
[OPERATING_GUIDE.md](OPERATING_GUIDE.md) (day-to-day running), [BACKLOG.md](BACKLOG.md) (what is left).

## What works
| Area | In production |
|---|---|
| Country evidence | 54 country profiles with indicator-level coverage, reference periods, quality flags and a missing-data category; each profile lists its ECA groupings (ECAStats snapshot, with caveats); *RECs and groupings* page (the 8 RECs, 5 subregional offices and 17 other ECAStats groupings, with members and caveats) and a *Region or grouping* filter on Countries and Overview; coverage map with white UN border lines; evidence explorer with source panel and a filter for records with or without a value |
| Coverage and readiness | One shared model (`backend/app/services/readiness.py`): coverage counts only records holding a value (a reported zero counts, a placeholder for missing data does not); source families shown as connected, partly connected (naming the component), sample verified, blocked or planned; "collecting now" only while a refresh runs; reference periods after today shown as "dated after today"; each product's stage from method to published |
| Prices and affordability (M3) | price change, price pressure, basket cost, purchasing power, wage terms of trade; affordability language blocked unless a matched resource series exists |
| Trade and supply (M4) | supplier concentration, import dependence, import-bill sensitivity, reporting status grid, REC briefings |
| Baseline and climate (M6) | population, poverty, nutrition, displacement; dekadal rainfall anomalies; agricultural stress; freshness map |
| Commodities | index and per-commodity pages across 54 countries with year-on-year change map |
| Early warning | four experimental watch rules feeding an analyst review queue (alerts never publish or trigger anything) |
| Briefs (M5) | draft → review (item-level, staged, no self-review) → publish; frozen evidence packs; exports in HTML, PDF, DOCX, JSON and CSV with checksums; corrections and supersession; decision register |
| AI assistance | on since 2026-12-11 (Anthropic, 25 USD/month cap); drafts are checked number by number against the evidence pack |
| Operations | scheduler, monitoring, weekly backup, monthly restore test, admin job control |
| Users and administration | Admin page with tabs (Account; Data pipeline from analyst up; Data requests, Users, API keys, System Monitor for administrators). Request access with email confirmation and admin approval, invitations, password reset by email, sign-out that revokes the token and "sign out everywhere", country scope, restricted-data flag, forced password change, sign-in lockout, last-admin protection, audit log; public data-request form with triage and collect-then-send fulfilment; public-API keys with hourly limits; System Monitor (errors grouped into issues, frontend failures, user reports, deployments, health and freshness); registered-user analytics. Email needs `FSH_SMTP_*` (not yet set in production) |
| Site and navigation | public landing page at `/`: country search with a map/list switch and a preview on hover, focus or tap; four headline figures (KPIs) in the hero's left column, beside the map, that link to their pages with a definition and date (a failed call shows "Unavailable", never zero); a map indicator switch with hover cards and a filter by ECA grouping (5 subregional offices, 8 RECs, 17 other ECAStats groupings, with the snapshot caveat shown); a food price strip; feature, module, principle and audience cards that each open where they lead; a source-to-decision step selector; FAQ in one closed block, opened by the *FAQ* link and `#faq-ai` / `#accessibility` (the priority-product forms, the comparison table, the source list and the latest-briefs carousel were taken off on 2026-12-14; the workbench, the Sources page and the Library keep them). The overview at `/overview` has filters held in the page address (geography, module, indicator, period), reset and copy link, a table or map view, country lists with missing reasons, sorting and a CSV of the selection; reviewed insights are kept apart from experimental signals. The working pages use a left sidebar that folds to an icon rail, or a drawer on phones. Every map draws UN Geospatial boundaries with the UN disclaimer |
| Languages | Arabic (right to left) and Portuguese for menus, the public pages and shared texts since 2026-12-30: written by AI, not reviewed by a translator, and the page says so; the rest falls back to English. English and French throughout, including module texts, indicator names and definitions, and product questions and methods (`frontend/lib/*-fr.ts`; an id without French text falls back to the English from the API). Stored run records keep the method text they were run with |

Screenshots: [screenshots/](screenshots/). Latest: the M1 dashboard `22`–`22zd` and mobile `m5`–`m6`, retaken from production on 2026-12-19 after M1 review and publication (`8d57687`), with no console errors. Added from production on 2026-12-21 after the Mali and Burkina Faso admin-1 view and the JME breakdowns (`9c81c65`), no console errors: `22zh` Mali's admin-1 view with the coverage warning and the *Regions redrawn* note (Kati, Ténenkou and Bla split by the reform, with their people analysed); `22zi` Mali's map, all 20 regions filled, the five touched by the split cercles with a dotted outline; `22zj` Burkina Faso's map, all 17 regions filled; `22zk` *Who is most affected* for Nigeria (DHS 2018: stunting, wasting and overweight by sex, residence and household wealth, with 95% intervals); `22zl` the same table for Mali in French (EDS 2018). New on 2026-12-19: `22zd` the public *Review and publication* line in section 12 ("Not reviewed…", since no M1 brief is published yet); `22s` now gives the new review wording ("reviewed only when an analyst puts it in a brief"). `22ze`–`22zg` are signed in, taken on a local stack with a temporary analyst account, since preparing a brief in production would create one: `22ze` the analyst's *Prepare a brief for review* button with Nigeria's draft listed; `22zf` the draft brief (`food_security_situation`) with its workflow actions; `22zg` its findings, every figure cited `[cN]` with the reference period and validity in words, beside the publication blockers and the passed claim check. The shots added on 2026-12-18 after the M1 features (`634ee1a`): `22t` the map zoomed to Nigeria with the relief basemap on; `22u` a second indicator beside the first (FIES and undernourishment, each on its own classes); `22v` Nigeria's phase 1–5 history; `22w` the change in each phase between assessments, with the comparability check; `22x` the admin-1 view with Borno selected (32.4% in Phase 3+, people by phase); `22y` special population groups (IDPs), listed apart from the admin-1 units; `22z` regional trends; `22za` the country × year heatmap; `22zb` four small maps; `22zc` SDG 2 progress; `m6` the admin-1 map on a phone (375 px). The earlier shots, as described for 2026-12-17 after the M1 review fixes (`5838224`), show the same views with today's data; `22b` now has the mini trends, reference-period labels and the separate significance line: `22` top and filters, with the new "Include partial-coverage assessments" switch; `22b` executive summary, where Nigeria's card shows the assessment type, validity ("Historical (period ended)") and coverage chips and reads the June–August 2026 projection as expired, not a forecast; `22c` map with a hover tooltip; `22d` the current analysis and projection cards with their type, validity and coverage chips, above "No currently valid assessment available… Both reference periods have ended"; `22e` food access; `22f` nutrition; `22g` comparison within IGAD; `22h` interpretation; `22i` data and methodology; `22j` map in French; `22k` the most-severe-area phase layer, now labelled context only, with its permanent warning; `22l` people in Phase 4+ as graduated symbols; `22m` assessment coverage; `22n` change in undernourishment since 2015; `22o` FIES latest and 2016 side by side; `22p` classification by phase; `22q` Nigeria's analysed areas with their official phase; `22r` (new) the 2026 West Africa comparison with partial coverage included, so Nigeria's partial analysis shows dashed, coverage sits beside each value and the median counts full-coverage countries only; `22s` (new) M1 product readiness with "How the result was evaluated" open (last calculation, countries eligible and not, failed checks, method and validity-policy versions, input releases, review and publication status). Senegal shows "Full coverage ≥100%" in `22r` (retaken after `714dd6e`): CH's analysed population is slightly above the World Bank national figure (103%), so displays cap coverage at "≥100%"; CSV exports keep the computed value. landing `00`–`00g` and `m0` and maps `01d`, `02`, `03`, `06` and `m2` retaken from production on 2026-12-15 (after `dadde54`: white map borders, figures in the hero, FAQ block). Public pages retaken 2026-12-11 from production after the landing and overview update: landing page `00` (`00b` full page, `00c` French, `00d` country preview, `00e` a feature card on hover, `00f` the source-to-decision steps; retaken from production on 2026-12-14 with `m0`), overview `01` (`01b` with the sidebar folded, `01c` filtered to IGAD and M4 with a country list open, `01d` coverage map for market prices), public pages `02`–`09` (`09b` M3, `09c` M4 coverage, `09d` M8 in French, `09e` M3 product definitions in French). Landing shots `00`–`00f`, `m0` and `09b` retaken 2026-12-12 after the wage-terms-of-trade wording, mobile 375 px `m0`–`m4` (`m1b` with the menu open). Signed-in pages `10`–`15` were retaken the same day on a local stack with temporary accounts: users and permissions `10`, operations `10b`, adding a user `11`, the one-time temporary password `12` (masked), your account `13`, the forced password change `14` and the review queue's "Assigned to me" view `15`. The operations panel in `10b` shows that machine's local state, not production. Pages with a map (`01d`, `02`, `03`, `06`, `m2`) were retaken from production on 2026-12-14 and show the UN Geospatial boundaries. Landing shots `00`–`00f`, `m0` and the map pages were retaken from production on 2026-12-15 (single border line, bold links, no country card; `00d` now shows the hover card).

## How to run it
- **Production**: web https://food-security-hub.vercel.app, API https://fsh-api-d889.onrender.com. A push
  to `main` redeploys the site; the API redeploys only when files under `backend/` change (tests excluded;
  `buildFilter` in `render.yaml`). The API has a persistent disk, so Render stops it before starting the new
  version: expect about 30 s of 502s per API deploy, and longer when a migration runs at start (migration 0014
  builds indexes over all observations and kept the API down for several minutes). Setup and checks: [DEPLOYMENT.md](DEPLOYMENT.md).
- **Locally**: see [README.md](../README.md) → *Run locally* (Docker PostGIS on 5434, FastAPI on 8000,
  Next.js on 3000, optional scheduler in a second terminal).
- **Tests**: `cd backend && .venv/Scripts/python -m pytest` (isolated `fsh_test` database, synthetic
  fixtures). Frontend: `npx tsc --noEmit`, `npm run lint` and `npm test` (coverage slicing and CSV).
- **Build check while a local server runs**: `NEXT_DIST_DIR=.next-check NEXT_TSCONFIG=<a tsconfig without
  .next/types> npx next build` builds into a separate folder (both variables are read by `next.config.ts`).

## Sources and data modes
Production holds 3,127,375 observation records from authentic snapshots (each stored with SHA-256, provider
timestamp and licence); 3,084,101 hold a value, the rest are placeholders recording that a source returned
no value. No demo or synthetic data is loaded; synthetic fixtures exist only in the tests.

| Source | Mode | Verified |
|---|---|---|
| WFP market prices (HDX) | operational bulk download | 46 of 54 countries; 8 publish none |
| FAOSTAT production (bulk) | operational bulk download | 54 countries |
| World Bank WDI population, PIP poverty | operational API | 54 / 51 countries; ETH spot-checked |
| UNICEF/WHO/WB nutrition (JME) | operational API | 54 countries; ETH spot-checked |
| UNHCR displacement | operational API | 52 countries; ETH spot-checked; current-year rows are dated 31 December and shown as "dated after today" until UNHCR confirms their basis (B7) |
| WFP/HDX rainfall (CHIRPS v2) | operational bulk download, kept as history (1989-2018 baseline) | 52 countries |
| CHIRPS v3 admin-1 rainfall (`chirps-v3-admin1`, Hub-computed from the public rasters) | built 2026-12-15; first chunk loaded 2026-12-15 (41,958 records from 2021); the rest loads 12 dekads a run | 777 OCHA COD-AB units in 54 countries, 1991-2020 Hub baseline; checked locally on the Oct 2026 rasters |
| ERA5-Land admin-1 temperature and soil moisture (`era5-land-admin1`, Hub-computed from the CDS monthly means, key `FSH_CDS_API_KEY`) | **operational** 2026-12-16. Baseline 1991-2020 built on the Render server (30 CDS jobs, about 25 min; 777 units, 13 with no valid land cell: Jwaneng, small islands, Banjul) and committed. First load the same day: 12 runs of 6 months, 2021-01 to 2026-11, 220,668 values, about 13 min, no memory kill; the scheduler keeps it current. Shown in the climate panel (country pages and M5) with national figures, 24-month charts and a per-unit table | Monthly 2 m temperature and 0-7 cm soil moisture with 1991-2020 anomalies, on the CHIRPS v3 units (0.1° cells by majority of 2 × 2 CHIRPS cells); ERA5-Land-T flagged `prelim` |
| FAOSTAT food security and healthy-diet cost (bulk, no account) | built 2026-12-15; first loads by the scheduler after the deploy | Locally: 3,672 food security and 1,404 diet-cost records for the 54 countries |
| FAO ASIS agricultural stress | operational bulk download, non-commercial licence | 51 countries |
| UN Comtrade | public preview, quota-limited | 54 reporters queried, 2019–2024; 45 returned import values |
| Cadre Harmonisé (FSNWG file on HDX) | operational since 2026-12-12 (first load by the scheduler: 1,114 records, 18 s) | 19 West and Central African countries (CAR as IPC), 2014 to the Jan-May 2026 cycle; per country, situation (current or projected) and reference period, the latest cycle's population analysed and Phase 3+ totals over the areas analysed; since adapter 1.1.0 (2026-12-16) also people in each of Phases 1-5 and each analysed area with its official phase, P-code and people by phase (tabled, not mapped: the file has no boundaries). Analyses covering under half the usual population are flagged `partial_area_coverage` (e.g. Nigeria Jan-May 2026: 23 areas) |
| ILOSTAT wages (`ilostat-wages`, SDMX, no key) | operational since 2026-12-12 (first load by the scheduler: 1,247 records, 51 countries, 5 s) | Monthly minimum wage (47 countries) and average monthly earnings of employees, both sexes (46), nominal local currency per year, with ILO's USD and PPP conversions as attributes. Per-worker figures, never household income: they do not unblock affordability (B3). Partial geographic coverage and breaks in series are flagged. Licence not yet confirmed (ILOSTAT terms page refuses automated fetches) |
| World Bank ASPIRE (`wb-aspire`, API source 29, no key) | operational since 2026-12-12 (scheduler: 541 records, 48 countries, 10 s) | Social protection and social assistance coverage (all, poorest quintile) and adequacy, 37 to 48 countries, survey years 2000-2022 only. Structural benchmarks, not programme records. The first scheduled load failed with HTTP 502 during a World Bank API outage (all Indicators API queries, WDI included); the automatic retry 6 hours later succeeded. A failed refresh job now shows its first run's error in the Operations issue list. Licence not yet confirmed |
| UCDP organized violence (`ucdp-ged`, GED 26.1 + Candidate, token `FSH_UCDP_TOKEN`) | built 2026-12-16. **First load wrong**: the scheduler loaded 2010-2025 on 2026-12-16 during UCDP's API maintenance and got events for Gambia, Mali and Senegal only; the other 51 member States were stored as zeros. Method 1.1.0 (2026-12-17) asks each country separately, refuses implausible bundles and reloads by itself once the API answers. **Reloaded 2026-12-18** (GED 26.1, 2010-2025; migration `0016` repaired the method labels): all 54 member States show figures, 26 with deaths in the last 12 months. The 2026 Candidate months load on the next weekly run | Events and best-estimate deaths per member State and month; Western Sahara and the undetermined areas counted in no country; admin-1 units with most deaths as attributes |
| IOM DTM baseline (`iom-dtm-baseline`, DTM API v3, key `FSH_DTM_API_KEY`) | built 2026-12-16, `planned`; not loaded: the key is only on Render. **Restricted** until IOM's data-sharing licence is recorded (`FSH_DTM_PUBLIC_DISPLAY` + `FSH_DTM_LICENCE_REFERENCE`) | IDPs present per member State and DTM admin 1, latest round of each operation (never summed across operations); no returnee figure in the API; Western Sahara and Abyei/undetermined areas dropped |
| IPC (open file on HDX, `ipc-hdx-afi`) | built 2026-12-24, loads by itself after the first deploy | 18 member States outside the Cadre Harmonisé file plus the Central African Republic, 2021 to analyses of October 2026: 338 analyses, 319 country periods. National totals, phases 1-5 and areas, without an official phase per area |
| IPC acute malnutrition (key), JRC ASAP | **blocked** | key or access needed (BACKLOG B1, B2) |

## Test and benchmark results
- Backend: **239 passed, 1 skipped** on 2026-12-17 (after the M1 review fixes: validity policy, coverage, readiness, precision) (the skip is the local backup round trip, which needs
  PostgreSQL client tools on the host; the same path runs as the production restore test). The full run takes
  5 to 12 minutes on the workstation; allow for that in any time limit.
- Frontend: TypeScript and ESLint clean; 18 of 18 unit tests pass; production build passes.
- Production after the 2026-12-11 update: evidence filtered to Comtrade 0.28 s (was 32.5 s); `/sources`
  0.2 s (was 1.5 s); `/modules/M4` 0.37 s; availability matrix 0.46 s.
- Interactive queries (local, 3.12M rows, median of 20): profile 11 ms, matrix 22 ms, series 23 ms,
  evidence page 274 ms; production evidence page 0.05–0.22 s.
- Processing: WFP ingestion about 870 rows/s; watch evaluation over 54 countries 6.5–13.7 s.
- Backup on production: 126 s on 2026-12-14 (database 76 s; dump 264 MB, objects 87 MB, 261 snapshot files;
  3,127,930 observations, migration 0014); copying the set off the server took about 6 minutes.
- Restore test on production: **passed**, 778 s in total (restore 692 s); checksums, row counts
  (3,124,473 observations), migration and all 208 snapshot files match.

## Acceptance criteria (§15)
| # | Criterion | Status |
|---|---|---|
| 1 | Documented start commands | Met (README; containers via `docker compose up -d --build`) |
| 2 | Routes and authentication keep working | Met (API tests; production sign-in confirmed) |
| 3 | 54 profiles with coverage and periods | Met (test + production check) |
| 4 | Authentic acquisition-to-display, safe refresh without duplicates | Met (WFP; re-run reports `no_change`) |
| 5 | Both pilot workflows persisted, reproducible, reviewable | Met for the pilot scope. Real-data dependency: no agreed baskets or household resource series, so affordability claims stay blocked (B3) |
| 6 | Missing denominator blocks affordability language; unit/grade mismatch blocks comparison | Met (tests) |
| 7 | Partial/expired assessments keep scope and history; official analysed populations preserved | **Partly met**: Cadre Harmonisé (19 countries, since 2026-12-12) keeps the population analysed and Phase 3+ per reference period, labels projections, flags analyses covering under half the usual population (`partial_area_coverage`), and a later cycle revises the same record with its history kept. IPC phases outside West and Central Africa still need the API key (B1). Modelled exposure is labelled as never an assessment population |
| 8 | Shared upstream records identified; revisions trigger recalculation or review | **Partly met**: revisions mark dependent products stale and evidence packs stay fixed (tests); shared upstream keys exist for population only |
| 9 | Raster coverage eligibility failure; forecast-skill gating | Met in tests with fixtures; no operational raster input yet |
| 10 | Failed refresh keeps accepted data and is actionable | Met (tests; failed jobs shown on Admin) |
| 11 | Restricted data and drafts protected in APIs, downloads, AI | Met (tests; restricted packs never sent to AI) |
| 12 | Automated validation cannot complete review; unauthorized publication fails | Met (tests) |
| 13 | Published content fixed after refresh; changes versioned | Met (tests) |
| 14 | Every published number resolves to a source value or a reproducible calculation | Met (claim check and lineage) |
| 15 | Works with AI off; unsupported generated claims surfaced | Met (AI-off path tested; AI enabled in production since 2026-12-11; claim validation tested) |
| 16 | Exports match the approved product | Met (exports rendered once per publication, with checksums) |
| 17 | Measured queries, a processing job and a restore | Met (benchmarks above; production restore test passed 2026-12-10) |

## Known limitations
- The rain and crop-stress rules are tested against harvests; the price, trade and forecast rules are not (B4).
- IPC acute malnutrition, JRC ASAP, GEOGLAM, IFPRI, ECAStats and FAO GIEWS prices are not connected.
- The off-site copy is manual and not yet in ECA storage: the 2026-12-14 set (`20261214T125833Z`) is on the
  operator's workstation, checksums verified against its manifest (BACKLOG P1-2).
- Production runs on small Render plans (`0.5c-512mb` API); the load test ran on a workstation only.
- Every API deploy briefly takes the API down (see *How to run it*).
- Affordability stays blocked: no country has household resource data (B3).
- The evidence-record 502 reported in the 11 Dec audit did not reproduce; failed page loads now retry once (B8).

## Next concrete tasks (in order)
1. Set outgoing email on `fsh-api` (`FSH_SMTP_HOST`, `FSH_SMTP_PORT`, `FSH_SMTP_USER`, `FSH_SMTP_PASSWORD`,
   `FSH_SMTP_FROM`; DEPLOYMENT.md §1) through an ECA relay or a transactional mail service. Until then the
   console works without email: copy invitation links and temporary passwords, download requested files.
   Then optionally point Render's health check at `/health/ready` (503 when the database is down).
2. Move the 2026-12-14 backup set from the workstation to ECA storage and decide the monthly routine (P1-2):
   where copies land, and who runs it. A scheduled task on a workstation can run the backup, copy the set and
   check the checksums (OPERATING_GUIDE §6).
3. CHIRPS v3: WFP confirmed it will not move the HDX rainfall files to v3, so the Hub computes v3 admin-1
   rainfall itself (`chirps-v3-admin1`, 2026-12-15). After the deploy, check that the scheduler's first loads
   catch up to the latest dekad (about 197 dekads left after the first chunk, so about 17 runs of 12 dekads within one refresh job). The first attempt at larger chunks ran the API out of memory twice (METHODS.md, *Memory*). The v2 series left the climate panel on
   2026-12-16 and stays stored as history. If COD-AB or UN boundaries change, rebuild the zones
   (`scripts/build_chirps_admin1.py`) and the baseline (`scripts/build_chirps_lta.py`, about 4 hours).
4. Confirm licences in a browser before public reuse: ILOSTAT, ASPIRE, PIP, JME, UNHCR (B5).
5. Keys are in Render (Comtrade, CDS, UCDP, DTM). ERA5-Land and DTM are built but `planned`:
   - ERA5-Land: loaded and operational (2026-12-16; GRIB headers carried expver 0001 to 2026-09 and 0005,
     flagged `prelim`, for 2026-10 and 2026-11). In the climate panel: national temperature anomaly and soil
     moisture % of average, 24-month charts, units warmer / drier than usual (z ≥ 1) and a per-unit table.
     Hyper-arid units (`low_baseline`, normal near 0 m3/m3, values up to about 5,000%) stay in the table, flagged,
     and are left out of the national % and the counts. Rebuilding the baseline on the server needs
     `app/registry/data/era5_land/` writable by `fsh` (the app folder is root-owned); per-year means are cached
     in `/data/cache/era5-land-lta`.
   - DTM: a first load stores rows restricted; public display needs IOM's data-sharing licence recorded in
     `FSH_DTM_PUBLIC_DISPLAY` and `FSH_DTM_LICENCE_REFERENCE` (B9).
   - UCDP: done 2026-12-18 (2010–2025, GED 26.1; all 54 member States shown after migration `0016`). Check
     that the 2026 Candidate months arrive with the next scheduled run (about 2026-12-25).
6. Review the first AI-assisted drafts against the claim check (export with `scripts/export_ai_drafts.py`).
7. Request the IPC API key for acute malnutrition (B1) and send the UNHCR query on current-year dating (B7; draft in [outreach/](outreach/2026-12-11-unhcr-current-year-figures.md)).
8. Start the long-lead agreements now, in parallel: national baskets and household resources (B3), DTM display
   permission (B9), HungerMap LIVE (B10), JRC ASAP (B2).
9. Ask ECA's map clearance to confirm the UN boundaries as drawn, in particular the Morocco - Western Sahara
   line, which is solid because UN BNDL types it international (METHODS.md, *Map boundaries*).
10. Notifications for review requests and overdue actions (needs an ECA mail relay; P2-9); email sign-up for new
   briefs follows the same relay (the public Atom feeds cover it until then).
11. Then P3: load test on Render, a session with a screen-reader user, review of the Arabic and Portuguese texts.

## Changes on 2026-12-24, later (M1 release review, Nigeria)
- **November 2026 Cadre Harmonisé.** No structured file holds it, so M1 shows a source notice: rounded figures and links
  to the CILSS documents, public only after a reviewer approves it. Also listed: NDHS 2024, IPC acute malnutrition and
  FEWS NET. The state tables of the CILSS booklet could not be read as text and were not reconciled. The IPC AMN figures
  come from the review itself; ipcinfo.org refuses automated access.
- **Availability and validity are separate.** The page says "No active assessment is loaded in M1" and gives the source
  file's date, the last import and the period held. The System Monitor reports a listed cycle that is not loaded.
- **Nutrition.** One versioned target definition; the number of stunted children is shown beside the SDG 2.2.1
  prevalence; NDHS 2024 stays apart from the JME (March 2025 edition, latest Nigerian survey 2021); acute malnutrition
  has its own subsection.
- **Wording and exports.** "Broad coverage", selected-year counts, and interval overlap described as not a formal test.
  CSV files carry unit, denominator, availability, status and missing rows; PDF and PNG state the denominator, the
  number of countries without a value and that the map is not a reviewed publication.
- **New source.** FAO DIEM food consumption and reduced coping per surveyed area (six Nigerian states, September 2025).
  The scheduler loads it after the deploy.
- **Migration** `0017` adds one small table (`source_notice_reviews`).
- **Checked locally**: the review's acceptance figures, the approval flow, English, French and phone views, the exports,
  and a Nigeria brief from draft through review to publication on a copy of the data.
- **To do after the deploy**: a reviewer compares each notice with its document and approves it.

## Changes on 2026-12-24 (refresh jobs stopped the production API)
- **Found.** Since about 2026-12-17 the food-price refresh stopped at CAF and, since 2026-12-19, the rainfall (CHIRPS v2)
  refresh at DZA. Each time the API restarted with them (8 failed jobs in 24 h), and each retry, six hours later,
  started again from the first country. In production on 2026-12-24, food prices in 42 of 46 countries were last
  refreshed on 2026-12-09, and rainfall from DZA onwards on 2026-12-14. `/health` still gave `sources_late: 0`,
  because a source counts as fresh when any one country succeeds; the only sign was `failed_jobs_24h`.
- **Cause.** Memory (no kill record was available in production, but under a 230 MB limit, about what the API leaves
  free, the previous code is killed on the same two countries). The API uses about
  280 of 512 MB. Parsing DZA's rainfall file alone took about 600 MB, and the upsert held every existing row of a
  release as an object.
- **Fix.** Price and rainfall files are read in chunks; price, rainfall and JME releases are harmonized in parts;
  every upsert works in batches of 2,000 rows, still in one transaction. A refresh starts with the country
  attempted longest ago, so one that fails cannot block the rest. The job process asks Linux to be stopped before
  the API if memory runs out. Parser output is identical to the previous code on nine real releases.
  Peak under the same 230 MB limit, one load per process: CAF prices 167 MB, DZA rainfall 170, JME 182, GMB prices
  (165,844 rows, the largest file) 211, so GMB is close to the limit.
- **Partly refreshed sources.** `/health` now gives `sources_behind` and, per source, how many countries (or files)
  missed their refresh. A country is behind when its last success is older than the refresh interval plus one day
  (food prices 9 days, FAO ASI and rainfall 6); the provider's cadence alone (35 days for prices) would have hidden this
  for weeks. System Monitor shows such a source as *lagging* and names the countries.
- **Food prices after the fix.** The scheduled refresh of 14:02 UTC went through all 46 countries (10 with new data,
  36 unchanged) with no memory kill. CAF, where it used to stop, was among them. The container stood at about 485 of
  512 MB during the job.
- **Rainfall and crop stress after the fix.** Rainfall completed on 2026-12-24 at 16:44 UTC (39 countries with new data,
  13 unchanged). The FAO crop-stress retry of 16:00 UTC was cut off when the API restarted at 16:01, as it began Uganda;
  the cause was not recorded, so memory cannot be ruled out. The retry of 22:01 completed, Uganda included. On 2026-12-25
  `/health` lists no source as late, overdue or behind.

## Changes on 2026-12-24 and 25 (IPC adapter)
Method in METHODS.md (*IPC analyses outside the Cadre Harmonisé*).
- **Loaded.** `ipc-hdx-afi` brings acute food insecurity figures to 18 more countries, and newer ones to the Central
  African Republic. All 638 values were compared with the source file; one differs on purpose (Sudan, June-September
  2026: the population analysed was wrong in the file).
- **Unchanged.** Cadre Harmonisé countries keep the FSNWG figures.
- **Landing map.** Analyses covering under 80% of the population or ended over 24 months ago are no longer coloured. Côte
  d'Ivoire and Togo leave the map for this reason, as on the M1 map.
- **Part of a country in force.** When only such an analysis is running (Sudan), M1 says so in its own sentence.
- **Limits.** Ethiopia and Angola have no analysis after 2021 in the file. Kenya, Uganda, Tanzania, Lesotho and others are
  analysed for part of the population, so the M1 map shows them only with "Include partial-coverage assessments".
- **Memory.** The load adds about 80 MB at its peak (measured locally).

## Changes on 2026-12-25 (notices in briefs, FEWS NET)
Methods in METHODS.md (*source notices*; *FEWS NET's own assessment*).
- **Briefs quote approved source notices.** They appear as cited gaps, frozen in the evidence pack. A brief cannot be
  published once a notice it cites is withdrawn or edited.
- **FEWS NET in M1.** A section of its own shows the phase maps (current, near term, medium term) and the monthly range of
  people in Phase 3 or above. Nothing else on the page uses them. Both sources load by themselves after the deploy.
- **Checked locally.** 68 maps for 23 countries match the source files in phases, assistance marks and settlement points,
  with no errors. 3,526 monthly ranges loaded.
- **Load time.** In production both jobs finished in under 3 minutes each (2026-12-25). From the office connection each
  load took about 11 minutes.
- **Memory.** The map load adds about 67 MB at its peak (measured locally, download from disk).
- **Gaps in the source.** No current estimates exist for December 2024 to October 2025. The page shows the projections
  published for December to May and leaves June to October 2025 empty.
- **Reviewer.** The text of the FEWS NET notice for Nigeria changed, so it needs approval in its new wording.

## Changes on 2026-12-28 (API memory)
- **Found.** The API restarted on 2026-12-25 at 21:09 UTC, within 5 seconds of the CHIRPS v3 job starting. No kill record
  exists, so memory is the likely cause, not a proven one. Local tests in Linux then showed a larger problem: after a
  restart or a data load, visitors arriving together each rebuilt the same all-country results (up to about 116 MB each).
- **Fix.** One shared build at a time (`backend/app/services/builds.py`): the first request builds, the others wait and
  reuse it. pandas, numpy, openpyxl and rasterio are imported only where they are used. The image sets `MALLOC_ARENA_MAX=2`.
- **Measured** (Linux container, Python 3.11, local data):

  | | Before | After |
  |---|---|---|
  | API at start | 188 MB | 102 MB |
  | API after 50 requests, 8 at a time | 956 MB | 302 MB |
  | Job process at start | 150 MB | 63 MB |
  | 115 mixed requests under a 512 MB limit | killed | all answered, 309 MB |

## Changes on 2026-12-28, later (commodity list)

- `/api/v1/commodities` counted the whole observations table on every call (about 27 s in production). It now reads
  a new summary, `commodity_records` (migration `0018`): every record that names a commodity, whatever its indicator
  or availability, per commodity, indicator, country and market. `commodity_coverage` could not be used: it holds
  available market prices only.
- Old and new answers were compared on the development data (3.2 million records): the full list, 54 countries and
  3,326 country-market pairs, no differences. The full list takes under 0.2 s there.
- The summary is refreshed with the others after each successful load, which adds one more scan of the observations
  to a job (4.5 s in development; expect longer in production).
- Records marked restricted are now left out of the list for callers without access. No commodity record was
  restricted when this changed, so the public list is the same.

## Changes on 2026-12-28, evening (automated accessibility scan)

- 19 public pages were scanned with axe-core 4.14.1 (WCAG 2.2 A and AA, plus best practices), some at phone width
  and in French. No colour-contrast failures. Signed-in pages were not scanned, and there was no screen-reader test:
  the audit in BACKLOG 17 stays open.
- Fixed: maps whose countries are links are now a named group instead of an image (an image hides its links from
  screen readers); charts read by keyboard have a role; the language link's name includes the text shown; duplicate
  region names; two heading levels; links in table row headings are at least 24px tall.
- `/sources` no longer scrolls sideways (it was 392px too wide on a 1280px screen, 998px on a phone).
- Country, commodity, module and REC pages carry the name in the browser title, not only the code.
- Every page title, the site name in it and the site description follow the reader's language (`pageTitle` in
  `frontend/lib/locale-server.ts`); titles reuse the translated headings.
- Left: in the ranked bars, a country name cut short on screen ("Democratic Repub...") keeps its full name for
  screen readers, which the scanner reports.

## Changes on 2026-12-29 (accessibility scan of the signed-in pages)
Same scanner, run locally against the development database with writes blocked: account, administration (all tabs and
monitor views), workbench, review, decisions, early warning and briefs, as admin, analyst and reviewer; some also at
phone width, in dark mode and in French.
- `/early-warning` lists 25 alerts by default (was 100; up to 500 can be chosen), and builds long evidence lists, the
  history and the review form only when opened: 21,512 page elements before, 2,762 after, in development data.
- Sections no longer share a name with the table inside them; chart headings in user analytics follow the heading
  order; brief text in the review workspace can be scrolled with the keyboard; evidence links are at least 24px tall.
- Not covered: a screen-reader pass (BACKLOG 17), and forms or dialogs that only appear after a record is saved.

## Changes on 2026-12-31 (memory of the food price refresh)
- `CsvRecords` (prices, WFP rainfall, DIEM, IPC) reads with the standard library instead of pandas, and rows are written
  1,000 at a time instead of 2,000 (all loaders). Same records on all 99 stored price, rainfall and DIEM files, same IPC result.
- Rwanda prices (157,793 rows), Linux container with a 512 MB limit: the load's own peak was 210-237 MB, now 134-142 MB.
  With the API in the same container: 459 MB in total before, 386 MB now (the API itself varied by about 30 MB between runs).
- A CSV cut off inside a quoted cell, or with text after a closing quote, is refused. Batches of 500 saved another 9-19 MB
  but took about 1.6 times as long in the database.

## Changes on 2026-12-30 (M1 policy briefs, memory of two loaders)
- **Policy briefs** for M1: `/briefs/new?country=NGA` (linked from section 12 of the M1 page) and a nine-step workflow
  on the brief page, in English and French. Method: METHODS, *M1 policy briefs*. Migration `0019_policy_briefs` adds
  `brief_versions.decision` and `.recommendations`, `brief_signoffs` and `brief_clearances`; existing briefs and their
  hashes are unchanged. The plain country brief (`POST /food-security/{iso3}/brief`) stays.
- **Lists for the decision fields** (later the same day): question, who decides, aim, why now, stakes, other readers, title,
  waiver reason and "who acts" are chosen from lists that follow the subject, the purpose and what M1 holds for the
  country; own words stay possible. Two subjects added (long-term food insecurity, monitoring and data) and two purposes
  (preparing for the season, plan or budget). No migration.
- **One page** (later still): the nine steps are the same before and after the brief is created, and everything is done in them:
  text editing (4), implications (5), recommendations (6), checks, corrections, sign-off and submission (7), section review and
  release (8), publication (9). `/review` still lists the queue. "Fix with AI" proposes corrections of failed checks
  (`POST /briefs/{id}/ai` with task `fix`, accepted with `PUT /briefs/{id}/fix`); it needs the AI settings, as before. Figures are
  chosen from cards that show the value and its sentence. No migration.
- **Seasonal outlook**: dataset `noaa-nmme-seasonal` (METHODS, *Seasonal outlook*), in the climate panel of the country and M5 pages.
  The scheduler loads it by itself, without a key. Loading took 157 MB of memory at its peak in a local run.
- Reviewer assignment stays advisory: any reviewer may clear.
  The details of a check and the server's messages are in English; their titles are translated.
- **All briefs**: a four-digit count with a unit ("5000 people") no longer passes the claim check as a year.
- **Memory of loads.** With the API in the same 512 MB, the crop file (FAOSTAT QCL) was stopped by the system in a local
  test. QCL and ASIS now read their files in chunks and only the columns they use, with the same rows, issues and totals
  on seven real files. Beside the API: crops 455 MiB in total. Tightest load measured: Rwanda prices, 492 MiB.

## Changes on 2026-12-30, later (forecast accuracy, rules, new sources, maps, speed, languages)
Methods and results in METHODS.md.
- **Forecast accuracy.** NOAA's past forecasts are compared with CHIRPS v3 per country, season and lead
  (`scripts/build_outlook_skill.py`, result in `registry/data/nmme_skill.json`). One month ahead, 72 of 435 tested
  country-seasons are confirmed better than the usual odds. The climate panel says which; W-FCST-01 uses only those.
- **Alert rules.** W-RAIN-01 and W-ASI-01 are version 2.0.0. The old ones were on in almost every year. The new ones
  were chosen on earlier years and tested on later ones: about 60% of bad harvests caught, on in 33% and 23% of the
  other years, and about three alerts in four not followed by a bad harvest. `scripts/build_rule_evaluation.py`.
- **New sources**, all per admin-1 unit except the last: `noaa-star-vhi`, `worldpop-admin1`, `fao-wapor-aeti`,
  `wb-rtfp-national`. They load by themselves on the scheduler after deployment.
- **Second outlook.** `c3s-seas5-seasonal` is written and tested on synthetic files only. It needs the licences
  accepted on the CDS account, then one first load by hand.
- **Memory of the population load.** The first real load used 5.6 GB: Eritrea's file covers most of the globe and was
  read in one piece. It is now read in windows: 164 MB, same sums in the other 53 countries.
  WaPOR reads the file's own 1.3 km copy instead of about 1 GB a year at 300 m. World Bank downloads resume when cut.
  Serving ten countries' pages, the API uses 217 MB against 210 MB before this work.
- **Speed.** `services/public_cache.py` keeps the finished public answers until the data change (at most 10 minutes).
  Local test, 50 visitors at once: median 3.9 s without it, 0.07 s with it. `scripts/loadtest.py`; not run on Render.
- **REC maps, sign-in.** Each REC page has a membership map. The session is now in a cookie that scripts cannot read,
  so everyone must sign in once more after deployment.
- **Languages and screen readers.** Arabic and Portuguese (see *What works*); 49 tables got a name and the review
  links say which brief they open.
  On phones the help bubbles of Module 1 closed at the same tap that opened them: fixed.
- **Not possible:** FAO GIEWS prices (no open API address found), ECAStats (server error 502), IFPRI (unreachable),
  GEOGLAM (404), JRC ASAP (blocked).

## Changes on 2026-12-19 (Mali and Burkina Faso admin-1, JME breakdowns)
Method in METHODS.md (*M1 subnational view*: redrawn regions; *Child nutrition by population group*; JME
adapter notes).
- **Mali and Burkina Faso in the admin-1 view.** The CH still names the regions in use before Mali's 2023 and
  Burkina Faso's 2025 reforms, so these two countries had 2 of 9 and 0 of 13 regions placed. The CH areas are
  the former cercles and provinces, and each one wholly inside a new region is now placed there
  (`m1-subnational/1.1.0`). The table is built offline by `backend/scripts/build_reform_crosswalk.py` from COD-AB
  (HDX `cod-ab-mli`, `cod-ab-bfa`) and geoBoundaries 2017 ADM2, and committed as
  `backend/app/registry/data/admin1/reform_crosswalk.json`.
  - Burkina Faso: all 45 provinces placed in the 17 regions; nothing left out.
  - Mali: 46 of 50 cercles plus Taoudenit placed; Bla, Kati and Tenenkou were split between regions by the
    reform and are not apportioned (about 2.5 million of 25.6 million people analysed in the latest analyses);
    the five regions they touch are marked incomplete (dotted outline, a note). Tombouctou is placed only when
    the analysis lists Taoudenit apart (since 2021).
  - To rebuild after a boundary update: download the two COD-AB geodatabases and the two geoBoundaries ADM2
    files into one folder and run `python scripts/build_reform_crosswalk.py <folder> <folder>` (needs pyogrio and
    shapely, like `build_admin1_map.py`).
- **JME breakdowns** (`unicef-jme/1.1.0`). The adapter now also loads survey stunting, wasting and overweight by
  sex, residence, wealth quintile and mother's education; the modelled stunting and overweight series by sex;
  and the under-five population (UN WPP via the UNICEF DM dataflow). Breakdowns have their own indicator ids, so
  no national figure can pick up a group. Six new indicators; the container seeds them on start. Live pull on
  2026-12-19: 18,828 rows, no errors (15,083 new rows locally).
  - New endpoint `GET /api/v1/food-security/{iso3}/nutrition-groups` and a table "Who is most affected" in the
    nutrition section (EN/FR): per measure, the latest survey with sex, residence and wealth together, its total
    and groups with 95% intervals, and the modelled series by sex.
  - Not yet: age-group breakdowns and the population-weighted regional child-nutrition figure (the under-five
    population is loaded for it).
- **In production (`9c81c65`, 2026-12-19):** JME load run over SSH
  (`python -m app.cli ingest unicef-jme-nutrition --country AFRICA`): succeeded, 18,828 rows, 0 errors,
  15,083 inserted, 3,745 metadata refreshed, 0 revised, 128 s. Checked over public HTTP: Nigeria DHS 2018
  (stunting 36.8%; poorest fifth 55.4%, richest 16.8%; rural 44.8%, urban 26.8%), Mali DHS 2018, Burkina
  Faso DHS 2021, Kenya DHS 2022, modelled 2024 by sex. Subnational method 1.1.0: Mali 20 regions (latest
  analyses: five incomplete, Kati, Bla and Tenenkou unplaced, 2,469,762 people), Burkina Faso 17 regions,
  nothing unplaced. The web bundle carries the new table and the map note.
- **Age bands** (`unicef-jme/1.2.0`, 2026-12-21). Survey stunting, wasting and overweight by age: 0-5, 6-11,
  12-23, 24-35, 36-47 and 48-59 months, one partition of 0-59 months; JME's overlapping bands (6- and
  12-month, 0-23, 24-59) are neither requested nor read. Shown in the same table, after sex, with a note that
  the bands compare children of different ages in one survey. Live pull locally: 24,720 rows, no errors, 5,892
  new age rows (the 18,828 others only relabelled with the new method version); 53 countries have a survey
  table and all 53 carry the six bands.
  - **In production (`f584eaf`, 2026-12-21):** JME load run again over SSH: succeeded, 24,720 rows, 0 errors,
    5,892 inserted, 18,828 metadata refreshed, 0 revised, 139 s (same checksum as the local pull). Checked over
    public HTTP: all 53 countries with a survey table show the six age bands (Nigeria DHS 2018 stunting 18.7% at
    0-5 months, 47.2% at 24-35); the web bundle carries the age note.
- **Regional child-nutrition estimate** (2026-12-21). In *Regional patterns*, modelled stunting and overweight
  now get a population-weighted group line, weighted by the under-five population of the same year (the
  overview serves `population_under5` by year). UNICEF DM ends at 2023, so 2024 is weighted by 2023; the chart
  and the note name the weight year (at most two years back). Survey series keep the median: their years
  differ by country. Checked against UNICEF's published ECA group figures (`SDGRC_ECA_*`): stunting within 0.15
  points for every group but ECOWAS (UNICEF's 12 members against the snapshot's 15) and mineral-rich;
  overweight in groups with North Africa runs above UNICEF's (whose regional figures are a later release).
  Frontend only plus one overview field: `frontend/lib/m1.ts` (`WEIGHT_BASE`, `under5Weight`),
  `components/foodsec/m1/Patterns.tsx`, `lib/i18n-m1.ts`; `backend/app/services/food_security.py`.
  - **In production (`e8916b6`, 2026-12-22):** deployed in about a minute; no data load needed. Checked over
    public HTTP: the overview serves under-five populations for all 54 countries (2000-2023); estimates
    recomputed from it match the local ones (Africa stunting 34.03 in 2012, 30.21 in 2024; West Africa overweight
    2.23 in 2024). In the browser: Africa stunting (English) and West Africa overweight (French) draw the
    weighted line with the 2023 weight year named; survey wasting keeps the median; no console errors.
- **M1 implementation review of 2026-12-23** (reviewer's checklist; done the same day, local checks below):
  - *Nutrition targets corrected (P0).* WHO's adopted 2030 targets (WHA78, 2025, 2012 baseline; checked on
    data.who.int): stunting −40% in the *number* of children (was −50%), wasting and overweight below 5% (was
    3%, the 2019 discussion paper's values). "Below" is strict; a country without JME numbers reads insufficient
    data (the prevalence stand-in is gone). The straight-line path is labelled a Hub method. Every status carries
    its year; a met target says one estimate does not show it is maintained; an interval that contains the target
    is stated (Ethiopia overweight 2024, 3.3% [2.0–5.6]); a survey past its stale age says "as of" (Ethiopia
    wasting 2019). Africa now: stunting numbers 4 met, 5 on track, 45 off track; wasting 19, 7, 16, 12
    insufficient; overweight 33, 1, 20.
  - *History apart from applicability (P0).* The summary and every acute map layer state, for the comparison
    group, the countries with CH/IPC assessments, those the map shows by default and those with an assessment in
    force on the as-of date (Africa on 23 Dec 2026: 19, 17, 0).
  - *One validity policy (P0).* Section 13 reads acute measures by their reference period; the 400- and 1,095-day
    cutoffs are shown for other measures only, labelled data age. New `tests/test_m1_validity_boundaries.py`:
    the day before, first day, last day and day after a period, current and projected.
  - *Availability notices (P1)* are built from the data: each measure without a value gets its reason; "not
    loaded" lists IPC outside the CH countries (only where the country has no CH analysis), WFP consumption and
    coping, and admin-2 boundaries. The stale "age groups and weighted figure not shown yet" line is gone.
  - *Uncertainty (P1).* The observations list now carries `uncertainty`, so the Nutrition baseline (M1) table and
    chart show the same interval as the card (Ethiopia modelled stunting 2024: 35.5, 31.1–40.2).
  - *Labels and filters (P1).* The ranking names the selected year; UCDP tiles read "latest 12 months available"
    and a calendar year is named as "the latest year available". Changing group then year in quick succession
    lost the group: the URL sync replaced the URL while the group navigation was pending, which cancelled it; it
    now waits for the navigation (checked at 50, 150 and 400 ms, then after a reload).
  - *Exports (P1).* Both CSVs gain the population analysed (the acute denominator); map PNG and PDF already carry
    the period, validity, coverage, source and UN disclaimer. Not tested here: the PDF and PNG files themselves,
    and the signed-in review workflow with a test brief (needs a reviewer account in production).
  - *Not done, blocked:* direct IPC ingestion (no key, B1); FEWS NET outlooks, WFP consumption and coping, DIEM,
    official admin-2 polygons (licences and boundaries).
- **SDG 2.2.1 by number of children** (`unicef-jme/1.3.0`, 2026-12-23). The stunting target is a number (half
  the 2012 number by 2030), so 2.2.1 is now read against JME's own modelled numbers
  (`NT_ANT_HAZ_NE2_MOD_NUMTH`, thousands, 95% bounds; `stunted_children_modelled`, in children), not half the
  2012 prevalence. The overview serves them as `sdg_numbers`, kept out of `series` so they are never a map,
  ranking or findings measure. The chart's axis and table read in children (Nigeria 11.52 M in 2012, 11.44 M in
  2024, target 5.76 M: off track); the prevalence target stays as a fallback where the numbers are not loaded.
  Local pull: 26,070 rows, 0 errors, 1,350 new (54 countries, 2000-2024). Africa: 46 off track, 6 on track, 2
  met (with the proxy 46, 7, 1); Cabo Verde moves to met, Eswatini to on track, the Gambia to off track. The sum
  of the 54 countries equals UNICEF's ECA total within 0.01 million (61.66 M in 2012, 64.77 M in 2024). The
  French page now says "ODD" for SDG.
  - **In production (`d1b135a`, 2026-12-23):** the API deployed in 158 s. The JME load over SSH failed three
    times: each run restarted the API container (512 MB limit, most likely out of memory; the same load
    succeeded on 2026-12-21), about a minute down each time. It was then run from the operator's workstation
    against the production database (an inbound PostgreSQL rule for that IP added in Render for the run):
    succeeded, 26,070 rows, 0 errors, 1,350 inserted, 24,720 metadata refreshed, 0 revised, 368 s, same checksum
    as the local pull; it also closed the 4 runs the restarts had left interrupted. The raw file was already in
    `/data/objects` (saved by the first SSH attempt, same checksum). Checked over public HTTP: numbers for all 54
    countries, 2000-2024; statuses and totals as local (46 off track, 6 on track, 2 met; 61.66 M and 64.77 M). In
    the browser: Nigeria's 2.2.1 chart and table in children, English with Africa and French with West Africa
    ("ODD"), no console errors. The loader was rewritten on 2026-12-24 to work in parts (peak
    182 MB), so later loads fit beside the API.
- **Tests.** `tests/test_jme_groups.py` (breakdowns under their own ids, cross-tabulations and overlapping age
  bands refused, totals untouched, population multiplier, endpoint), three new tests in `tests/test_m1_subnational.py` (the table,
  Mali placement with splits and the Tombouctou condition, Burkina Faso with sub-areas and IDP groups).

## Changes on 2026-12-18 (M1 review and publication)
M1 results were computed on request and never reviewed. They can now be reviewed and published as country
briefs, through the same evidence-pack, review and publication rules as the M3 and M4 briefs. Method in
METHODS.md, *M1 country briefs: review and publication*.
- **Preparing a brief.** In section 12 of the M1 page, a signed-in analyst presses *Prepare a brief for review*
  (`POST /api/v1/food-security/{iso3}/brief`). The four M1 products are persisted as runs with their inputs and
  frozen into one evidence pack. The deterministic template then drafts the brief (workflow
  `food_security_situation`), and the browser opens it. Drafting reviews and publishes nothing; the brief then
  goes through submit, review by stage and publish as usual. A country with no eligible product is refused (422).
- **Template.** Findings cite every figure to the pack:
  - the current CH/IPC analysis and the projection, each with its reference period and validity in words;
  - the change since the previous comparable analysis, only when the two are comparable;
  - each nutrition, food-access and diet-cost series with its period;
  - the measures side by side, as context only.

  Gaps cover: no analysis in force, partial-coverage analyses and ineligible products. An affordability word
  passes the claim check only in a sentence citing FAO's published healthy-diet measures.
- **What the public sees.** Drafts stay internal. The M1 page says the figures are not reviewed until a brief is
  published, then links to it (`brief` in the summary; `GET /api/v1/food-security/{iso3}/briefs`). Readiness
  counts published M1 briefs (stage "published").
- **Also fixed.** Duplicate React keys in the SDG chart when a year holds two points (Nigeria, 2018).
- **Deployed** as `8d57687` on 2026-12-19 and checked over public HTTP: the brief lists for NGA, KEN and MLI are
  empty, the NGA summary carries `brief: null`, readiness gives the new review wording, an unsigned POST is
  refused (401) and the site serves the new box. Screenshots `22`–`22zd`, `m5`, `m6` retaken from production;
  `22ze`–`22zg` from a local stack. `22zh`–`22zl` (Mali and Burkina Faso admin-1, nutrition by group) from
  production on 2026-12-21.
- **Tests.** `tests/test_m1_briefs.py`: draft with citations and validity wording, the affordability rule, the
  full review and publication path, the public view before and after, and the 422 refusal. Full suite: 257
  passed, 1 skipped.

## Changes on 2026-12-17, later (M1 features: admin-1 view, map tools, new charts)
From a second review of the M1 dashboard. Method in METHODS.md, *M1 subnational (admin-1) view* and *M1
dashboard: views added on 2026-12-17*.
- **Executive summary.** Each card shows a mini trend, a reference-period label and a CI tooltip. The direction
  of change sits on its own line, apart from whether it is beyond the published uncertainty. Selecting a card's
  title sets the indicator in the filters, the map and the comparison.
- **Map.**
  - Zoom, pan, reset and zoom-to-country.
  - An optional relief basemap (Natural Earth, public domain, no borders).
  - Year or indicator titles above compared maps.
  - A second indicator beside the first (`layer2=` in the URL).
  - A visible warning when the layer has no value for some member States.
- **Acute.**
  - Phase 1–5 history as stacked columns, with the change per phase between assessments.
  - The days since each reference period ended, or until it ends.
  - A comparability check between consecutive periods: at least 95% of areas in common, population within 10%,
    same coverage class.
- **Admin-1 view** (`GET /api/v1/food-security/{iso3}/subnational`, new). The CH area figures are summed into
  COD-AB admin-1 units, clipped to the UN polygons (`backend/app/registry/data/admin1/admin1_ch.json`,
  19 countries, 297 units). Units are matched by P-code and name together; whatever cannot be placed is listed
  with its reason.
  - IDP, refugee and camp groups are listed separately and never added to a unit.
  - Mali (2 of 9 CH regions placed) and Burkina Faso (0 of 13) match poorly because of their 2025 regional
    reforms: the current COD-AB boundaries postdate the CH areas.
- **New sections.** *Regional patterns*: a country × year heatmap, regional trends with a population-weighted
  estimate only where valid, a food access vs nutrition scatter and four small maps. *Progress towards the 2030
  targets*: SDG 2.1.1, 2.2.1 and 2.2.2 charts and a status per country.
- **Overview** now carries each country's latest total population (`population`), used for the weighted
  estimates.
- **Not done:** AI interpretation stays deferred; the rule-based findings are unchanged.
- **Deployed 2026-12-18** (`634ee1a`). Checked in production with public requests:
  - the admin-1 endpoint (Nigeria 37 units, 28 with a value, 34 assessments; Kenya 200 with a reason; a
    non-member code 404) and CORS for the Vercel origin;
  - the overview's population, the relief image and the new page sections;
  - a 5-minute soak (overview and three admin-1 views every 20 s): 56 of 56 answered, warm in 0.2–2.7 s.
  - Shortly after the deploy two requests were dropped and one overview took 21 s (cache rebuilt). Most likely
    a data load changing the cache key, but not confirmed; if it recurs, check the System Monitor for API
    restarts (the API runs on 512 MB).
  - Screenshots `22`–`22zc`, `m5` and `m6` retaken the same day.
- **UCDP reload (2026-12-18):** run over SSH at the user's request (`run-job refresh:ucdp-ged`, 590 s, 422 API
  requests, GED 26.1 for 2010–2025 in four chunks; the 2026 Candidate months load on the next run). Afterwards
  22 member States showed figures (Mali: 2,157 deaths in the last 12 months), but 32 still read "being reloaded",
  among them Nigeria, Sudan, DR Congo, Somalia and Ethiopia.
  - **Cause, a pipeline bug:** a provider revision updated the value but kept the row's earlier
    `method_version`. Every month whose value the reload changed (zeros from the faulty first load replaced by
    real counts) still read `ucdp-ged/1.0.0`, and M1 hides a country while any row names an earlier method.
    Countries whose values did not change (all zeros, and Mali, Gambia, Senegal) were shown.
  - **Fix:** a revision now takes the run's method version and validation status
    (`app/pipeline/runner.py`). Migration `0016` relabels the rows left behind: a revised row whose release's
    unrevised rows all carry another method takes theirs (UCDP and Cadre Harmonisé, the only adapters past 1.0.0;
    values untouched). Two tests reproduce the case and fail without the fix.
  - **Checked after the deploy (`4d9ca46`, 2026-12-18):** all 54 member States show conflict figures, none
    "being reloaded"; 28 recorded zero deaths in the last 12 months. Deaths in the 12 months to December 2025:
    Sudan 75,174 (North Darfur 67,150, El Fasher), DR Congo 9,172, Ethiopia 5,458, Burkina Faso 4,441,
    Nigeria 4,158 (Borno 2,048), Somalia 3,872, Mali 2,157, Niger 1,117, Tanzania 1,009 (6 the year before:
    the October 2025 election violence).

## Changes on 2026-12-17 (M1 review: validity, coverage, readiness, precision)
Six issues from an external review of the M1 dashboard, fixed in one change. Method in METHODS.md, *M1
validity policy* and *Readiness of the M1 products*.
- **Expired assessments were shown as current.**
  - One validity policy (`backend/app/analytics/validity.py`, served in the overview as `validity_policy`)
    gives each CH/IPC assessment three separate attributes:
    - type: current analysis or projection;
    - validity: active, upcoming, historical or expired projection, decided by the reference period alone;
    - coverage: full, partial or unknown.
  - Nigeria now reads: "No currently valid assessment available...". Its expired June–August 2026 projection
    is a limitation, not a "worsening" concern.
  - `acute_fi_situation` and `assessment_timeline` are now at method 1.1.0.
- **Partial coverage distorted comparisons.**
  - The map, ranking and change layer leave out partial-coverage analyses unless the new filter switch
    includes them (`partial=1`).
  - Medians count full-coverage values only. The page says how many countries count and how many are left
    out or hidden.
  - The coverage is written beside every acute value in the ranking.
  - Côte d'Ivoire and Togo (latest analyses cover about 75% of the population) are hatched on the default map,
    with a tooltip explaining why.
- **Conflicting freshness rules.** The 18-month and 548-day rules are gone from the backend, the frontend
  texts, the product definition and the map's validity note.
- **Product eligibility unresolved.**
  - Readiness evaluates the four M1 products for every member State, as the dashboard computes them (cached
    per data fingerprint), and gives:
    - the time of the last calculation;
    - the eligible and ineligible counts, with the failed checks and reasons;
    - the method and input versions;
    - the review status (not reviewed) and publication status (no brief workflow).
  - Locally: acute 19 eligible, profile 53, comparison 50.
- **National shading by the most severe area.**
  - The layer is renamed *Most severe area phase (context only)* and moved last among the acute layers.
  - It carries a permanent warning: on the page, in the tooltip, in the PNG/PDF export notes and in its CSV.
  - The acute layers are listed in order of authority.
- **Precision.** Shares are kept to 4 decimals and rounded once, for display ("<0.01%" for a positive share
  below 0.01%). Series bounds are no longer pre-rounded, so the trend table and the profile agree (Ethiopia
  2024 stunting CI 31.1–40.2 in both).

## Changes on 2026-12-16, later (M1 situation map, phase breakdown, ERA5-Land, DTM)
- **Situation map.** 12 layers: official IPC/CH area classification (most severe area phase per country),
  people in a phase (graduated symbols), share in a phase, undernourishment, FIES moderate-or-severe and
  severe, stunting, wasting, healthy-diet unaffordability and cost, change over time (diverging) and assessment
  coverage. Current or projected, year slider, comparison year side by side, tooltips, a source and validity
  note, PNG and PDF export with the legend, notes and UN disclaimer. Layer, phase and comparison year are in the
  page address. Method in METHODS.md, *M1 dashboard*.
- **Complete acute classification.** People and % for Phases 1-5, 3+ and 4+, current and projected, each with a
  "show on the map" link; the areas by official phase, with Famine (an area classification) kept apart from
  Catastrophe (people in Phase 5); a table of every analysed area (`GET /food-security/{iso3}/areas`).
  Sub-national areas are **listed, not mapped**: the CH file publishes no boundaries.
- **CH adapter 1.1.0.** Keeps each area and its phases. The pipeline now re-processes an unchanged snapshot whose
  records carry an older method version. Production was reloaded over SSH on 2026-12-16 (`ingest
  fsnwg-cadre-harmonise`, 114 s): 1,114 records refreshed in place, no revisions; Nigeria's Sep-Dec 2025
  analysis now lists its 575 areas.
- **Rainfall.** The climate panel reads CHIRPS v3 only; the v2 series (WFP, 1989-2018 baseline) stays stored as
  history and is used only when asked for by dataset id.
- **ERA5-Land (`era5-land-admin1`) and IOM DTM (`iom-dtm-baseline`)** built. ERA5-Land became operational after
  its first load the same day; DTM stays `planned` (see the source table and *Next steps* 5). DTM rows are restricted until the licence is recorded; the evidence API no longer
  leaks `shared_upstream` for restricted rows.

## Changes on 2026-12-16 (UCDP conflict adapter)
- **`ucdp-ged` (A07).** Organized violence events and UCDP best-estimate deaths per member State and month, from
  the UCDP API with the token in `FSH_UCDP_TOKEN`. The yearly GED 26.1 covers 2010-2025; UCDP Candidate covers
  the months after it (the latest quarterly release, then the monthly ones), flagged `candidate`. Western
  Sahara and the undetermined areas are counted in no country. Method in METHODS.md, *UCDP organized violence*.
- **Not loaded yet.** The UCDP API has shown "Maintenance in progress" since 2026-12-14. The dataset is
  `sample-verified` with scope AFRICA, so the scheduler starts the first load by itself once the API answers.
  Each attempt uses a dozen of the 5,000 requests a day; a full first load uses about 200.
- **Pipeline.** A record whose value is unchanged now still takes the provider's new flags and attributes,
  without counting as a revision (stat `metadata_refreshed`). Before, a CHIRPS preliminary dekad that became
  final with the same value kept its `prelim` flag. The same rule clears `candidate` when the yearly UCDP
  release confirms a month.

## Changes on 2026-12-15, later (CHIRPS v3 rainfall, Module 1 phase A)
- **Rainfall on CHIRPS v3, computed by the Hub.** WFP is not moving its HDX rainfall files to v3, so the Hub
  reads the public v3 dekadal rasters (Source Cooperative) and computes admin-1 means and anomalies itself.
  - **Units: OCHA COD-AB, not geoBoundaries.** The open geoBoundaries release mislabelled Ethiopia's regions,
    and its licences are mixed. COD-AB (CC BY-IGO) covers the 54 countries and is clipped to the UN polygons.
  - **Baseline built by the Hub.** WFP's v3 long-term average is not public, so the Hub computes its own
    1991-2020 baseline from 1,080 rasters.
  - **Series kept apart.** The v2 series (1989-2018 baseline) is kept as history. Each country shows one
    series, v3 when it has data; the climate panel, early-warning page and rule W-RAIN-01 (1.1.0) name the
    series and baseline.
  - **Loading.** The first load runs in chunks of 12 dekads, to fit the 512 MB API host. The refresh job
    repeats until the series is current. rasterio and numpy are now API dependencies.
  - Method in METHODS.md, *CHIRPS v3 admin-1 rainfall*.
- **Module 1 phase A.**
  - **New sources.** FAOSTAT food security indicators and healthy-diet cost (bulk files, no account). Values
    FAO publishes as "<2.5" are stored with a `below_threshold` flag and shown as "below 2.5".
  - **Four products.** Acute situation (CH/IPC; partial-coverage analyses listed separately, not shown as
    national), assessment timeline, nutrition and diet profile, and measures side by side (context only).
  - **Where to see it.** A new panel on the M1 module page and every country profile, in EN and FR;
    `GET /api/v1/food-security/{iso3}/summary`.
  - **Not yet:** IPC API (key), sub-national CH/IPC areas. Conflict context: added to the M1 dashboard on
    2026-12-17 (section 5); figures for all 54 member States since the reload of 2026-12-18.
- **M1 dashboard (2026-12-16).** `/modules/M1` now opens on the country analysis, ordered by the questions a
  decision-maker asks: filters, executive summary, situation map, acute food insecurity, food access, nutrition,
  healthy diets, comparison, interpretation, then data and methodology (module documentation, product outputs
  and indicator coverage folded away at the end). Every chart has a table; the map keeps the UN disclaimer.
  Method in METHODS.md, *M1 dashboard*. Code: `frontend/components/foodsec/m1/`, `frontend/lib/m1.ts`.
- **CHIRPS v3 first production load done (2026-12-16).** One run of 556 s over SSH: 498,834 records, 54
  countries, 2021-01-01 to 2026-12-10; the API stayed up. The climate summary now serves v3 against the
  1991-2020 baseline.

## Changes on 2026-12-15 (administration console, text clean-up, landing page, country groupings)
- **Accounts:** public *Request access* (`/register`) creates a pending account; its owner confirms the
  address (48 h link), administrators are emailed only then, and approval is refused until the address is
  confirmed. Invitations (14-day links, one per address, shown once on screen); password reset by email
  (30 min, single use); profile (organisation, country, gender: optional, never inferred). Sign-out revokes
  the token on the server; *sign out all other sessions*; every status change, reset and password change ends
  the account's sessions. No answer reveals whether an address has an account. Migration `0015` backfills
  existing accounts as active and confirmed.
- **Data requests:** public form (`/request-data`, reference `REQ-<year>-<number>`), admin triage (status,
  priority, owner, internal target date, internal note vs message to the requester, history), closing needs a
  resolution; fulfilment in two steps: *Collect* (one CSV per indicator, restricted and demo records never,
  sources whose reuse is not confirmed withheld and listed) then *Send* (test to an administrator first).
- **API keys** for partners: shown once, stored as a hash, hourly limit per key (default 1,000), revocable;
  anonymous reads stay open.
- **System Monitor:** request ids on every response; unhandled errors and 5xx grouped into issues (4xx never
  counted; a recurrence after resolve comes back as *regression*); the web app reports its own failed API
  calls; public *Report a problem* page; deployments; health checks (database, email, AI, keys, scheduler) and
  per-source freshness. Old events and counters are purged by the daily metrics job.
- **Analytics:** tiles, registrations per month, sign-in recency, profile completeness, country, gender,
  role and organisation, with *Not stated* always shown.
- **CLI:** `approve-user` and `set-user-status`, audited as `cli:<user>`, with the same rules as the console.
- New light endpoint `GET /api/v1/indicators`. Screenshots `16`–`21` were taken on a local stack with sample
  data. Checked locally: every tab loads for an administrator, an analyst sees only Account and Data pipeline,
  a key issued in the console is shown once and cleared, and *Sign out* makes the old token answer 401.
- **Deployed** as `e5954b1`: migration `0015` ran on production and `/health/ready` answers 200. Outgoing email
  is not configured yet (next task 1).
- **Text clean-up** (`d875517`): no em dashes in visible text, English or French, including the emails and
  the briefs feed. Sentences use a colon, comma or semicolon; separators inside labels use the middle dot
  (`·`); date ranges use the en dash (`Jan 2020 – Dec 2024`); a missing value shows *n/a* (French *n.d.*)
  through `na(locale)` in `lib/format.ts`; an empty first option in a drop-down shows *None*. Write new text
  the same way. Links, headings and link-style buttons are no longer underlined; keyboard focus keeps its
  outline. Text stored in the database (brief titles, source labels) was not changed. Links are bold (600) so
  they do not rely on colour alone; in navigation menus only the current page is bold.
- **Landing page:** the hero heading starts level with *Find a country*; the country card under the map
  (facts, profile, evidence, share, CSV) was removed, so a map shape or a list entry opens the country profile;
  each border is one dark line (no casing, no outline on hover: the hovered country brightens instead); the UN
  disclaimer is an attribution line on the map (bottom left; below the map on a phone). Contacts
  hunegnaw@un.org and yonas.yigezu@un.org are in the footer (*Contact*) and in the FAQ answer on access and
  problems. Deployed as `9423315`.
- **ECA country groupings** (ECAStats snapshot, `eca-country-groupings` skill; METHODS.md *Country groupings*):
  30 groups in `backend/app/registry/data/country_groups.json`, checked at start-up and by 10 tests, served at
  `GET /api/v1/country-groups`. The landing filter (*Region or grouping*) lists them by category, the
  data-request form has *Add a grouping*, and country profiles list their groupings. EAC, ECOWAS, CEN-SAD and LDC
  carry their snapshot notes. Deployed as `8eaca82`: checked on production, the endpoint serves 5 + 8 + 17 groups, the Ethiopia
  profile lists 12 and the landing filter shows the three categories. *Add a grouping* was checked locally only.
- **Groupings everywhere**: the ECA groupings are now the Hub's only REC and regional membership. REC pages and
  profiles use them (EAC 7, ECOWAS 15, CEN-SAD 24, each with its caveat; the profile's membership-date picker is
  gone), and the REC list also shows the other 22 groupings with their members. The Countries page filter is
  *Region or grouping* (countries outside the grouping turn grey on the map; old `?subregion=` links still
  work), and the Overview geography filter and its CSV export take any grouping (`geo=grp:<id>`; old
  `geo=rec:<CODE>` links resolve to the same grouping). Country tables, country profiles, the briefs feed and the
  regional supply briefing read the same lists (the briefing output names its membership source). The dated REC
  list in `backend/app/registry/countries.py` stays as history only. Sidebar entry: *RECs and groupings*.
- **Maps and landing layout**: in-app maps (`AfricaMap`) draw each UN border as one white line (grey lines
  vanished on the darkest blue); the landing hero keeps its navy line. The landing page's four headline figures
  moved into the hero's left column (2 x 2, under *Open the platform*; on phones they still follow the map), and
  the FAQ is one closed block, *Frequently asked questions (8)*, opened by the *FAQ* link, `#faq-ai` and
  `#accessibility` (`OpenOnHash` opens the enclosing block).
- **Screenshots** `00`–`00f`, `m0`, `01d`, `02`, `03`, `06` and `m2` retaken from production (`e32c6f4`); the
  landing shots `00`–`00f` and `m0` were retaken again after the groupings went live, with `00g` showing a
  grouping selected (ECOWAS, with its snapshot note). All of these (`00`–`00g`, `m0`, `01d`, `02`, `03`, `06`,
  `m2`) were retaken from production once more after `dadde54` (white map borders, figures in the hero, FAQ
  block).

## Changes on 2026-12-14 (interactive landing page, UN boundaries, off-site backup)
- **In production**: checked after deployment. Map layers: stunting 54 countries, poverty 51, Phase 3+ 19,
  social assistance 46; price strip 34 series (median +0.7 %, latest month November 2026); Atom feeds answer
  for all countries and per country (404 for an unknown code). No brief is published yet, so the carousel shows
  its empty state.
- **Backup**: a fresh set (`20261214T125833Z`) was taken over SSH and copied to the operator's workstation
  with the 2026-12-10 set; both match their manifests' SHA-256 checksums.
- **Map**: an indicator switch (data coverage, stunting, poverty headcount, IPC/CH Phase 3+, social assistance
  coverage) with fixed bands, a legend, a hatched no-data pattern, a hover card per country and a region
  (REC) filter. Every value shows its period; the preview panel carries the same text for screen readers.
- Each country preview has Share and Download (CSV) buttons.
- **Removed the same day at the user's request**: the Compare countries table, the two priority-product
  entry forms and the "Where the data comes from" source list. Products start from the workbench; sources are
  on `/sources`. The top bar links Features, Modules, How it works and FAQ.
- **Price strip**: the median year-on-year change of the main food series by country and commodity, newest
  month first, with a pause button; static when the reader prefers reduced motion.
- **Briefs**: the latest-briefs carousel and its *Follow new briefs* panel were added, then removed the same day
  at the user's request. The Atom feeds stay available (`/api/v1/feeds/briefs.xml`, `?iso3=ETH` for one
  country) and quick search still finds published briefs; email sign-up waits for the mail relay (P2-9).
- **Cards**: every landing card is one link (the whole card is the target), lifts on hover and shows a focus
  ring around the card; links and forms inside a card still work. Principle cards lead to where the principle
  can be seen (evidence explorer, overview gaps, review steps, the AI answer in the FAQ, which opens from
  `/#faq-ai`); audience cards lead to the overview or to sign-in for the workbench, review queue or admin.
- **Navigation**: the sticky top bar highlights the section in view, has a mobile menu, a quick search
  (Ctrl+K / ⌘K) over countries, briefs, sections and pages, and a System/Light/Dark switch kept per browser.
- **Finishing touches**: hero figures count up when first seen (the server value stays in the page); sections
  fade in on scroll unless reduced motion is set; the landing page no longer scrolls sideways on phones.
- **UN boundaries**: every map now uses UN Geospatial geometry (BNDA areas, BNDL typed lines) instead of
  Natural Earth: undetermined boundaries dashed, Western Sahara separate, Halaib Triangle, Bir Tawil and the
  Ilemi area attributed to no country, UN disclaimer and credit (METHODS.md, *Map boundaries*). The UN data
  types the Morocco - Western Sahara line international, so it is drawn solid; borders outside Africa that the
  UN service returns for the map frame are left out.
- **API**: `/api/v1/landing/map`, `/landing/prices`, `/landing/briefs`, `/feeds/briefs.xml`, cached by data
  version (map 0.1 s, prices 1.4 s cold, 2 ms cached on the full local copy). Optional setting
  `FSH_PUBLIC_WEB_URL` for links in the feeds (defaults to the first https CORS origin).

## Changes on 2026-12-11 (landing page and overview)
- **Fixed**: M4 showed 54 of 54 countries with trade data because placeholders for missing values were
  counted (now 45 of 54); "Collecting" badges came from a family-wide flag instead of its components;
  UNHCR current-year rows showed as current; "Not reported to UN Comtrade" claimed more than the Hub knows
  (now "No record returned at retrieval"); a reported zero import was treated as missing.
- **Faster**: migration 0014 adds three listing indexes and a quality-flag summary view; `/sources` reads
  the coverage view instead of counting observations.
- **New**: shared readiness model, landing-page interactions, overview filters and exports, French module
  texts and indicator names (commits `323a6b0`, `753570e`; screenshots `eea4513`).
- **Security**: the sign-in return address now also rejects `/\host`, which browsers read as another site.
