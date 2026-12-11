# TraceLens — Production Deployment & Release Readiness Guide

**Version:** 1.0.0  
**Scope:** Production containerized deployment, database & telemetry initialization, security hardening, backup/restore drills, and upgrade/rollback procedures.

---

## 1. Architecture Overview

TraceLens deploys as a self-hosted modular monolith with specialized storage and asynchronous worker processes:

- **Web UI (`tracelens-web`, port `3000`):** Next.js 14 standalone server (`apps/web/Dockerfile`).
- **Application API (`tracelens-api`, port `8000`):** FastAPI ASGI server (`backend/Dockerfile`) with Alembic migrations bundled at `/app/migrations`.
- **Background Worker (`tracelens-worker`):** Runs `python -m app.workers.main` for scheduled alert evaluation with Redis distributed locking.
- **PostgreSQL 16 (`tracelens-postgres`):** Transactional source of truth (users, sessions, workspaces, projects, ingestion keys, alert rules, incidents, investigations, runbooks, audit logs).
- **ClickHouse 24 LTS (`tracelens-clickhouse`):** High-volume analytical store (`telemetry_logs`, `telemetry_spans`, `telemetry_metrics`, 30-day TTL).
- **Redis 7 (`tracelens-redis`):** Distributed worker lock coordination (`SET NX PX` + atomic Lua release).
- **OpenTelemetry Collector (`tracelens-otel-collector`):** Receives OTLP gRPC (`4317`) and HTTP (`4318`), batches telemetry, and exports OTLP JSON (`gzip`) to `/api/v1/ingest/v1/{traces,metrics,logs}`.

---

## 2. Infrastructure Prerequisites

- **OS / Runtime:** Linux host (or Docker Desktop) with Docker Engine 24+ and Docker Compose v2.20+.
- **Minimum Hardware (Single-Node):** 4 vCPU, 8 GB RAM, 40 GB SSD storage.
- **Reverse Proxy:** Nginx, Caddy, or Traefik terminating TLS (`https://`) in front of `web:3000` and `api:8000`.
- **Required Credentials:** Strong PostgreSQL password, 32+ character `TRACELENS_SECRET_KEY`, and optional LLM provider API key (`openai`, `anthropic`, or `gemini`).

---

## 3. Environment Configuration

Copy `.env.example` to `.env` and configure all production values before starting containers:

```bash
cp .env.example .env
```

Required production variables:
- `TRACELENS_ENV=production`
- `TRACELENS_DEBUG=false`
- `TRACELENS_SECRET_KEY` (minimum 32 random characters; default dev key is rejected in production)
- `TRACELENS_CORS_ORIGINS=["https://tracelens.example.com"]`
- `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`
- `CLICKHOUSE_DB=tracelens`, `CLICKHOUSE_USER`, `CLICKHOUSE_PASSWORD`
- `REDIS_URL=redis://redis:6379/0`
- `NEXT_PUBLIC_API_URL=https://api.tracelens.example.com` (or reverse-proxy path)

---

## 4. Deployment Commands

```bash
# 1. Validate compose configuration
docker compose config

# 2. Build and start core stack
docker compose up -d --build

# 3. Verify container health
docker compose ps
docker compose logs --tail=100 api worker otel-collector
```

---

## 5. Database Initialization

Initialize ClickHouse schemas idempotently after `clickhouse` and `api` are healthy:

```bash
docker compose exec api python -c "import asyncio; from app.core.clickhouse import telemetry_client; asyncio.run(telemetry_client.init_schema())"
```

---

## 6. Migration Instructions

Alembic migrations are bundled inside `tracelens-api` (`/app/alembic.ini` and `/app/migrations`):

```bash
# Run migrations to latest revision
docker compose exec api alembic upgrade head

# Check current migration revision
docker compose exec api alembic current
```

---

## 7. AI Provider Configuration

AI root-cause investigation is opt-in and disabled by default (`TRACELENS_AI_ENABLED=false`). To enable:

```env
TRACELENS_AI_ENABLED=true
TRACELENS_AI_PROVIDER=openai   # openai | anthropic | gemini
TRACELENS_AI_API_KEY=sk-...
TRACELENS_AI_MODEL=gpt-4o-mini
TRACELENS_AI_TIMEOUT_SECONDS=60
```

