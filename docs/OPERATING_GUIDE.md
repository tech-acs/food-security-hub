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
1. Sign in and open **Admin → System Monitor**. The overview shows three tiles (technical health, data
   freshness, overall) and the counts behind them. Grey means *unknown*, which is not the same as healthy: the
   row says why. **Jobs & data** keeps the job schedule, source lag, storage and backups.
2. Open **Admin → Data requests**: anything *New* or *Overdue* needs an owner.
3. Open **Admin → Users**: accounts marked *pending* with a confirmed address are waiting for approval.
4. Open **Early warning**. New alerts wait for an analyst decision. Watch rules are experimental: an alert is
   a prompt to look, never a finding.
5. If `/health` does not return `"status": "ok"`, see §7.

## 2. Users and permissions
**Admin → Users** (administrators only). The Admin page has tabs: **Account** for everyone signed in,
**Data pipeline** (ingestion runs, quarantine) from analyst up, and **Data requests**, **Users**, **API keys**
and **System Monitor** for administrators only. The server refuses every admin call from anyone else; the
tabs only mirror that.

| Role | Can |
|---|---|
| viewer | read published briefs and public data (same as not signed in, plus own account page) |
| analyst | evidence explorer, workbench, draft briefs, alert triage, ingestion runs and quarantine |
| reviewer | the above, plus review drafts written by others |
| publisher | the above, plus publish approved briefs |
| admin | the above, plus users, invitations, API keys, data requests and monitoring |

**Three ways in.**
- **Request access** (public page `/register`): the person confirms their address from an emailed link,
  then waits as *pending*. Administrators are emailed only after the address is confirmed. **Approve** is
  refused until then. New accounts start as *viewer*; raise the role afterwards.
- **Invite** (Users → Invitations): paste up to 100 addresses, pick the role. Each person gets a link that
  works only for their own address, for 14 days. The links are also shown **once** on screen, so you can pass
  them on yourself when email is not configured. They cannot be shown again; invite again to send a new link
  (the old one stops working). **Send me a preview** mails you the exact text with a dead link.
- **Add user** creates the account and shows a **temporary password once**. Pass it on through another
  channel than the email address itself (phone, chat). At first sign-in the person must choose a new password
  of 10 or more characters.

**Looking after accounts.**
- **Country scope** limits what a person sees to the listed countries (ISO3 codes). *All countries* is the
  default. **Restricted data** lets a person see evidence whose licence does not allow redistribution; public
  exports withhold such values whatever this setting says.
- **Disable** blocks sign-in and ends every session at once; **Reactivate** reverses it (old sessions stay
  ended). Prefer disabling to deletion: the audit trail keeps pointing to the account.
- **Reset password** issues a new temporary password and signs the person out everywhere. People can also
  reset their own password from the sign-in page (**Forgotten password?**): the emailed link works once, for
  30 minutes, and signs them out everywhere.
- Nobody can demote or disable the **last active administrator**, and you cannot remove your own admin role
  or disable yourself. Keep at least **two** administrators.
- **Locked out after failed sign-ins:** 5 wrong passwords on one account within 15 minutes lock it for the
  rest of those 15 minutes (30 failures from one address lock that address). Wait, or **Reset password**,
  which also lifts the lock. Limits: `FSH_LOGIN_MAX_FAILURES_PER_ACCOUNT`, `FSH_LOGIN_MAX_FAILURES_PER_IP`,
  `FSH_LOGIN_WINDOW_MINUTES`.
- Under **Account**, everyone can edit their profile (name, organisation, country, gender — all optional
  except the name), change their password and **sign out all other sessions**. **Sign out** ends that
  browser's session on the server too.
- Nothing reveals whether an address has an account: request access, resend confirmation and password reset
  answer the same way for every address and email the owner instead.
- **Audit log** (bottom of Users): every change, newest first, with who did it. It is never edited or purged.
  Passwords, links and keys never appear in it.

Emergency access if every administrator is locked out (Render Shell on `fsh-api`). The CLI follows the
console's rules and writes audit rows with the actor `cli:<os user>`:
```
python -m app.cli create-user --email someone@uneca.org --name "Name" --role admin --force
python -m app.cli approve-user --email someone@uneca.org            # refuses an unconfirmed address without --force
python -m app.cli set-user-status --email someone@uneca.org --status disabled   # refuses the last admin
```
`create-user` prints a one-off password; `--force` is required in production on purpose.

## 2a. Data requests
The public page **Request data** (`/request-data`) sends a request with a reference `REQ-<year>-<number>`.
The requester gets a receipt if they agreed to be contacted; administrators get the full request. Requests are
seen only in **Admin → Data requests** and appear on no public page.

