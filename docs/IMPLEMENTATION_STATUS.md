# Implementation status (durable checklist)

Last updated: 2026-12-09. Read this first when resuming work.

## Context and decisions
- The GitHub repository `tech-acs/food-security-hub` was empty, so this is a new build following the prompt's
  recommended stack (FastAPI + SQLAlchemy/Alembic + PostGIS; Next.js TypeScript).
- Local PostGIS runs as compose project `fsh` on port **5434**. Ports 5433/6380 belong to a separate
  Water Hub stack that is deliberately left untouched.
- Jobs: CLI runs plus FastAPI background tasks for admin-triggered runs. The CLI has a quota circuit breaker
  and reaps interrupted runs. A scheduler/queue is a Milestone 7 item.
- **Assumption:** WFP VAM market prices (HDX) are registered under family P01 (WFP). Confirm with WFP.
- **Assumption:** WFP `USD/LCU` is treated as local currency units per USD and flagged `direction_assumed`.
- REC memberships are a curated reference list with validity dates; CEN-SAD and IGAD carry verification notes.
- The pilot basket is **analyst-illustrative**, not an official MEB; an agreed national basket is needed (A08).

## Data loaded (authentic sources, 2026-12-09)
| Dataset | Coverage | Records | Mode |
|---|---|---|---|
| WFP market prices (HDX) | 46 of 54 countries; 8 publish none on HDX (BWA, COM, GNQ, MAR, MUS, STP, SYC, TUN) | ~2.40M | operational bulk download |
| FAOSTAT QCL Africa bulk | 54 countries, 20 staple items, 2000–2024 | 44,038 | operational bulk download |
| UN Comtrade annual HS 1001/1005/1006/1007 | see SOURCE_ACCESS_MATRIX.md; limited by the public-preview call quota | growing | operational (preview, quota-limited) |

## Milestones
### M1 Repository and foundations: done
- [x] Shared schema + Alembic migrations `0001`–`0003` (observation coverage materialized view)
- [x] 54 member States, 8 RECs with dated memberships, modules M1–M9, 21 source families, datasets
- [x] Roles: viewer (anonymous), analyst, reviewer, publisher, admin; restricted-data flag; country scope
- [x] UI shell (Next.js): nine module pages, profiles, evidence explorer, sources, EN/FR

### M2 Real vertical slice: done
- [x] WFP/HDX adapter, immutable snapshots, validation/quarantine, idempotent refresh, revisions → stale runs
- [x] Source-linked chart and evidence panel; 54 profiles with indicator-level coverage

### M3 Price and affordability workflow: done for the pilot scope
- [x] Price change, price pressure (experimental watch rule), basket cost, purchasing power with fallback
- [x] Versioned basket store with kind, owner, basis and non-food assumption
- [x] Wage terms of trade on real WFP casual-labour wages; persisted runs with lineage
- [x] Frozen evidence packs and deterministic draft briefs with automated claim verification and the
      affordability language rule (`scripts/pilot_price_workflow.py` runs it end to end on real data)
- [ ] Agreed national baskets/MEBs and household resource series (institutional dependency)
- [ ] Workbench UI for the workflow (in progress)

### M4 Supply and import-risk workflow: done for the pilot scope
- [x] Comtrade adapter (per-year bounded requests, cap → quarantine, World/partner rows, explicit reporting gaps)
- [x] FAOSTAT QCL adapter (flags → evidence type, M → null with reason, boundary-change warnings)
- [x] Supplier concentration (HHI + coverage), import dependence (explicit denominator, rice blocked),
      import-bill sensitivity scenarios, three-state reporting status, REC briefing assembler
- [x] Regional briefing → evidence pack → draft brief (`scripts/pilot_supply_workflow.py`, real data, ECCAS wheat 2023)
- [ ] Comtrade for all 54 reporters (quota-limited; a free subscription key removes this)
- [ ] Workbench UI and trade-coverage grid (in progress)

### M5 Review and publication: schema only
- [ ] Item-level human review, server-enforced brief state machine, publication (HTML/PDF/DOCX), corrections,
      decision/action register

### M6 Continental baseline and further modules: partly started
- [x] WFP prices for 46 countries; FAOSTAT production for 54
- [ ] Population denominators (WB/WPP blocked from this host), IPC/CH (key needed), climate products, watch rules

### M7 AI, operations and handoff: partly started
- [x] Interactive benchmark (`scripts/bench.py`, results below); ingestion throughput recorded
- [ ] Optional AI drafting (must pass `check_claims`), scheduler, backup/restore test, monitoring

## Benchmarks (local dev host, 2.45M observations, DB 2.9 GB, snapshots 294 MB)
| Query | first call ms | median ms | p95 ms |
|---|---|---|---|
| country list (54) | 16 | 9 | 12 |
| country profile | 18 | 11 | 24 |
| availability matrix | 12 | 13 | 18 |
| observations page (100) | 176 | 150 | 177 |
| series | 28 | 20 | 25 |
| price_change run (persisted) | 41 | 22 | 37 |

Before the coverage view, the first country-list call after an ingestion took 16.8 s.
Ingestion: WFP about 870 rows/s (2.40M rows over 46 country loads in 46 min, network-bound); FAOSTAT 44k rows
in 30 s; Comtrade is rate- and quota-bound (about 7 calls per reporter).

## Blocked dependencies
| Dependency | Blocker | Next step |
|---|---|---|
| UN Comtrade (full) | Public preview: 1 period per call, 500-record cap, call quota (403 "Out of call volume quota") | Free subscription key → `FSH_COMTRADE_API_KEY` |
| IPC API | HTTP 401 without a key | Request a key; `FSH_IPC_API_KEY` |
| FAOSTAT API | HTTP 401 without a token | Bulk downloads in use; token optional |
| World Bank WDI/PIP | TLS renegotiation failure from this host | Retest from the deployment network, or use a UN WPP bulk snapshot |
| Official baskets/MEBs, household resources | Institutional (A08) | Agreed baskets and resource series from NSOs/ministries |
