#!/bin/sh
# Restore the production seed into the Render database, replacing everything in its public schema.
#
# Suspend the fsh-api service in Render first (it holds connections and would re-run migrations), then:
#   FSH_TARGET_URL='postgresql://...external URL from the Render dashboard...' \
#     sh backend/scripts/deploy/prod_restore.sh [dump-file]
# Resume fsh-api afterwards: on start it runs migrations (already at head) and the idempotent seed.
#
# A single multi-gigabyte COPY over the internet is fragile (the connection dropped after 34 minutes on the
# first attempt), so the restore runs in three phases:
#   1. schema and every table except observations, from the dump (prod_dump.sh);
#   2. observations streamed from the local database in one batch per dataset x country, each its own short
#      connection and transaction, with retries; finished batches are recorded so a re-run resumes;
#   3. indexes, constraints and the coverage view, from the dump.
# Re-run with FSH_RESUME=1 to skip phase 1 and continue phase 2 where it stopped.
#
# Phase 2 reads the local database, so do not ingest locally between prod_dump.sh and this restore.
# The client tools come from the local postgis/postgis:16 container, matching the server's major version.
set -eu
# Git Bash on Windows would rewrite container paths such as /tmp/...; harmless elsewhere.
export MSYS_NO_PATHCONV=1
: "${FSH_TARGET_URL:?set FSH_TARGET_URL to the Render external database URL}"
DUMP="${1:-data/deploy/fsh_prod.dump}"
CONTAINER="${FSH_DB_CONTAINER:-fsh-db-1}"
RESUME="${FSH_RESUME:-0}"
# FSH_ALLOW_LOCAL_TARGET=1 permits a rehearsal into a scratch database in the local container.
if [ "${FSH_ALLOW_LOCAL_TARGET:-0}" != "1" ]; then
  case "$FSH_TARGET_URL" in
    *localhost*|*127.0.0.1*|*@db:*) echo "Refusing: FSH_TARGET_URL points at a local database" >&2; exit 2 ;;
  esac
fi
docker cp "$DUMP" "$CONTAINER:/tmp/fsh_prod.dump"
docker exec -e URL="$FSH_TARGET_URL" -e RESUME="$RESUME" "$CONTAINER" sh -c '
set -eu
LOCAL="psql -U fsh -d fsh -v ON_ERROR_STOP=1 -tA"
# Application objects only: the local PostGIS image also ships tiger/topology/fuzzystrmatch, which the Hub
# does not use and managed services may refuse; extension comments need superuser.
pg_restore -l /tmp/fsh_prod.dump | grep -vE "tiger|topology|fuzzystrmatch| EXTENSION - | COMMENT - EXTENSION " \
  > /tmp/fsh_all.list
grep -v "TABLE DATA public observations " /tmp/fsh_all.list > /tmp/fsh_noobs.list

if [ "$RESUME" != "1" ]; then
  echo "== phase 1: schema and reference tables"
  rm -f /tmp/fsh_chunks.done
  psql "$URL" -v ON_ERROR_STOP=1 -q -c "DROP SCHEMA public CASCADE;" -c "CREATE SCHEMA public;" \
       -c "CREATE EXTENSION IF NOT EXISTS postgis;"
  pg_restore --no-owner --no-acl --exit-on-error --section=pre-data --section=data -L /tmp/fsh_noobs.list \
    -d "$URL" /tmp/fsh_prod.dump
fi

echo "== phase 2: observations in batches"
touch /tmp/fsh_chunks.done
$LOCAL -F"|" -c "SELECT dataset_id, iso3, count(*) FROM observations GROUP BY 1, 2 ORDER BY 1, 2" > /tmp/fsh_chunks.txt
total=$(wc -l < /tmp/fsh_chunks.txt); i=0
while IFS="|" read -r ds iso n; do
  i=$((i + 1)); key="$ds|$iso"
  if grep -qxF "$key" /tmp/fsh_chunks.done; then continue; fi
  where="dataset_id = '"'"'$ds'"'"' AND iso3 = '"'"'$iso'"'"'"
  ok=0
  for attempt in 1 2 3 4 5; do
    if $LOCAL -c "COPY (SELECT * FROM observations WHERE $where) TO STDOUT (FORMAT binary)" \
       | psql "$URL" -v ON_ERROR_STOP=1 -q -c "COPY observations FROM STDIN (FORMAT binary)"; then
      ok=1; break
    fi
    echo "   retry $attempt for $key" >&2; sleep $((attempt * 10))
  done
  if [ "$ok" != "1" ]; then echo "FAILED batch $key after 5 attempts; re-run with FSH_RESUME=1" >&2; exit 1; fi
  echo "$key" >> /tmp/fsh_chunks.done
  echo "   [$i/$total] $key $n rows"
done < /tmp/fsh_chunks.txt
loc=$($LOCAL -c "SELECT count(*) FROM observations")
rem=$(psql "$URL" -tA -c "SELECT count(*) FROM observations")
echo "   observations local=$loc render=$rem"
[ "$loc" = "$rem" ] || { echo "Row counts differ; re-run with FSH_RESUME=1 after checking" >&2; exit 1; }

echo "== phase 3: indexes, constraints, coverage view"
pg_restore --no-owner --no-acl --exit-on-error --section=post-data -L /tmp/fsh_all.list -d "$URL" /tmp/fsh_prod.dump
psql "$URL" -v ON_ERROR_STOP=1 -c "UPDATE baskets SET created_by = NULL;" -c "ANALYZE;" \
     -c "SELECT (SELECT count(*) FROM observations) AS observations, (SELECT count(*) FROM users) AS users,
                (SELECT count(*) FROM observation_coverage) AS coverage_rows,
                (SELECT version_num FROM alembic_version) AS migration;"
'
docker exec "$CONTAINER" rm -f /tmp/fsh_prod.dump /tmp/fsh_all.list /tmp/fsh_noobs.list /tmp/fsh_chunks.txt
echo "Restore complete. Resume fsh-api, then create the first admin from the Render shell:"
echo "  python -m app.cli create-user --force --role admin --email <you@org> --name '<name>'"
