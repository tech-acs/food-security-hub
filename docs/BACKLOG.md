# Remaining backlog (prioritized)

Last updated: 2026-12-14. P1 = do next; P2 = needed for wider use; P3 = improvements. "Blocked" items wait
on someone outside the team; the owner and next step are given.

## P1: do next
| # | Item | Why | Concrete task |
|---|---|---|---|
| 1 | ~~Restrict `fsh-db` network access~~ | Done 2026-12-10 | `0.0.0.0/0` removed; outside connections are refused |
| 2 | Off-site backup copy | Backups share the disk they protect | First copies made 2026-12-14 (sets `20261210T111043Z` and `20261214T125833Z`, checksums verified) to the operator's workstation. Still to do: move them to ECA storage and make it monthly; later automate to S3-compatible storage (`FSH_BACKUP_DIR` → object store) |
| 3 | ~~Second administrator~~ | Done 2026-12-11 | Two active admins in production |
| 4 | ~~AI assistance~~ | Enabled 2026-12-11 (Anthropic, 25 USD/month cap) | Review the first AI drafts against the claim check: an analyst runs `backend/scripts/export_ai_drafts.py` (read-only; password prompted, never stored) and the review reads the saved file under `data/ai-review/` |
| 5 | Comtrade subscription key | Preview mode caps records and calls | Free key → `FSH_COMTRADE_API_KEY`; re-run `refresh:comtrade-annual-bilateral` |
| 6 | ~~Sign-in rate limiting~~ | Done 2026-12-10 | 5 failures per account and 30 per address in 15 min; reset clears the lock |

## P2: needed for wider use
| # | Item | Concrete task |
|---|---|---|
| 7 | ~~Keyset pagination for deep evidence pages~~ | Done 2026-12-11: `after`/`before` cursors on the newest-first index; a page 2M rows deep went from 2.6 s to 27 ms locally |
| 8 | ~~"Assigned to me" review queue~~ | Done 2026-12-11: a reviewer per stage (advisory), set at submit or later; queue views "Assigned to me" / "Unassigned" / "All" |
| 9 | Notifications | Email or Teams message for review requests, new critical ops issues and overdue actions (needs an ECA mail relay). The same relay enables email alerts for new briefs; until then readers can follow the public Atom feeds (`/api/v1/feeds/briefs.xml`, added 2026-12-14) |
| 10 | API gaps found by the UI | `attrs` on observations; totals on paginated lists; alert counts that honour filters; admin-1 names on climate units (`missing_category` on matrix cells: done 2026-12-11) |
| 11 | Raster stack | rasterio added to the API 2026-12-15 and used for CHIRPS v3 (rasters read over HTTPS, no raster store needed). Still to do: VHI and WorldPop through the raster methods already tested, which need tiles in a raster store |
| 12 | CHIRPS v2 and MODIS continuity | Rainfall: WFP is not moving its HDX files to v3, so the Hub computes CHIRPS v3 admin-1 rainfall itself (`chirps-v3-admin1`, 2026-12-15; OCHA COD-AB units, Hub-built 1991-2020 baseline; METHODS.md). The v2 series stays as history with its own 1989-2018 baseline; the two are never mixed. Vegetation: move to VIIRS-based products before MODIS ends |
| 13 | Session store | Tokens live in `sessionStorage` plus a mirror cookie; consider HTTP-only cookies with CSRF protection |
| 14 | ~~Map in the overview~~; REC pages | Overview coverage map done 2026-12-11 (data recency per indicator); REC membership map still to do |
| 19 | ~~French product text~~ | Done 2026-12-11: product questions, methods, units and failure behaviour, indicator definitions, the commodity-screen method and the rainfall method are French in French mode (`frontend/lib/products-fr.ts`, `lib/indicators-fr.ts`). Stored run records keep the method text they were run with. Keep these files in step with `backend/app/analytics/registry.py` and `backend/app/registry/indicators.py` |
| 20 | Connect the remaining family components | Cadre Harmonisé (P04): adapter `fsnwg-cadre-harmonise` built 2026-12-12 (FSNWG file on HDX, CC BY, no key); loaded in production 2026-12-12 by the scheduler, which now does the first load of any verified single-file (scope AFRICA) source. ILOSTAT minimum wage and average earnings (`ilostat-wages`, A08) and ASPIRE coverage and adequacy (`wb-aspire`, A06) built 2026-12-12, no key; both loaded in production by the scheduler on 2026-12-12 (ILOSTAT 1,247 records, ASPIRE 541 after a retry through a World Bank API outage). Both licences still to confirm by hand (ILOSTAT terms page blocks automated fetches; ASPIRE pages state none). ILOSTAT wages are per worker and national, so they do not unblock household affordability (B3). Keys registered and set in Render (2026-12-16): ERA5-Land (Copernicus CDS token; licence CC BY since July 2025; adapter still to build) and UCDP (adapter `ucdp-ged` built 2026-12-16, CC BY 4.0; first load waits for the UCDP API, in maintenance since 2026-12-14). Need an agreement: DTM (key is self-service but public display needs IOM written permission) and HungerMap LIVE (no public API) — see B9, B10 |
| 21 | Seasonal forecasts | No forecast source connected; early-warning outlooks stay limited to observed data |