Before transmitting evidence bundles, `SecretRedactor` strips bearer tokens, API keys, database URLs, cookies, and PEM private keys.

---

## 8. Telemetry Ingestion Setup

1. Create a workspace and project in the TraceLens UI (`/projects`).
2. Generate an ingestion key (`tl_live_...`) under Project Settings; copy the secret immediately (shown once).
3. Export `TRACELENS_INGESTION_KEY=tl_live_...` in `.env` and restart `otel-collector`:
   ```bash
   docker compose up -d otel-collector
   ```
4. Point applications at `http://<collector-host>:4318` (OTLP/HTTP) or `http://<collector-host>:4317` (OTLP/gRPC).
5. Optional synthetic telemetry validation:
   ```bash
   SAMPLE_FAILURE_MODE=db_error docker compose --profile sample up -d sample-app
   ```

---

## 9. Health Checks

- **API Liveness:** `GET /healthz` -> `200 OK` (`{"status": "ok"}`)
- **API Readiness:** `GET /readyz` -> Probes PostgreSQL (`SELECT 1`), ClickHouse (`/ping`), and Redis (`PING`). In `production`, returns `503 Service Unavailable` (`unready`) if any store is unreachable.
- **Collector Health:** `http://localhost:13133/` (health_check extension) and `http://localhost:8888/metrics`.

---

## 10. Backup and Restoration

Scripts in `infrastructure/scripts/`:

### PostgreSQL
```bash
POSTGRES_PASSWORD=... ./infrastructure/scripts/backup_postgres.sh ./backups/postgres
POSTGRES_PASSWORD=... ./infrastructure/scripts/restore_postgres.sh ./backups/postgres/<file>.dump tracelens_restore --confirm-restore
```

### ClickHouse
```bash
./infrastructure/scripts/backup_clickhouse.sh ./backups/clickhouse
./infrastructure/scripts/restore_clickhouse.sh ./backups/clickhouse/<timestamp> tracelens_restore --confirm-restore
```

Always verify `.sha256` checksums and test restoration into an isolated database before replacing production data.

---

## 11. Troubleshooting

- **`/readyz` returns 503:** Inspect `components` in the `/readyz` JSON response to identify whether `postgres`, `clickhouse`, or `redis` failed, then check `docker compose logs <service>`.
- **Ingestion returns `401 Unauthorized`:** Verify `TRACELENS_INGESTION_KEY` in `otel-collector` matches an active (non-revoked) project key.
- **Ingestion returns `413 Payload Too Large`:** Adjust `TRACELENS_INGESTION_MAX_BODY_BYTES` or reduce Collector `batch.send_batch_max_size`.
- **Worker skips alert evaluations:** Check Redis connectivity; in `production`, `AlertEvaluator` skips cycles when Redis is unreachable to prevent duplicate incidents.

---

## 12. Security Recommendations

- Terminate TLS at a reverse proxy so `Secure` session cookies (`HttpOnly`, `SameSite=Lax`) are transmitted strictly over HTTPS.
- Keep `postgres` (`5432`), `clickhouse` (`8123`/`9000`), and `redis` (`6379`) bound to `127.0.0.1` (default in `docker-compose.yml`).
- Set explicit `TRACELENS_CORS_ORIGINS` matching your external frontend origin to enforce CSRF `Origin` checks.
- Rotate `TRACELENS_INGESTION_KEY` and `TRACELENS_SECRET_KEY` periodically and store `.env` / backups with `chmod 600` / `700`.

---

## 13. Upgrade and Rollback Procedures

1. **Pre-Upgrade:** Run PostgreSQL and ClickHouse backups (`backup_postgres.sh`, `backup_clickhouse.sh`).
2. **Upgrade:**
   ```bash
   git pull origin main
   docker compose build api worker web
   docker compose up -d api worker web
   docker compose exec api alembic upgrade head
   ```
3. **Verify:** Confirm `GET /readyz` returns `200 ready` and inspect `docker compose logs --tail=50 api worker`.
4. **Rollback:** If a release fails verification, roll back the database only if a migration is reversible (`alembic downgrade -1`), restore the pre-upgrade `.dump` if schema-incompatible, and redeploy the previous Git tag (`git checkout <tag> && docker compose up -d --build`).
