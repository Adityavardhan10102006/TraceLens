#!/usr/bin/env bash
# TraceLens ClickHouse Telemetry Restore Script
# Usage: ./restore_clickhouse.sh <backup_timestamp_dir> <target_db> --confirm-restore
set -euo pipefail

if [ "$#" -lt 3 ] || [ "$3" != "--confirm-restore" ]; then
  echo "Usage: $0 <backup_timestamp_dir> <target_db> --confirm-restore" >&2
  exit 1
fi

SRC_DIR="$1"
TARGET_DB="$2"
CH_HOST="${CLICKHOUSE_HOST:-localhost}"
CH_PORT="${CLICKHOUSE_PORT:-8123}"
CH_USER="${CLICKHOUSE_USER:-default}"
CH_PASSWORD="${CLICKHOUSE_PASSWORD:-}"
TABLES=("telemetry_logs" "telemetry_spans" "telemetry_metrics")

if [ ! -d "${SRC_DIR}" ]; then
  echo "ERROR: Backup directory not found: ${SRC_DIR}" >&2
  exit 1
fi

AUTH_ARGS=()
if [ -n "${CH_PASSWORD}" ]; then
  AUTH_ARGS=(--user "${CH_USER}:${CH_PASSWORD}")
else
  AUTH_ARGS=(--user "${CH_USER}:")
fi

CH_URL="http://${CH_HOST}:${CH_PORT}"

if [ -f "${SRC_DIR}/MANIFEST.sha256" ]; then
  (cd "${SRC_DIR}" && sha256sum -c MANIFEST.sha256)
fi

curl -fsS "${AUTH_ARGS[@]}" "${CH_URL}/" --data-binary "CREATE DATABASE IF NOT EXISTS ${TARGET_DB}"

for TBL in "${TABLES[@]}"; do
  if [ -f "${SRC_DIR}/${TBL}.native.gz" ]; then
    echo "Restoring ${TARGET_DB}.${TBL}..."
    gzip -dc "${SRC_DIR}/${TBL}.native.gz" | \
      curl -fsS "${AUTH_ARGS[@]}" "${CH_URL}/?query=INSERT+INTO+${TARGET_DB}.${TBL}+FORMAT+Native" --data-binary @-
  fi
done

echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] ClickHouse restore to '${TARGET_DB}' completed."
