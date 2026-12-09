# ECA Food Security Hub

Evidence-based food-security platform for the UN Economic Commission for Africa: six evidence modules
(M1–M6) and three decision workspaces (M7–M9) on one shared, traceable evidence foundation.

**Status:** Milestones 1–2 complete (foundations and one real vertical slice). Milestone 3 has started:
the deterministic price analytics and eligibility rules are done. See
[docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md), the durable checklist for resuming work.

## Architecture (modular monolith)

```
backend/   FastAPI · SQLAlchemy 2 · Alembic · PostgreSQL/PostGIS
  app/registry/   54 member States, RECs, modules (M1–M9), source families (P01–P12, A01–A09), indicators
  app/adapters/   bounded acquisition (timeouts, retry/backoff, rate limit, size cap, cache) + source adapters
  app/pipeline/   immutable snapshots, validation/quarantine, harmonization, idempotent upsert, revisions
  app/analytics/  deterministic product functions with executable eligibility rules
  app/services/   persisted product runs with input lineage; derived status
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
.venv/Scripts/python -m app.cli create-user --email you@example.org --name "You" --role admin  # dev only; prints a generated password
.venv/Scripts/uvicorn app.main:app --port 8000      # API + /docs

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
- [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md): milestone checklist, blocked dependencies, next tasks
- [docs/SOURCE_ACCESS_MATRIX.md](docs/SOURCE_ACCESS_MATRIX.md): every family/dataset, access mode, status, next step
- [docs/METHODS.md](docs/METHODS.md): formulas, eligibility rules, unit handling, validation
- [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md): evidence entities and fields
- [docs/design-package/](docs/design-package/): the design blueprint, module registry and workflow diagrams