| 22 | FEWS NET layer | HDX files are CC BY and need no key (`fewsnet-hdx-classification`): build an adapter that keeps it a separate layer, never Cadre Harmonisé boundaries |
| 23 | Cadre Harmonisé November 2026, Nigeria | No structured file on 2026-12-24 (HDX FSNWG file of 2026-08-07, IPC file). The scheduler loads it once FSNWG updates its file; until then the reviewed source notice stands in |
| 24 | Notices in briefs | A Nigeria brief says that no active assessment is loaded, but does not mention an approved source notice |

## P3: improvements
| # | Item | Concrete task |
|---|---|---|
| 15 | Watch-rule tuning | After item B4: measure hit and false-alarm rates per rule and version |
| 16 | Load test | Concurrent users against Render's `0.5c-512mb`; decide on plan size |
| 17 | Accessibility audit | Screen-reader pass of the workbench and review workspace |
| 18 | More languages | Arabic (right-to-left layout check needed) and Portuguese strings |

## Blocked (outside the team)
| # | Dependency | Owner | Next step |
|---|---|---|---|
| B1 | IPC phases outside West and Central Africa | Team (no longer blocked) | IPC posts its published totals on HDX without a key (`global-acute-food-insecurity-country-data`, CC0, checked 2026-12-24; 18 member States outside the Cadre Harmonisé file, among them the Democratic Republic of the Congo and Uganda with periods in force): build an adapter on it. A key is still needed for acute malnutrition (IPC AMN); projections stay contextual (METHODS.md). Cadre Harmonisé (and CAR IPC) now come from the FSNWG file (P2-20) |
| B2 | JRC ASAP warnings | JRC | HTTP 403 from the development host; retest from Render or request access |
| B3 | National baskets/MEBs and household resource series (A08) | NSOs, ministries, WFP | Agree baskets per country; until then affordability language stays blocked by design. Since 2026-12-11 readiness counts WFP casual-labour wages (`wage_rate`) as an alternative resource input: in those countries the product gives wage terms of trade (labour days per basket), labelled as such, never household affordability. Only an illustrative analyst basket exists (ETH) |
| B4 | Reference event set for watch rules | Analysts | Agree past events per country and hazard to evaluate rules against |
| B5 | Licence confirmations | Data owners | Confirm PIP, JME and UNHCR terms; ASIS is non-commercial |
| B6 | WFP family registration | WFP | Confirm WFP VAM prices under family P01 and the `USD/LCU` direction assumption |
| B7 | UNHCR current-year reference period | UNHCR | Current-year rows are dated 31 December of a year not yet ended. UNHCR's API documentation says only "at the end of the year"; the methodology page returned HTTP 403. Rows carry `period_basis_unconfirmed` and show as "dated after today" until UNHCR confirms whether they are mid-year or year-to-date figures Query drafted, not yet sent: [outreach/2026-12-11-unhcr-current-year-figures.md](outreach/2026-12-11-unhcr-current-year-figures.md) (also asks about UNHCR reuse terms, B5) |
| B9 | IOM DTM display permission | IOM | API key is self-service (dtm-apim-portal.iom.int), but the terms forbid redistribution without IOM's written permission; ask before showing DTM figures publicly |
| B10 | HungerMap LIVE outcome feed | WFP | No public API (food-security endpoints return 401); WFP terms allow personal non-commercial use only. Needs a data agreement, or WFP DataBridges access (global.mfi@wfp.org) |
| B11 | `POST /ingestion/run` answered 400 in production | Team | For `fsnwg-cadre-harmonise` / `AFRICA` from `scripts/start_ingestion.py`, while the same request returns 202 locally on the deployed code; the API's reason text was not captured. Re-run the script and record the full line before relying on it; the Render shell also needs `cd /app` first |
| B8 | Evidence-record 502 | Render | Reported once in the 11 Dec audit; not reproduced (record detail answered in 0.2 s). The client now retries a failed GET once; check Render logs if it recurs |
