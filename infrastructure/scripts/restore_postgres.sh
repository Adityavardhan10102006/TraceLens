#!/usr/bin/env bash
# TraceLens PostgreSQL Restore Script
# Usage: POSTGRES_PASSWORD=... ./restore_postgres.sh <dump_file> <target_db> --confirm-restore
set -euo pipefail

if [ "$#" -lt 3 ] || [ "$3" != "--confirm-restore" ]; then
  echo "Usage: $0 <dump_file> <target_db> --confirm-restore" >&2
  echo "Refusing to run without explicit target database and --confirm-restore flag." >&2
  exit 1
fi

DUMP_FILE="$1"
TARGET_DB="$2"
PGHOST="${POSTGRES_HOST:-localhost}"
PGPORT="${POSTGRES_PORT:-5432}"
PGUSER="${POSTGRES_USER:-tracelens}"

if [ -z "${PGPASSWORD:-}" ] && [ -n "${POSTGRES_PASSWORD:-}" ]; then
  export PGPASSWORD="${POSTGRES_PASSWORD}"
fi

if [ ! -f "${DUMP_FILE}" ]; then
  echo "ERROR: Backup file not found: ${DUMP_FILE}" >&2
  exit 1
fi

if [ -f "${DUMP_FILE}.sha256" ]; then
  echo "Verifying backup checksum..."
  sha256sum -c "${DUMP_FILE}.sha256"
fi

echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] Restoring '${DUMP_FILE}' into target database '${TARGET_DB}'..."
pg_restore \
  --host="${PGHOST}" \
  --port="${PGPORT}" \
  --username="${PGUSER}" \
  --dbname="${TARGET_DB}" \
  --clean \
  --if-exists \
  --no-owner \
  --no-privileges \
  "${DUMP_FILE}"

echo "Validating restored schema table count..."
psql --host="${PGHOST}" --port="${PGPORT}" --username="${PGUSER}" --dbname="${TARGET_DB}" -c "\dt"
echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] PostgreSQL restore completed cleanly."
