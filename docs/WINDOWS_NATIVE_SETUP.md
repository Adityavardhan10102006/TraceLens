# TraceLens — Windows-Native Setup & Operations Guide (Docker-Free)

**Scope:** Running TraceLens natively on Windows 10/11 using Node.js (`pnpm tracelens`), Python 3.11+, and locally installed or externally hosted PostgreSQL 16, ClickHouse 24, Redis 7, and OpenTelemetry Collector.

---

## 1. Prerequisites

- **Node.js 20+** and **pnpm 10+**
- **Python 3.11+** with backend dependencies (`pip install -r backend/requirements.txt`)
- **Frontend dependencies:** `pnpm install` (from repository root)

---

## 2. Provisioning Backing Services on Windows

Run `pnpm tracelens infra install` to inspect detected executables and print install hints for missing components.

### 2.1 PostgreSQL 16 (Native Windows)
```powershell
winget install --id PostgreSQL.PostgreSQL.16 -e
```
Create the `tracelens` role and database:
```sql
CREATE USER tracelens WITH PASSWORD 'your_strong_password';
CREATE DATABASE tracelens OWNER tracelens;
```
Or point `DATABASE_URL` in `.env` to an externally hosted PostgreSQL 16 instance.

### 2.2 Redis 7 (Native Windows / Memurai / WSL2)
```powershell
winget install --id Redis.Redis -e
```
Or set `REDIS_URL` in `.env` to a Memurai, WSL2, or managed Redis 7 endpoint.

### 2.3 ClickHouse 24 (WSL2 or External Linux Host)
ClickHouse does not distribute a native Win64 server binary. On Windows without Docker:
1. **Option A (WSL2 Ubuntu):** Install `clickhouse-server` inside WSL2 (`sudo apt install clickhouse-server clickhouse-client` and `sudo service clickhouse-server start`), then keep `CLICKHOUSE_HOST=localhost`, `CLICKHOUSE_PORT=8123` in `.env`.
2. **Option B (External ClickHouse 24):** Set `CLICKHOUSE_HOST`, `CLICKHOUSE_PORT`, `CLICKHOUSE_USER`, and `CLICKHOUSE_PASSWORD` in `.env`.

### 2.4 OpenTelemetry Collector (Optional Native Binary)
Download `otelcol-contrib_windows_amd64.tar.gz` from `open-telemetry/opentelemetry-collector-releases`, place `otelcol-contrib.exe` in `PATH`, and run:
```powershell
otelcol-contrib.exe --config=collector\config\otel-collector-config.yaml
```

---

## 3. Setup, Diagnostics & Migrations

```powershell
pnpm tracelens setup              # Creates .env (if missing), .tracelens/, backups/
pnpm tracelens infra start        # Starts local pg_ctl (.tracelens/pgdata), WSL2 ClickHouse, Redis, and OTel Collector when installed
pnpm tracelens infra status       # Checks PostgreSQL, ClickHouse, Redis, and OTel Collector
pnpm tracelens doctor             # Full PASS / FAIL / NOT CONFIGURED readiness report
pnpm tracelens migrate upgrade    # Runs Alembic PostgreSQL migrations to head
pnpm tracelens migrate clickhouse # Initializes ClickHouse telemetry tables & TTL
```

---

## 4. Starting, Monitoring & Stopping TraceLens

```powershell
pnpm tracelens dev      # Starts FastAPI (:8000), Next.js (:3000), and Worker
pnpm tracelens start    # Production mode (enforces secret, DB, and AI key checks)
pnpm tracelens status   # Shows tracked PIDs and live /healthz, /readyz, DB, Redis probes
pnpm tracelens stop     # Terminates tracked child process trees cleanly
```

---

## 5. Backup & Restore

```powershell
pnpm tracelens backup ./backups
pnpm tracelens restore --postgres .\backups\postgres\<file>.dump --target-db tracelens_restore --confirm-restore
```
`restore` verifies `.sha256` checksums and refuses to run without `--confirm-restore`.
