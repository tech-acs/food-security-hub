#!/bin/sh
# Restore a dump made by prod_dump.sh into the Render database, replacing everything in its public schema.
#
# Suspend the fsh-api service in Render first (it holds connections), then:
#   FSH_TARGET_URL='postgresql://...external URL from the Render dashboard...' \
#     sh backend/scripts/deploy/prod_restore.sh [dump-file]
# Resume fsh-api afterwards: on start it runs migrations (already at head) and the idempotent seed.
#
# The client tools come from the local postgis/postgis:16 container, matching the server's major version.
set -eu
# Git Bash on Windows would rewrite container paths such as /tmp/...; harmless elsewhere.
export MSYS_NO_PATHCONV=1
: "${FSH_TARGET_URL:?set FSH_TARGET_URL to the Render external database URL}"
DUMP="${1:-data/deploy/fsh_prod.dump}"
CONTAINER="${FSH_DB_CONTAINER:-fsh-db-1}"
# FSH_ALLOW_LOCAL_TARGET=1 permits a rehearsal into a scratch database in the local container.
if [ "${FSH_ALLOW_LOCAL_TARGET:-0}" != "1" ]; then
  case "$FSH_TARGET_URL" in
    *localhost*|*127.0.0.1*|*@db:*) echo "Refusing: FSH_TARGET_URL points at a local database" >&2; exit 2 ;;
  esac
fi
docker cp "$DUMP" "$CONTAINER:/tmp/fsh_prod.dump"
docker exec -e URL="$FSH_TARGET_URL" "$CONTAINER" sh -c '
  set -e
  # Restore only the application objects. The local PostGIS image also ships tiger/topology/fuzzystrmatch,
  # which the Hub does not use and managed services may refuse; extension comments need superuser.
  pg_restore -l /tmp/fsh_prod.dump     | grep -vE "tiger|topology|fuzzystrmatch| EXTENSION - | COMMENT - EXTENSION " > /tmp/fsh_prod.list
  psql "$URL" -v ON_ERROR_STOP=1 -c "DROP SCHEMA public CASCADE;" -c "CREATE SCHEMA public;"        -c "CREATE EXTENSION IF NOT EXISTS postgis;"
  pg_restore --no-owner --no-acl --exit-on-error -j 4 -L /tmp/fsh_prod.list -d "$URL" /tmp/fsh_prod.dump
  psql "$URL" -v ON_ERROR_STOP=1 -c "UPDATE baskets SET created_by = NULL;" \
       -c "SELECT count(*) AS observations FROM observations;" -c "SELECT count(*) AS users FROM users;"
'
docker exec "$CONTAINER" rm -f /tmp/fsh_prod.dump /tmp/fsh_prod.list
echo "Restore complete. Resume fsh-api, then create the first admin from the Render shell:"
echo "  python -m app.cli create-user --force --role admin --email <you@org> --name '<name>'"
