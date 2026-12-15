# Deployment: API on Render, web on Vercel

The API and its PostGIS database run on Render from `render.yaml` (a Blueprint). The Next.js frontend runs on
Vercel. Both redeploy automatically on pushes to `main` of `tech-acs/food-security-hub`: Vercel on every push,
the API only when a file under `backend/` changes (other than `backend/tests/`), through the `buildFilter` in
`render.yaml`. Because the API has a persistent disk, Render stops the running instance before starting the new
one: each API deploy means about 30 s of 502s, longer when a migration runs at start. To deploy the API without
a backend change, use **Manual Deploy** on the `fsh-api` page.

## Current production (live since 2026-12-10)
| Part | Where | Notes |
|---|---|---|
| Web | https://food-security-hub.vercel.app | Vercel project `food-security-hub`, root directory `frontend` |
| API | https://fsh-api-d889.onrender.com | Render web service `fsh-api`; routes under `/api/v1`, health at `/health` |
| Database | Render Postgres `fsh-db` (PostgreSQL 16, `0.5c-1g`, 15 GB, Frankfurt) | 3,124,473 observations at go-live |
| Object store | 10 GB disk `fsh-store` on `fsh-api`, mounted at `/data` | Source snapshots under `/data/objects/sources` (208 files) |
| SSH | `srv-dccjp4tbedkc73efd220@ssh.frankfurt.render.com` | Needs an SSH key on the Render account |

At go-live: one administrator account, 407 open watch alerts (price 367, ASI 35, rainfall 5), no briefs or
publications.

## 1. Render: database and API
1. **Connect GitHub.** The repository belongs to the `tech-acs` organisation: install Render's GitHub app on that
   organisation (all repositories, or only `food-security-hub`). An organisation owner may have to approve.
2. **New → Blueprint**, click **Connect** next to `tech-acs/food-security-hub`, name the Blueprint, branch
   `main`, leave **Blueprint Path** empty. Render proposes:
   - `fsh-db`: PostgreSQL 16, plan `0.5c-1g`, 15 GB storage, Frankfurt.
   - `fsh-api`: Docker web service, plan `0.5c-512mb`, 10 GB disk at `/data`, Frankfurt.
3. Enter the values marked `sync: false` (Render asks for them only when the Blueprint is first created; later,
   change them under **fsh-api → Environment**):
   - `FSH_CORS_ORIGINS`: the Vercel production URL. A plain URL, a comma-separated list or a JSON list all work,
     e.g. `https://food-security-hub.vercel.app`.
   - `FSH_CORS_ORIGIN_REGEX` (optional, for Vercel preview builds):
     `^https://food-security-hub(-[a-z0-9-]+)?\.vercel\.app$`.
   - `FSH_COMTRADE_API_KEY`, `FSH_IPC_API_KEY`: leave empty until keys are issued. Empty values fall back to the
     defaults.
   - Outgoing email, for account confirmation, invitations, password resets and data-request receipts and
     deliveries: `FSH_SMTP_HOST`, `FSH_SMTP_PORT` (587 with STARTTLS; 465 with `FSH_SMTP_SSL=true`),
     `FSH_SMTP_USER`, `FSH_SMTP_PASSWORD`, `FSH_SMTP_FROM` (a sender the mail server accepts, e.g.
     `ECA Food Security Hub <no-reply@uneca.org>`). Without them the platform works and says "email not
     configured": administrators hand over invitation links and temporary passwords, and download requested
     files, themselves. `FSH_PUBLIC_WEB_URL` sets the web address used in email links (default: the first
     https CORS origin). `FSH_COMMIT_URL_BASE` (optional) turns release SHAs in the System Monitor into links.
4. **Deploy Blueprint.** `FSH_SECRET_KEY` and the database URL are filled in by Render. On every start the
   container runs the migrations and the idempotent reference seed, then serves on Render's `$PORT`.
   The service URL gets a random suffix (here `fsh-api-d889`): read it from the top of the service page.
   Check `https://<service URL>/health`.

