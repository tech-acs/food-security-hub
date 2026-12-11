# Handoff: ECA Food Security Hub

Status on 2026-12-10. All seven milestones are built and deployed. This page summarizes what works and what
does not. Details: [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md) (checklist and benchmarks),
[OPERATING_GUIDE.md](OPERATING_GUIDE.md) (day-to-day running), [BACKLOG.md](BACKLOG.md) (what is left).

## What works
| Area | In production |
|---|---|
| Country evidence | 54 country profiles with indicator-level coverage, reference periods and missing reasons; coverage map; evidence explorer with source panel |
| Prices and affordability (M3) | price change, price pressure, basket cost, purchasing power, wage terms of trade; affordability language blocked unless a matched resource series exists |
| Trade and supply (M4) | supplier concentration, import dependence, import-bill sensitivity, reporting status grid, REC briefings |
| Baseline and climate (M6) | population, poverty, nutrition, displacement; dekadal rainfall anomalies; agricultural stress; freshness map |
| Commodities | index and per-commodity pages across 54 countries with year-on-year change map |
| Early warning | four experimental watch rules feeding an analyst review queue (alerts never publish or trigger anything) |
| Briefs (M5) | draft → review (item-level, staged, no self-review) → publish; frozen evidence packs; exports in HTML, PDF, DOCX, JSON and CSV with checksums; corrections and supersession; decision register |
| AI assistance | on since 2026-12-11 (Anthropic, 25 USD/month cap); drafts are checked number by number against the evidence pack |
| Operations | scheduler, monitoring, weekly backup, monthly restore test, admin job control |
| Users | admin user management, country scope, restricted-data flag, forced password change, session revocation, sign-in lockout after repeated failures, audit trail |
| Site and navigation | public landing page at `/` (features, modules, data flow, sources, principles, roles, FAQ); the working pages (dashboard at `/overview`) use a left sidebar with collapsible groups that folds to an icon rail, or a drawer on phones |
| Languages | English and French throughout |

Screenshots: [screenshots/](screenshots/). Public pages retaken 2026-12-11 from production after the landing and overview update: landing page `00` (`00b` full page, `00c` French, `00d` country preview, `00e` the two priority products, `00f` the source-to-decision steps), overview `01` (`01b` with the sidebar folded, `01c` filtered to IGAD and M4 with a country list open, `01d` coverage map for market prices), public pages `02`–`09` (`09b` M3, `09c` M4 coverage, `09d` M8 in French), mobile 375 px `m0`–`m4` (`m1b` with the menu open). Signed-in pages `10`–`15` were retaken the same day on a local stack with temporary accounts: users and permissions `10`, operations `10b`, adding a user `11`, the one-time temporary password `12` (masked), your account `13`, the forced password change `14` and the review queue's "Assigned to me" view `15`. The operations panel in `10b` shows that machine's local state, not production.

## How to run it
- **Production**: web https://food-security-hub.vercel.app, API https://fsh-api-d889.onrender.com. A push
  to `main` redeploys both; migrations run at API start. Setup and checks: [DEPLOYMENT.md](DEPLOYMENT.md).
- **Locally**: see [README.md](../README.md) → *Run locally* (Docker PostGIS on 5434, FastAPI on 8000,
  Next.js on 3000, optional scheduler in a second terminal).
- **Tests**: `cd backend && .venv/Scripts/python -m pytest` (isolated `fsh_test` database, synthetic
  fixtures). Frontend: `npx tsc --noEmit` and `npm run lint`.

## Sources and data modes
Production holds 3,124,473 observations from authentic snapshots (each stored with SHA-256, provider
timestamp and licence). No demo or synthetic data is loaded; synthetic fixtures exist only in the tests.

| Source | Mode | Verified |
|---|---|---|
| WFP market prices (HDX) | operational bulk download | 46 of 54 countries; 8 publish none |
| FAOSTAT production (bulk) | operational bulk download | 54 countries |
| World Bank WDI population, PIP poverty | operational API | 54 / 51 countries; ETH spot-checked |
| UNICEF/WHO/WB nutrition (JME) | operational API | 54 countries; ETH spot-checked |
| UNHCR displacement | operational API | 52 countries; ETH spot-checked |
| WFP/HDX rainfall (CHIRPS-based) | operational bulk download | 52 countries |
| FAO ASIS agricultural stress | operational bulk download, non-commercial licence | 51 countries |
| UN Comtrade | public preview, quota-limited | 54 reporters, 2019–2024 |
| IPC/CH, JRC ASAP, raster products | **blocked** | key, access or raster stack needed (BACKLOG B1, B2, P2-11) |

## Test and benchmark results
- Backend: **129 passed, 1 skipped** (the skip is the local backup round trip, which needs PostgreSQL client
  tools on the host; the same path runs as the production restore test).
- Frontend: TypeScript and ESLint clean.
- Interactive queries (local, 3.12M rows, median of 20): profile 11 ms, matrix 22 ms, series 23 ms,
  evidence page 274 ms; production evidence page 0.05–0.22 s.
- Processing: WFP ingestion about 870 rows/s; watch evaluation over 54 countries 6.5–13.7 s.
- Backup on production: 104 s (database 61 s; dump 261 MB, objects 75 MB).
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
| 7 | Partial/expired assessments keep scope and history; official analysed populations preserved | **Not demonstrated**: needs IPC/CH data (API key, B1). Modelled exposure is labelled as never an assessment population |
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
- Watch rules are experimental and not evaluated against past events (B4).
- Comtrade runs in preview mode; IPC/CH and JRC ASAP are not connected; no raster products yet.
- Backups sit on the API's disk until someone copies them off-site (BACKLOG P1-2).
- Sessions live in the browser tab (sessionStorage plus a mirror cookie), not in an HTTP-only cookie.
- Production runs on small Render plans (`0.5c-512mb` API); no load test yet.

## Next concrete tasks
1. Copy the newest backup set off-site; schedule that monthly.
2. Review the first AI-assisted drafts against the claim check.
3. Request the Comtrade subscription key and the IPC API key.
4. Notifications for review requests and overdue actions (needs an ECA mail relay; BACKLOG P2-9).
