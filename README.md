# ECA Food Security Hub

Evidence-based food-security platform for the UN Economic Commission for Africa: six evidence modules
(M1–M6) and three decision workspaces (M7–M9) on one shared, traceable evidence foundation.

**Status:** Milestones 1–6 are done for the pilot scope:
- foundations and a real vertical slice;
- the price and affordability workflow;
- the supply and import-risk workflow;
- review and publication;
- the continental baseline with climate products and watch rules.

Milestone 7 (AI assistance, operations, handoff) is next. See
[docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md), the durable checklist for resuming work.

## Architecture (modular monolith)

```
backend/   FastAPI · SQLAlchemy 2 · Alembic · PostgreSQL/PostGIS
  app/registry/   54 member States, RECs, modules (M1–M9), source families (P01–P12, A01–A09), indicators
  app/adapters/   bounded acquisition (timeouts, retry/backoff, rate limit, size cap, cache) + source adapters
  app/pipeline/   immutable snapshots, validation/quarantine, harmonization, idempotent upsert, revisions
  app/analytics/  deterministic product functions with executable eligibility rules
  app/services/   persisted product runs with input lineage; review/publication state machine; exports;
                  decisions and actions; watch rules (analyst review queue)
  app/api/        typed REST API (/api/v1, OpenAPI at /docs)
frontend/  Next.js · TypeScript (pages for the nine modules, profiles, evidence explorer, sources)
docs/      status checklist, methods, data dictionary, source access matrix, design package
```

## Run locally

Prerequisites: Docker, Python 3.12+ and Node 20+.

```bash
cp .env.example .env                 # then set FSH_SECRET_KEY
docker compose up -d db              # PostGIS on localhost:5434

cd backend
python -m venv .venv && .venv/Scripts/pip install -r requirements.lock   # (.venv/bin on Linux/macOS)
.venv/Scripts/alembic upgrade head
.venv/Scripts/python -m app.cli seed
.venv/Scripts/python -m app.cli ingest wfp-hdx-food-prices --country ETH   # real data; re-run = no_change
# all-Africa sources (one bounded request each)
for ds in faostat-bulk-qcl wb-wdi-population wb-pip-poverty unicef-jme-nutrition unhcr-population; do
  .venv/Scripts/python -m app.cli ingest $ds --country AFRICA; done
# per-country sources (repeat --country; Comtrade's public preview is quota-limited)
.venv/Scripts/python -m app.cli ingest wfp-hdx-rainfall --country ETH --country KEN
.venv/Scripts/python -m app.cli ingest fao-asis-asi --country ETH --country KEN
.venv/Scripts/python -m app.cli ingest comtrade-annual-bilateral --country ETH
.venv/Scripts/python -m app.cli watch-evaluate      # documented watch rules -> analyst review queue
.venv/Scripts/python -m app.cli create-user --email you@example.org --name "You" --role admin  # dev only; prints a generated password
.venv/Scripts/uvicorn app.main:app --port 8000      # API + /docs
.venv/Scripts/python -m app.cli scheduler          # optional, second terminal: refreshes, backups, restore test

cd ../frontend && npm ci && npm run dev             # http://localhost:3000
```

Full stack in containers: `docker compose up -d --build`.

Tests (they use an isolated `fsh_test` database and synthetic fixtures):
`cd backend && .venv/Scripts/python -m pytest`

## Data modes
- **Authentic snapshots:** each acquisition is stored immutably under `data/objects/` with SHA-256,
  provider timestamp and licence. The UI shows dates and release identity.
- **Test fixtures:** synthetic data only inside `backend/tests/`.
- **Demo mode:** `FSH_DEMO_MODE=true` shows a permanent banner. No demo data is loaded by default.

## Key documents
- [docs/HANDOFF.md](docs/HANDOFF.md): what works, how to run it, results, limitations, unmet criteria
- [docs/OPERATING_GUIDE.md](docs/OPERATING_GUIDE.md): users, jobs, sources, backups and recovery, troubleshooting
- [docs/BACKLOG.md](docs/BACKLOG.md): prioritized remaining work and blocked dependencies
- [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md): milestone checklist, blocked dependencies, next tasks
- [docs/SOURCE_ACCESS_MATRIX.md](docs/SOURCE_ACCESS_MATRIX.md): every family/dataset, access mode, status, next step
- [docs/METHODS.md](docs/METHODS.md): formulas, eligibility rules, unit handling, validation
- [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md): evidence entities and fields
- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md): API and database on Render, web on Vercel, production data load
- [docs/design-package/](docs/design-package/): the design blueprint, module registry and workflow diagrams
