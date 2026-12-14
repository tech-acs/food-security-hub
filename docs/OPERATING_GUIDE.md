# Operating guide

For the people who run the hub day to day: administrators and the analysts who look after sources and
alerts. Deployment and first-time setup are in [DEPLOYMENT.md](DEPLOYMENT.md). Formulas and rules are in
[METHODS.md](METHODS.md). Screenshots are in [screenshots/](screenshots/).

| Where | Address |
|---|---|
| Web | https://food-security-hub.vercel.app |
| API | https://fsh-api-d889.onrender.com (`/health`, `/docs`) |
| Render | services `fsh-api` (API, scheduler, disk `/data`) and `fsh-db` (Postgres 16 + PostGIS) |
| Shell | Render dashboard → `fsh-api` → Shell, or `ssh <service>@ssh.frankfurt.render.com` |

## 1. Daily check (5 minutes)
1. Sign in and open **Admin**. The *Operations* section shows an overall state (ok / warning / critical)
   and a list of issues, each with what to do. Empty list = nothing to do.
2. Open **Early warning**. New alerts wait for an analyst decision. Watch rules are experimental: an alert is
   a prompt to look, never a finding.
3. If `/health` does not return `"status": "ok"`, see §7.

## 2. Users and permissions
**Admin → Users and permissions** (administrators only).

| Role | Can |
|---|---|
| viewer | read published briefs and public data (same as not signed in, plus own account page) |
| analyst | evidence explorer, workbench, draft briefs, alert triage, ingestion runs and quarantine |
| reviewer | the above, plus review drafts written by others |
| publisher | the above, plus publish approved briefs |
| admin | the above, plus users, job control and monitoring |

- **Country scope** limits what a person sees to the listed countries (ISO3 codes). *All countries* is the
  default.
- **Restricted data** lets a person see evidence whose licence does not allow redistribution. Public
  exports withhold such values whatever this setting says.
- **Add user** creates the account and shows a **temporary password once**. Pass it on through another
  channel than the email address itself (phone, chat). At first sign-in the person must choose a new password
  of 10 or more characters before continuing.
- **Reset password** issues a new temporary password and signs the person out on every device at once.
  Use it when someone forgets their password or a device is lost.
- **Deactivate** (Edit → untick *Account active*) blocks sign-in and ends current sessions on the next
  request. Prefer it to deletion: the audit trail keeps pointing to the account.
- Role, scope and restricted-data changes apply on the person's next request; nobody needs to sign out.
- You cannot remove your own admin role or deactivate yourself; ask another administrator. Keep at least
  **two** administrators so a lost password never locks everyone out.
- **Locked out after failed sign-ins:** 5 wrong passwords on one account within 15 minutes lock it for the
  rest of those 15 minutes, even with the right password (30 failures from one address lock that address).
  The person can wait, or an administrator can **Reset password**, which also lifts the lock. Limits:
  `FSH_LOGIN_MAX_FAILURES_PER_ACCOUNT`, `FSH_LOGIN_MAX_FAILURES_PER_IP`, `FSH_LOGIN_WINDOW_MINUTES`.
- Everyone can change their own password under **Your account** (click your role and name at the top right). Doing so
  signs out their other sessions.
- Every change is written to the audit log (`audit_events`: `user.created`, `user.updated` with before and
  after values, `user.password_reset`, `auth.password_changed`, `auth.login`, `auth.login_failed`). Passwords never appear there.

Emergency access if every administrator is locked out (Render Shell on `fsh-api`):
```
python -m app.cli create-user --email someone@uneca.org --name "Name" --role admin --force
```
It prints a one-off password; the `--force` flag is required in production on purpose.

## 3. Scheduled jobs
The scheduler runs inside `fsh-api` (`FSH_SCHEDULER_ENABLED=true`), one job at a time, each in its own
process, guarded by a database lock so a second instance never runs jobs twice.

