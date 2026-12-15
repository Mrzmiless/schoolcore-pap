#!/bin/sh
set -eu

# Ensure runtime dirs exist (useful when mounting empty volumes)
mkdir -p /app/database /app/config 2>/dev/null || true

# Auto-initialize the SQLite database on first run (production/dev convenience).
# init-db refuses to replace an existing file, so this is safe.
DB_PATH="${SQLITE_PATH:-database/schoolcore.db}"
case "$DB_PATH" in
  /*) RESOLVED_DB_PATH="$DB_PATH" ;;
  *)  RESOLVED_DB_PATH="/app/$DB_PATH" ;;
esac

if [ ! -f "$RESOLVED_DB_PATH" ]; then
  echo "[entrypoint] Database not found at $RESOLVED_DB_PATH. Initializing..."
  python launch.py init-db
else
  echo "[entrypoint] Database found at $RESOLVED_DB_PATH. Skipping init."
fi

exec "$@"