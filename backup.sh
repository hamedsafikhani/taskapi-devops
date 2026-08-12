#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-./backups}"
STAMP="$(date +%Y%m%d-%H%M%S)"
TMP="$(mktemp)"
OUT="${BACKUP_DIR}/taskdb-${STAMP}.sql.gz"

mkdir -p "$BACKUP_DIR"
trap 'rm -f "$TMP"' EXIT

echo "Dumping database..."
docker compose exec -T db pg_dump \
  -U "${DB_USER:-taskuser}" -d "${DB_NAME:-taskdb}" \
  --clean --if-exists > "$TMP"

# A dump that produced nothing is a failure, not a backup
if [ ! -s "$TMP" ]; then
  echo "ERROR: dump is empty — aborting." >&2
  exit 1
fi

if ! grep -q "PostgreSQL database dump complete" "$TMP"; then
  echo "ERROR: dump appears truncated — aborting." >&2
  exit 1
fi

gzip -c "$TMP" > "$OUT"
echo "OK: $OUT ($(du -h "$OUT" | cut -f1))"