| Job | Default interval | What it does |
|---|---|---|
| `refresh:<dataset>` | ¼ of the source's publication cadence, between 3 and 30 days | re-acquires every scope loaded before; unchanged files are skipped by checksum |
| `watch` | 24 h (`FSH_WATCH_INTERVAL_HOURS`) | evaluates active watch rules for all 54 countries |
| `metrics` | 1 day | records database and disk sizes for the storage trend |
| `backup` | 7 days (`FSH_BACKUP_INTERVAL_DAYS`) | database dump + object-store archive; keeps the newest 3 sets (`FSH_BACKUP_KEEP`) |
| `restore-test` | 30 days (`FSH_RESTORE_TEST_INTERVAL_DAYS`) | restores the newest backup into a scratch database, compares row counts, checksums and snapshot files, then drops it |

- **Run now**: Admin → Operations → *Run now* queues a job; it starts within a minute.
- A failed job is retried after a shorter wait and raised as an issue on the Admin page.
- Jobs stop after `FSH_JOB_TIMEOUT_MINUTES` (180).
- From the Shell: `python -m app.cli jobs`, `python -m app.cli run-job backup`,
  `python -m app.cli ops-status`.

## 4. Sources
- **Sources** lists every source family and dataset with its access state, last success and next step.
- A source is *late* after its expected cadence and *overdue* after twice that
  (`FSH_SOURCE_OVERDUE_FACTOR`). Overdue sources appear as issues.
- A *schema change suspect* issue means a refresh found columns or codes that the adapter does not expect.
  Rows that fail validation go to the **quarantine** queue (Admin) instead of the evidence store. Check the
  provider's release notes before changing the adapter.
- One-off refresh from the Shell: `python -m app.cli ingest <dataset-id> --country KEN` (repeat `--country`).
- Comtrade's public preview is quota-limited; a free subscription key in `FSH_COMTRADE_API_KEY` removes most
  limits. The IPC API needs `FSH_IPC_API_KEY`. See [SOURCE_ACCESS_MATRIX.md](SOURCE_ACCESS_MATRIX.md).

## 5. Briefs: review and publication
Draft (analyst) → review (reviewer; technical, optionally statistical and policy stages) → publish
(publisher). Each version records its evidence pack. Publication freezes the version and its exports.
Corrections create a new version with a visible correction note; published versions are never overwritten.

**Assigning reviewers.** When submitting, the author can name a reviewer for each stage; a reviewer (or the
author) can change it later on the Review page while the brief is still in review. The assignee sees the brief
under *Assigned to me*; stages nobody has taken show under *Unassigned*. Assignment only routes the work: any
reviewer can still clear the items, and an author can never be assigned their own brief (unless self-review
is enabled).

**AI assistance** (optional, off by default). When enabled, the brief editor offers *Draft*, *Explain*,
*Translate* and *Suggested questions*. The model only sees the frozen evidence pack. Every cited number is
checked against the pack, and a draft that fails the check cannot be applied. Applying creates an ordinary
new version that still goes through review. To enable it, set on `fsh-api`:

| Variable | Value |
|---|---|
| `FSH_AI_PROVIDER` | `anthropic` |
| `FSH_AI_API_KEY` | the organisation's Anthropic API key |
| `FSH_AI_MODEL` | `claude-opus-5-5` (default) |
| `FSH_AI_MONTHLY_COST_LIMIT_USD` | monthly ceiling, default 25 |
| `FSH_AI_MONTHLY_TOKEN_LIMIT` | monthly ceiling, default 2,000,000 |
| `FSH_AI_ALLOW_RESTRICTED` | `false` (default): packs with restricted evidence are never sent |
| `FSH_AI_SERVER_FALLBACKS` | `true` (default): if the model declines a request, the provider retries it on a fallback model |

Every request is logged in `ai_requests` with tokens, cost and outcome; requests above the budget are refused.

## 6. Backups and recovery
**What is backed up.** The `backup` job writes three files to `/data/backups` on the `fsh-api` disk:
`fsh-<time>.dump` (database, `pg_dump` custom format), `objects-<time>.tar.gz` (source snapshots and
published exports) and `fsh-<time>.json` (manifest with checksums, row counts and migration). The monthly
`restore-test` job proves that the newest set restores.