Costs: a `0.5c-512mb` instance plus a 10 GB disk, and a `0.5c-1g` database with 15 GB storage. The free tiers
cannot hold this deployment (1 GB database deleted after 30 days; no persistent disk).

## 2. Load the data
Production starts from the development database **without** its accounts and test records: briefs, reviews,
publications, decisions, questions, actions, evidence packs, product runs, watch alerts and audit events are
left out (`backend/scripts/deploy/prod_dump.sh` lists them).

1. Make the dump (needs the local `fsh-db-1` container; about 260 MB):
   `sh backend/scripts/deploy/prod_dump.sh`
2. In Render, **suspend** `fsh-api`. If it stays up, Render's health checks fail once the schema is dropped and
   the restarted container re-runs the migrations in the middle of the restore. Copy the **External Database
   URL** from **fsh-db → Connect** into the local `.env` as `FSH_TARGET_URL=...` (git ignores `.env`).
3. Restore (replaces everything in the Render database's `public` schema):
   `FSH_TARGET_URL='<external URL>' sh backend/scripts/deploy/prod_restore.sh > data/deploy/restore.log 2>&1`
   - The script refuses local targets and restores only the application objects plus a fresh `postgis`
     extension.
   - Phase 1 restores the schema and every table except observations. Phase 2 streams observations from the
     local database in 468 batches (dataset × country), each in its own connection with up to five retries.
     Phase 3 builds the indexes, constraints and the coverage view, then prints the counts.
   - One long COPY dropped after 34 minutes on the first attempt; that is why phase 2 is batched. If the run
     stops, re-run with `FSH_RESUME=1` to continue from the last finished batch.
   - Phase 2 reads the **local** database: do not ingest locally between the dump and the restore.
   - On 2026-12-09 the batched restore took about 75 minutes from a workstation connection, with no retries, and
     ended with matching row counts (3,124,473).
4. **Resume** `fsh-api`.
5. Copy the source snapshots so release lineage resolves (558 MB unpacked, a 76 MB archive):
   - Create an SSH key if you have none: `ssh-keygen -t ed25519 -C "render-fsh"`. Add the `.pub` line under
     **Account Settings → SSH Public Keys** in Render.
   - The SSH address is under **fsh-api → Connect → SSH**. The service must be running.
   - `tar -czf data/deploy/sources.tgz -C data/objects sources`
   - `scp -s data/deploy/sources.tgz <ssh address>:/data/objects/sources.tgz`
   - `ssh <ssh address> 'cd /data/objects && tar -xzf sources.tgz && rm sources.tgz && chown -R fsh:fsh /data/objects'`
   - Check that every `source_releases.object_key` exists under `/data/objects` (208 of 208 at go-live).
   - The SSH client may print `server gave bad signature for ED25519 key 0`. It comes from Render's SSH server
     and does not affect the transfer.
6. From **fsh-api → Shell** (or over SSH, in `/app`):
   - create the first administrator (the password is printed once):
     `python -m app.cli create-user --force --role admin --email <you@org> --name "<name>"`
   - rebuild the alerts for all 54 countries. On the 512 MB instance, run one country at a time so each run is a
     small transaction:
     `for c in $(python -c "from app.registry.countries import ISO3; print(' '.join(sorted(ISO3)))"); do python -m app.cli watch-evaluate --country $c; done`
     Check the totals afterwards. At go-live one run had only covered ETH (25 alerts) before the full run was
     done.
7. Restrict the database's inbound IP allow-list under **fsh-db → Networking**. The API connects over Render's
   internal network and is not affected.

**Disk space.** Do not rehearse the restore into a second database on a workstation with little free space: a
second 4 GB copy inside Docker Desktop's disk image filled drive C: during development and stopped Docker.

## 3. Vercel: web frontend
1. Sign in to Vercel with GitHub and install the Vercel GitHub app on the `tech-acs` organisation.
2. **Add New → Project**, **Import** `tech-acs/food-security-hub`. On **Configure Project**:
   - Project Name `food-security-hub`; Framework Preset Next.js (detected).
   - **Root Directory**: `frontend`. Keep the default build, install and output settings.
   - Environment variables, for Production, Preview and Development:

     | Name | Value |
     |---|---|
     | `NEXT_PUBLIC_API_BASE` | `https://fsh-api-d889.onrender.com` (no `/api/v1`, no trailing slash; inlined into the browser bundle at build time) |
     | `FSH_API_INTERNAL` | the same URL (used by server components) |
3. **Deploy** (about 2–4 minutes).
4. If the production URL is not covered by `FSH_CORS_ORIGINS` / `FSH_CORS_ORIGIN_REGEX` on Render (for example a
   custom domain), add it there and redeploy `fsh-api`.
5. Changing `NEXT_PUBLIC_API_BASE` later needs a Vercel redeploy, because the value is fixed at build time.

## 4. Checks after a deploy
- API: `/health` returns `status: ok` and `database_ms`; `/api/v1/countries` lists 54 countries;
  `/api/v1/countries/ETH/profile` returns 27 indicators.
- CORS: a request with `Origin: https://food-security-hub.vercel.app` gets the same value back in
  `Access-Control-Allow-Origin`, including on an `OPTIONS` preflight with an `Authorization` header.
- Web: `/`, `/countries/ETH`, `/baseline`, `/early-warning`, `/evidence` and `/sources` load without
  "The data could not be loaded" boxes. `?lang=fr` switches to French.
- Signed-in pages (`/early-warning` review controls, `/admin`) need a real account: check them in a browser.
- To time the API without your own network in the way, run requests from inside the container over SSH against
  `http://127.0.0.1:$PORT`. At go-live some office connections to Vercel and Render hung for 21 s on the first
  TCP connect while the server itself answered in under 0.3 s.

## 5. Operations
- **Migrations** run at container start. On the 3.1M-row observations table, build a new index ahead of the
  deploy with the same `CREATE INDEX CONCURRENTLY IF NOT EXISTS ...` statement over the external connection
  (migration `0007` is written that way). The startup migration is then a no-op, and the deploy does not wait on
  an index build behind Render's health check. `ix_obs_period_start_id` took 43 s this way.
- **Refresh sources**: the scheduler in `fsh-api` (`FSH_SCHEDULER_ENABLED=true`) refreshes every operational
  source, evaluates watch rules, records metrics, backs up weekly and tests a restore monthly. Admin →
  Operations shows the schedule and lets an admin queue a job. One-off runs from the Shell:
  `python -m app.cli run-job <name>` or `python -m app.cli ingest <dataset-id> --country KEN`.
- **Backups**: the `backup` job writes database dump, object-store archive and manifest to `/data/backups`
  (newest 3 kept); `restore-test` proves the newest set restores. The image installs the PostgreSQL client
  matching the database major (`PG_CLIENT_MAJOR`, 16); change both together when upgrading Postgres. Copy
  sets off-site monthly; the full recovery procedure is in [OPERATING_GUIDE.md](OPERATING_GUIDE.md) §6.
- **Users**: create and manage accounts under Admin → Users and permissions (OPERATING_GUIDE §2). The CLI
  `create-user --force` is for emergencies only.
- **AI assistance** is on only while `FSH_AI_PROVIDER=anthropic` and `FSH_AI_API_KEY` are set on `fsh-api` (set in production since 2026-12-11)
  (budgets and options: OPERATING_GUIDE §5).
- **Network**: remove `0.0.0.0/0` from `fsh-db` → Networking once no external load is running
  (OPERATING_GUIDE §8).
- **Memory**: the API uses about 160 MB of the 512 MB limit; the rest is file cache. Check
  `/sys/fs/cgroup/memory.events` over SSH for `oom_kill` after heavy jobs.
