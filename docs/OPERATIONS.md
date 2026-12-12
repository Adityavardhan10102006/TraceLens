# TraceLens — Operations & Deployment Guide

**Version:** 1.1  
**Scope:** Self-hosted deployment, database initialization, monitoring, backup/restore, security hardening, and troubleshooting. See [PRODUCTION_DEPLOYMENT.md](PRODUCTION_DEPLOYMENT.md) for the full production release checklist.

---

## 1. Prerequisites

- **Native / Docker-Free Runtime:**
  - Python 3.11+ (with `backend/requirements.txt`)
  - Node.js 20+ and `pnpm` 10+
  - PostgreSQL 16+, ClickHouse 24 LTS (WSL2 or external host on Windows), Redis 7+, and optional OpenTelemetry Collector (`otelcol-contrib`)
- **Required Environment Variables:** Copy `.env.example` to `.env` and configure:
  - `TRACELENS_SECRET_KEY`: Cryptographic secret (minimum 32 random bytes in production).
  - `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `DATABASE_URL`
  - `CLICKHOUSE_HOST`, `CLICKHOUSE_PORT` (HTTP 8123), `CLICKHOUSE_DB`, `CLICKHOUSE_USER`, `CLICKHOUSE_PASSWORD`
  - `REDIS_URL`
  - Optional AI Investigation: `TRACELENS_AI_ENABLED=true`, `TRACELENS_AI_PROVIDER` (`openai|anthropic|gemini`), `TRACELENS_AI_API_KEY`, `TRACELENS_AI_MODEL`

---

## 2. Deployment & Initialization

### 2.0 Docker-Free Native CLI
```bash
pnpm tracelens setup              # Initialize .env and runtime directories
pnpm tracelens doctor --json      # Verify Node, Python, PostgreSQL, ClickHouse, Redis, OTel, and AI config
pnpm tracelens infra start        # Start local native services when installed
pnpm tracelens migrate upgrade    # Run Alembic PostgreSQL migrations
pnpm tracelens migrate clickhouse # Initialize ClickHouse telemetry tables & TTL
pnpm tracelens dev                # Start FastAPI, Next.js, and Worker together
pnpm tracelens start              # Start in production mode (strict secret/DB/AI checks)
pnpm tracelens status             # Inspect tracked PIDs and live dependency probes
pnpm tracelens restart            # Restart tracked native processes cleanly
pnpm tracelens stop               # Stop tracked native processes cleanly
```

### 2.2 PostgreSQL Migrations
```bash
cd backend
alembic upgrade head
```

### 2.3 ClickHouse Initialization
ClickHouse tables (`tracelens.telemetry_logs`, `tracelens.telemetry_spans`, `tracelens.telemetry_metrics` with 30-day TTL) can be initialized idempotently via:
```bash
python -c "import asyncio, sys; sys.path.insert(0, 'backend'); from app.core.clickhouse import telemetry_client; asyncio.run(telemetry_client.init_schema())"
```

---

## 3. Monitoring & Health Checks

- **API Liveness:** `GET /healthz` — Returns `200 OK` when the FastAPI process is responsive.
- **API Readiness:** `GET /readyz` — Executes live connectivity probes against PostgreSQL (`SELECT 1`), ClickHouse (`SELECT 1` over HTTP), and Redis (`PING`). Returns `503 Service Unavailable` (`unready`) in production if any backing store is unreachable, and marks optional local dev/test ClickHouse/Redis absence as `degraded`.
- **Worker Health & Coordination:** Monitor `tracelens-worker` logs (`python -m app.workers.main`). Multi-replica workers acquire per-rule Redis distributed locks (`tracelens:lock:alert_rule:{id}` via `SET NX PX` and atomic Lua release). If Redis is unreachable in `production`, the worker logs an error and skips the evaluation cycle rather than risking duplicate incident creation.
- **Collector Health:** OTel Collector internal metrics are exposed on port `8888`, and the `health_check` extension listens on port `13133`.
- **Native OTLP Ingestion:** `POST /api/v1/ingest/otlp` and `/api/v1/ingest/v1/{traces,metrics,logs}` accept standard OTLP/HTTP JSON (`resourceLogs`, `resourceSpans`, `resourceMetrics`) with optional `Content-Encoding: gzip`, as well as TraceLens's normalized JSON format.
- **AI Provider Availability:** When `TRACELENS_AI_ENABLED=false` or `TRACELENS_AI_API_KEY` is unset, `POST /api/v1/incidents/{id}/investigations` records status `failed` with an explicit configuration message rather than fabricating output.

---

## 4. Backup & Restore Procedures

All backup scripts reside in `infrastructure/scripts/`:

### PostgreSQL
```bash
# Backup (creates timestamped .dump + .sha256)
POSTGRES_PASSWORD=your_pw ./infrastructure/scripts/backup_postgres.sh ./backups/postgres

