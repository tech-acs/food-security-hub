#!/bin/sh
# Make a production seed dump from the local development database (compose service `db`, container fsh-db-1).
#
# Keeps:     reference data, datasets, source releases, ingestion runs, observations (+ revisions, quarantine),
#            coverage view, baskets.
# Leaves out (schema only, no rows): accounts, briefs, reviews, publications, verification requests,
#            decisions, questions, actions, evidence packs, product runs, watch alerts, audit events.
#            These are development and test records; production starts its own.
#
# Usage: sh backend/scripts/deploy/prod_dump.sh [output-file]   (default: data/deploy/fsh_prod.dump)
set -eu
# Git Bash on Windows would rewrite container paths such as /tmp/...; harmless elsewhere.
export MSYS_NO_PATHCONV=1
CONTAINER="${FSH_DB_CONTAINER:-fsh-db-1}"
OUT="${1:-data/deploy/fsh_prod.dump}"
mkdir -p "$(dirname "$OUT")"
EXCLUDE=""
for t in users briefs brief_versions brief_signoffs brief_clearances review_items review_comments publications verification_requests \
         decision_records decision_questions action_items evidence_packs audit_events watch_alerts \
         product_runs product_run_inputs; do
  EXCLUDE="$EXCLUDE --exclude-table-data=public.$t"
done
# shellcheck disable=SC2086
docker exec "$CONTAINER" pg_dump -U fsh -d fsh -Fc -Z 6 --no-owner --no-acl $EXCLUDE -f /tmp/fsh_prod.dump
docker cp "$CONTAINER:/tmp/fsh_prod.dump" "$OUT"
docker exec "$CONTAINER" rm -f /tmp/fsh_prod.dump
ls -l "$OUT"