- **Triage:** set an owner, priority and target date (internal; the requester's own deadline is *needed by*).
  A request with a target date in the past is *overdue*. The *internal note* is never sent to anyone; the
  *message to the requester* is.
- **Close** needs a resolution (fulfilled, already available, unavailable, out of scope, withdrawn, duplicate,
  spam). Closing emails the requester the resolution and the message to the requester (not for spam, and not
  if they declined contact). Reopening clears the resolution. Every change is in the request's history.
- **Fulfil in two steps.** *Collect* writes one CSV per indicator for the chosen countries and period into a
  fresh folder (`/data/objects/fulfilment/<reference>/<run>/`) and lists the files: open them before
  sending. Restricted and demonstration records are never included, and values from a source whose reuse
  terms are not confirmed are withheld and listed. A run that fails or is interrupted can never be sent.
  *Send test* mails the set to your own address with a `[TEST]` subject; *Send to …* mails the requester
  (only if they agreed to be contacted). Without email, download the files and deliver them yourself.

## 2b. Public API keys
Anonymous reads of the public API stay open. **Admin → API keys** issues a key to a partner who needs a
named, rate-limited connection: label, organisation, contact, hourly limit (blank = 1,000;
`FSH_API_KEY_DEFAULT_RATE_PER_HOUR`). The key is shown **once**; only its hash is stored, so a lost key is
reissued, never recovered. Partners send it as `X-API-Key: fsh_live_…`. An unknown key gets 401, a revoked
one 403, and a key over its hourly limit 429 with `Retry-After`. **Revoke** keeps the row for the record.

## 2c. System Monitor
- **Overview:** technical health (checks, errors in the last hour, regressions), data freshness (each
  operational source against its cadence, and each country against the Hub's own refresh interval) and the
  worse of the two. A source where some countries missed their refresh is *lagging*, with the countries named;
  the public `/health` gives the same as counts (`sources_behind`, `behind`). Unhandled server errors and 5xx answers
  are recorded with a request id (also returned to the browser as `X-Request-ID`); deliberate refusals (4xx)
  are not. The web app reports its own failed API calls (5xx and network failures only).
- **Issues** group errors by kind and route. Set *investigating*, *resolved* or *ignored*; an issue that
  happens again after being resolved or ignored comes back as *regression* by itself.
- **User reports** come from the public **Report a problem** page. *Feedback* is not a defect and does not
  count as an open problem.
- **Deployments** lists each release the first time it booted (`RENDER_GIT_COMMIT`).
- Kept: events 90 days; issues, reports, deployments and data requests indefinitely. The daily metrics job
  purges old events, expired session revocations, reset links and rate-limit counters.
- Nothing recorded contains request bodies, headers, cookies, tokens or form contents.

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

### Source notices (releases published before a structured file exists)
- **Approve**: sign in as a reviewer, open Module 1 for the country, open the linked document, compare every figure and
  date, then choose *I compared it with the document: approve*. *Withdraw* hides it again. Both are in the audit log.
  A reviewer with a country scope can act only on those countries.
- A notice marked as taken from a secondary source has not been checked against its document by anyone yet.
- **Add a release**: add an entry to `backend/app/registry/source_notices.py` (publisher, document date, links, periods,
  rounded figures, scope in English and French) and deploy. It stays hidden until approved.
- The System Monitor raises an issue when a listed cycle is newer than the one loaded. It can only know of listed
  cycles: check CILSS and national pages in March-April and November.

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
| Sign-in works but pages say 401 | the session ended (password change or reset, disable, "sign out everywhere", sign-out) | sign in again |
| "Confirm your email address first" / "awaiting approval" at sign-in | Admin → Users: the account's status | resend the confirmation, or approve it once confirmed |
| Emails do not arrive | System Monitor → Health → *outgoing email* | set `FSH_SMTP_*` on `fsh-api` (DEPLOYMENT.md §1); meanwhile use the on-screen links and downloads |
| Someone quotes an error reference | System Monitor → Events, search the request id | the event links to its issue and stack |
| CORS errors in the browser console | `FSH_CORS_ORIGINS` on `fsh-api` | add the web origin (custom domain) and redeploy |
| Disk issue on Admin | `/data` usage in the Operations storage table | lower `FSH_BACKUP_KEEP`, or enlarge the disk in Render |
| Out-of-memory restarts | `cat /sys/fs/cgroup/memory.events` over SSH | large ingestion runs: run them one dataset at a time, or raise the plan |
| `restore-test` failed | the job's error on Admin → Operations | read the message; a client/server version mismatch needs the image's `PG_CLIENT_MAJOR` to match the database |

## 8. Network access to the database
`fsh-api` reaches `fsh-db` over Render's private network; the database does not need to be reachable from
the internet. In Render → `fsh-db` → **Networking**, remove `0.0.0.0/0` and save. When someone needs direct
access (for example a bulk load from an office machine), add that machine's public address as `/32`, do the
work, and remove the rule again. For queries, prefer the Shell on `fsh-api`, which already has access.
