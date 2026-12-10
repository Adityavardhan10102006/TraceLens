#!/usr/bin/env bash
# TraceLens ClickHouse Telemetry Backup Script
# Exports DDL schemas and compressed Native snapshots for all telemetry tables.
set -euo pipefail

BACKUP_DIR="${1:-./backups/clickhouse}"
CH_HOST="${CLICKHOUSE_HOST:-localhost}"
CH_PORT="${CLICKHOUSE_PORT:-8123}"
CH_DB="${CLICKHOUSE_DB:-tracelens}"
CH_USER="${CLICKHOUSE_USER:-default}"
CH_PASSWORD="${CLICKHOUSE_PASSWORD:-}"
TABLES=("telemetry_logs" "telemetry_spans" "telemetry_metrics")

TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
DEST="${BACKUP_DIR}/${TIMESTAMP}"
mkdir -p "${DEST}"
chmod 700 "${DEST}" || true

AUTH_ARGS=()
if [ -n "${CH_PASSWORD}" ]; then
  AUTH_ARGS=(--user "${CH_USER}:${CH_PASSWORD}")
else
  AUTH_ARGS=(--user "${CH_USER}:")
fi

CH_URL="http://${CH_HOST}:${CH_PORT}"

echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] Starting ClickHouse backup from ${CH_URL} (db=${CH_DB})..."
for TBL in "${TABLES[@]}"; do
  echo "  Exporting schema and data for ${CH_DB}.${TBL}..."
  curl -fsS "${AUTH_ARGS[@]}" "${CH_URL}/" \
    --data-binary "SHOW CREATE TABLE ${CH_DB}.${TBL} FORMAT TabSeparatedRaw" \
    > "${DEST}/${TBL}.schema.sql"

  curl -fsS "${AUTH_ARGS[@]}" "${CH_URL}/" \
    --data-binary "SELECT * FROM ${CH_DB}.${TBL} FORMAT Native" \
    | gzip -c > "${DEST}/${TBL}.native.gz"
done

sha256sum "${DEST}"/* > "${DEST}/MANIFEST.sha256"
echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] ClickHouse backup completed: ${DEST}"
