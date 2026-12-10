#!/bin/sh
# Start the API. When started as root (Render mounts its persistent disk root-owned), make the object store
# writable by the unprivileged `fsh` user, then drop privileges for the application process.
set -e
DATA_DIR="${FSH_DATA_DIR:-/data}"
if [ "$(id -u)" = "0" ]; then
  mkdir -p "$DATA_DIR/objects" "$DATA_DIR/cache" "$DATA_DIR/backups"
  chown -R fsh:fsh "$DATA_DIR"
  exec setpriv --reuid=fsh --regid=fsh --init-groups "$0" "$@"
fi
alembic upgrade head
python -m app.cli seed
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --workers "${WEB_CONCURRENCY:-2}" \
  --proxy-headers --forwarded-allow-ips="*"