# Restore into an isolated target database (never overwrite prod without verification)
POSTGRES_PASSWORD=your_pw ./infrastructure/scripts/restore_postgres.sh ./backups/postgres/tracelens_pg_tracelens_20261210T000000Z.dump tracelens_restore --confirm-restore
```

### ClickHouse
```bash
# Backup (exports DDL schemas + gzipped Native snapshots + MANIFEST.sha256)
./infrastructure/scripts/backup_clickhouse.sh ./backups/clickhouse

# Restore into an explicit target ClickHouse database
./infrastructure/scripts/restore_clickhouse.sh ./backups/clickhouse/20261210T000000Z tracelens_restore --confirm-restore
```

*Note on Disaster Recovery Targets:* RPO and RTO depend on your backup schedule, storage throughput, and telemetry volume and must be validated operationally in your target environment.

---

## 5. Security Controls

- **Sessions & Cookies:** Argon2id password hashing; opaque 256-bit session tokens stored as SHA-256 hashes in `sessions`; `HttpOnly`, `SameSite=Lax` cookies (`Secure=true` in production).
- **RBAC:** Server-side workspace membership enforcement (`owner`, `admin`, `engineer`, `viewer`).
- **Ingestion Keys:** `tl_live_*` keys are shown once at creation and stored strictly as SHA-256 digests (`key_hash`). Revoked/deleted keys immediately return `401 Unauthorized`.
- **API Request Guards:** `RequestTrackingMiddleware` enforces `TRACELENS_INGESTION_MAX_BODY_BYTES` (`413 Payload Too Large`) on `/api/v1/ingest*` and validates `Origin` against `TRACELENS_CORS_ORIGINS` + request origin (`403 Forbidden`) for cookie-authenticated state-changing requests without `Authorization: Bearer`.
- **Rate Limiting:** Sliding-window rate limiters protect `/api/v1/auth/register` and `/api/v1/auth/login` (30 req / 60s per IP) and `/api/v1/ingest/otlp` (`1200` req / 60s per project+IP), returning `429 Too Many Requests`.
- **AI Privacy & Redaction:** `SecretRedactor` strips PEM keys, bearer tokens, DB connection strings, cookies, and API keys before transmitting evidence bundles to external LLM providers.
- **Backup Protection:** Store backups on encrypted volumes with `chmod 700` directory permissions; never commit `.dump` or `.env` files.

---

## 6. Troubleshooting

| Symptom | Likely Cause & Resolution |
|---|---|
| `401 Unauthorized` on `/api/v1/ingest/otlp` | Missing/invalid/revoked `X-TraceLens-Key` header. Generate a new key in `/projects/{id}`. |
| `503 DatabaseUnavailableError` in production | ClickHouse (`CLICKHOUSE_HOST:CLICKHOUSE_PORT`) is unreachable. Verify ClickHouse healthcheck. |
| Alert rule stays in `no_data` | No metrics matching `metric_target` and `service_name` within `window_seconds`. |
| AI Investigation fails immediately | `TRACELENS_AI_ENABLED=false` or missing `TRACELENS_AI_API_KEY`. Configure `.env` and restart `api`. |
| Alembic migration conflict | Run `alembic current` and `alembic history` in `backend/` before applying `alembic upgrade head`. |
