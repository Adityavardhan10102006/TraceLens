# TraceLens Infrastructure Backup & Restore Scripts

Operational scripts for backing up and restoring both PostgreSQL (transactional metadata) and ClickHouse (analytical telemetry).

## PostgreSQL Backup & Restore

- **Backup:** `POSTGRES_PASSWORD=... ./backup_postgres.sh ./backups/postgres`
  - Uses `pg_dump --format=custom` with SHA-256 checksums and configurable `BACKUP_RETENTION_DAYS` (default 14 days).
  - Consistency: `pg_dump` provides a consistent MVCC snapshot across all 13 relational tables at backup start time.
- **Restore:** `POSTGRES_PASSWORD=... ./restore_postgres.sh <dump_file> <target_db> --confirm-restore`
  - Requires explicit target database and `--confirm-restore` to prevent accidental production overwrite.

## ClickHouse Backup & Restore

- **Backup:** `./backup_clickhouse.sh ./backups/clickhouse`
  - Exports `SHOW CREATE TABLE` DDL and gzipped `Native` format snapshots for `telemetry_logs`, `telemetry_spans`, and `telemetry_metrics`, with `MANIFEST.sha256`.
  - Consistency limitation: Table exports are per-table `SELECT *` queries over HTTP; concurrent ingestion during backup may result in slightly different cutoffs across tables. For zero-impact atomic snapshots in production, pair with ClickHouse `FREEZE` or `BACKUP TABLE` to S3/disk.
- **Restore:** `./restore_clickhouse.sh ./backups/clickhouse/<timestamp> <target_db> --confirm-restore`