**Off-site copy (do this monthly).** The backups sit on the same disk as the data they protect. Copy the
newest set to ECA storage:
```
ssh <service>@ssh.frankfurt.render.com ls -l /data/backups
scp -s "<service>@ssh.frankfurt.render.com:/data/backups/fsh-<time>.*" .
scp -s "<service>@ssh.frankfurt.render.com:/data/backups/objects-<time>.tar.gz" .
sha256sum fsh-<time>.dump objects-<time>.tar.gz    # must equal the sha256 values in fsh-<time>.json
```
To copy a fresh set instead of the last weekly one, take it first (about 2 minutes) and give the files to the
app user, because an SSH session runs as root:
```
ssh <service>@ssh.frankfurt.render.com "cd /app && python -m app.cli run-job backup && chown fsh:fsh /data/backups/*"
```
The run is recorded like a scheduled one (Admin → Operations). The newest three sets are kept on the disk.
Copying a set (about 350 MB) took about 6 minutes on 2026-12-14.
Render's own daily database snapshots (paid Postgres plans) are a second line of defence for the database
only; they do not cover `/data`.

**Full recovery** (database lost or corrupted). Use the Shell on `fsh-api` and a backup set:
1. Pause the scheduler: set `FSH_SCHEDULER_ENABLED=false` on `fsh-api` and let it redeploy.
2. Point at the target database (a new Render Postgres 16, or the existing one emptied):
   `export TARGET="<internal database URL>"`.
3. Restore, skipping the two entry types a managed-Postgres role may not write (extension comments and
   PostGIS's own reference rows, which `CREATE EXTENSION postgis` recreates):
   ```
   cd /data/backups
   pg_restore --list fsh-<time>.dump | grep -v -E 'COMMENT - EXTENSION|TABLE DATA \S+ spatial_ref_sys' > /tmp/restore.list
   /usr/lib/postgresql/16/bin/pg_restore --no-owner --no-acl --exit-on-error -L /tmp/restore.list -d "$TARGET" fsh-<time>.dump
   ```
4. Object store, if lost: `tar -xzf objects-<time>.tar.gz -C /data/objects`.
5. If the database URL changed, update `FSH_DATABASE_URL`, set `FSH_SCHEDULER_ENABLED=true`, redeploy, and run
   the checks in DEPLOYMENT.md §4. Compare `/api/v1/...` counts with the manifest's `row_counts`.

Measured on production (2026-12-10, 3.12M observations): backup 104 s (dump 261 MB, objects 75 MB);
restore test 778 s (restore 692 s), all checks passed. Allow about 15 minutes for a full recovery restore.

## 7. When something is wrong
| Symptom | Check | Usual fix |
|---|---|---|
| Web shows "The data could not be loaded" | `/health` on the API | Render service suspended or redeploying; wait or resume `fsh-api` |
| `/health` slow on the first call | — | normal after idle: the first request warms the connection pool |
| Sign-in works but pages say 401 | the session ended (password change, reset or deactivation) | sign in again |
| CORS errors in the browser console | `FSH_CORS_ORIGINS` on `fsh-api` | add the web origin (custom domain) and redeploy |
| Disk issue on Admin | `/data` usage in the Operations storage table | lower `FSH_BACKUP_KEEP`, or enlarge the disk in Render |
| Out-of-memory restarts | `cat /sys/fs/cgroup/memory.events` over SSH | large ingestion runs: run them one dataset at a time, or raise the plan |
| `restore-test` failed | the job's error on Admin → Operations | read the message; a client/server version mismatch needs the image's `PG_CLIENT_MAJOR` to match the database |

## 8. Network access to the database
`fsh-api` reaches `fsh-db` over Render's private network; the database does not need to be reachable from
the internet. In Render → `fsh-db` → **Networking**, remove `0.0.0.0/0` and save. When someone needs direct
access (for example a bulk load from an office machine), add that machine's public address as `/32`, do the
work, and remove the rule again. For queries, prefer the Shell on `fsh-api`, which already has access.
