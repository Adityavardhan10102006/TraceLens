#!/usr/bin/env bash
# TraceLens PostgreSQL Backup Script
# Usage: POSTGRES_PASSWORD=... ./backup_postgres.sh [backup_dir]
set -euo pipefail

BACKUP_DIR="${1:-./backups/postgres}"
PGHOST="${POSTGRES_HOST:-localhost}"
PGPORT="${POSTGRES_PORT:-5432}"
PGUSER="${POSTGRES_USER:-tracelens}"
PGDATABASE="${POSTGRES_DB:-tracelens}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"

if [ -z "${PGPASSWORD:-}" ] && [ -n "${POSTGRES_PASSWORD:-}" ]; then
  export PGPASSWORD="${POSTGRES_PASSWORD}"
fi

if [ -z "${PGPASSWORD:-}" ]; then
  echo "ERROR: POSTGRES_PASSWORD or PGPASSWORD environment variable must be set." >&2
  exit 1
fi

mkdir -p "${BACKUP_DIR}"
chmod 700 "${BACKUP_DIR}" || true

TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_FILE="${BACKUP_DIR}/tracelens_pg_${PGDATABASE}_${TIMESTAMP}.dump"

echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] Starting PostgreSQL backup of '${PGDATABASE}' on ${PGHOST}:${PGPORT}..."
pg_dump \
  --host="${PGHOST}" \
  --port="${PGPORT}" \
  --username="${PGUSER}" \
  --dbname="${PGDATABASE}" \
  --format=custom \
  --no-owner \
  --no-privileges \
  --file="${OUT_FILE}"

sha256sum "${OUT_FILE}" > "${OUT_FILE}.sha256"
echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] Backup completed: ${OUT_FILE}"

# Prune backups older than RETENTION_DAYS
find "${BACKUP_DIR}" -type f -name "tracelens_pg_*.dump*" -mtime +"${RETENTION_DAYS}" -delete || true
