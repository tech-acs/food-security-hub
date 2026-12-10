# Remaining backlog (prioritized)

Last updated: 2026-12-10. P1 = do next; P2 = needed for wider use; P3 = improvements. "Blocked" items wait
on someone outside the team; the owner and next step are given.

## P1: do next
| # | Item | Why | Concrete task |
|---|---|---|---|
| 1 | Restrict `fsh-db` network access | Inbound `0.0.0.0/0` was opened for the data load | Render → `fsh-db` → Networking: remove `0.0.0.0/0` (OPERATING_GUIDE §8) |
| 2 | Off-site backup copy | Backups share the disk they protect | Monthly `scp` of the newest set to ECA storage; later automate to S3-compatible storage (`FSH_BACKUP_DIR` → object store) |
| 3 | Second administrator | One admin account exists in production | Create it under Admin → Users |
| 4 | Decide on AI assistance | Off by default; needs a provider key and a budget | If yes: set `FSH_AI_PROVIDER=anthropic`, `FSH_AI_API_KEY`, monthly limits; review the first drafts against the claim check |
| 5 | Comtrade subscription key | Preview mode caps records and calls | Free key → `FSH_COMTRADE_API_KEY`; re-run `refresh:comtrade-annual-bilateral` |
| 6 | Sign-in rate limiting | Password guessing is only slowed by PBKDF2 | Per-account and per-IP attempt limits with back-off on `/auth/login`; audit failed attempts |

## P2: needed for wider use
| # | Item | Concrete task |
|---|---|---|
| 7 | Keyset pagination for deep evidence pages | `/observations` uses offset; add `after=<period_start,id>` on the newest-first index (`0007`) |
| 8 | "Assigned to me" review queue | Reviewer assignment on briefs; filter `/review` by assignee and stage |
| 9 | Notifications | Email or Teams message for review requests, new critical ops issues and overdue actions (needs an ECA mail relay) |
| 10 | API gaps found by the UI | `attrs` on observations; totals on paginated lists; alert counts that honour filters; admin-1 names on climate units; `missing_reason` on matrix cells |
| 11 | Raster stack | GDAL/rasterio in the worker image and a raster store; then CHIRPS v3, VHI and WorldPop through the raster methods already tested |
| 12 | CHIRPS v2 and MODIS continuity | Move rainfall to CHIRPS v3 and vegetation to VIIRS-based products before the old series end |
| 13 | Session store | Tokens live in `sessionStorage` plus a mirror cookie; consider HTTP-only cookies with CSRF protection |
| 14 | Map in the overview and REC pages | Reuse `AfricaMap` for alert density and REC membership |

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
| B1 | IPC/CH phases | IPC GSU | Request an API key → `FSH_IPC_API_KEY`, then build the adapter; projections stay contextual (METHODS.md) |
| B2 | JRC ASAP warnings | JRC | HTTP 403 from the development host; retest from Render or request access |
| B3 | National baskets/MEBs and household resource series (A08) | NSOs, ministries, WFP | Agree baskets per country; until then affordability language stays blocked by design |
| B4 | Reference event set for watch rules | Analysts | Agree past events per country and hazard to evaluate rules against |
| B5 | Licence confirmations | Data owners | Confirm PIP, JME and UNHCR terms; ASIS is non-commercial |
| B6 | WFP family registration | WFP | Confirm WFP VAM prices under family P01 and the `USD/LCU` direction assumption |
