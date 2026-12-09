# Implementation status (durable checklist)

Last updated: 2026-12-09. Read this first when resuming work.

## Context and decisions
- The GitHub repository `tech-acs/food-security-hub` was empty, so this is a new build following the prompt's
  recommended stack (FastAPI + SQLAlchemy/Alembic + PostGIS; Next.js TypeScript).
- Local PostGIS runs as compose project `fsh` on port **5434**. Ports 5433/6380 belong to a separate
  Water Hub stack that is deliberately left untouched. Reusing Water Hub services needs an interface and
  permission review first.
- Job execution today: synchronous CLI runs plus FastAPI background tasks for admin-triggered runs.
  A dedicated scheduler/queue (e.g. a Postgres-backed queue or the Water Hub Redis after review) is a
  Milestone 7 item; with the current single-source volume it is not yet warranted.
- **Assumption:** WFP VAM market prices (HDX) are registered under family P01 (WFP), as the WFP price
  database that feeds HungerMap LIVE market views. Confirm with WFP.
- **Assumption:** WFP `USD/LCU` is treated as local currency units per USD and flagged `direction_assumed`.
- REC memberships are a curated reference list with validity dates; CEN-SAD and IGAD carry verification
  notes and must be confirmed with the secretariats before published regional totals.

## Milestones
### M1 Repository and foundations: done
- [x] Shared schema (27 tables) + Alembic migration `0001`
- [x] 54 member States (EN/FR, M49, ECA subregion, island flag), 8 RECs with dated memberships
- [x] Modules M1–M9 loaded from the design-package registry; 21 source families; concrete datasets with honest adapter states
- [x] Indicator and product-definition registries (7 products declared; 3 implemented)
- [x] Roles: viewer (anonymous), analyst, reviewer, publisher, admin; signed tokens; country scope and restricted-data flag
- [x] UI shell (frontend agent build; see frontend/README)

### M2 Real vertical slice: done
- [x] WFP/HDX price adapter: CKAN resolution, bounded download, immutable SHA-256 snapshot, licence capture
- [x] Validation (structural plus row-level), quarantine queue, 5% error-ratio release quarantine, outlier flags
- [x] Harmonization: unit standardization (per kg/L), wage and exchange-rate separation, markets and commodities
- [x] Idempotent refresh (identical release gives `no_change`; natural-key upsert), revision history, stale propagation
- [x] Source-linked series API and evidence panel; country profiles with indicator-level coverage

### M3 Price and affordability workflow: in progress
- [x] Price change with comparability rules (market, commodity, grade, price type, currency, unit)
- [x] Basket cost (no partial totals) and purchasing power with matched-resource rule and price-pressure fallback
- [x] Wage terms of trade on real WFP casual-labour wages; affordability endpoint; persisted runs with lineage
- [ ] Basket configuration store (agreed national baskets/MEBs with owner and version) instead of request-supplied baskets
- [ ] Price-pressure watch (seasonal anomaly vs multi-year same-month baseline)
- [ ] Reviewable brief (depends on M5 evidence pack + review)

### M4 Supply and import-risk workflow: not started
- [ ] Comtrade adapter (public preview is reachable; a key lifts the 500-record cap; confirm redistribution)
- [ ] FAOSTAT QCL bulk adapter (Africa-only, bounded), production context
- [ ] Supplier concentration (HHI), reporting gaps, import-bill sensitivity scenarios, regional briefing

### M5 Review and publication: schema only
- [ ] Evidence pack freeze, brief versions, item-level human review, server-enforced state machine
- [ ] Publication (HTML/PDF/DOCX from one snapshot), corrections and supersession, decision/action register

### M6 Continental baseline and further modules: partly started
- [x] WFP prices attempted for all 54 countries (see SOURCE_ACCESS_MATRIX.md)
- [ ] Population denominators (WB/WPP blocked from this host), IPC/CH (key needed), climate products, watch rules

### M7 AI, operations, handoff: not started
- [ ] Optional AI drafting with claim validation; scheduler; backups/restore test; monitoring; benchmarks at scale

## Blocked dependencies
| Dependency | Blocker | Next step |
|---|---|---|
| IPC API | HTTP 401 without a key | Request a key; set `FSH_IPC_API_KEY` |
| FAOSTAT API | HTTP 401 without a token | Use bulk downloads; request a token |
| World Bank WDI/PIP | TLS renegotiation failure from this host | Retest from the deployment network, or use a UN WPP bulk snapshot |
| Comtrade full API | 500-record cap without a key | Free subscription key `FSH_COMTRADE_API_KEY` |
| Official baskets/MEBs, household resources | Institutional (A08) | Obtain agreed baskets and resource series from NSOs/ministries |
