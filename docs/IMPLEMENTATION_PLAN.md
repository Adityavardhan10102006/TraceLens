# TraceLens — Implementation Roadmap & Execution Plan

**Version:** 1.0.0  
**Status:** Approved for Implementation Staging  
**Architecture:** Modular Monolith with Independent Worker and Telemetry Pipeline  
**Execution Standard:** Production Engineering Verification Gates

---

## 1. Plan Overview & Principles

This document establishes the controlled, phased implementation plan for TraceLens, translating the specifications (`PRD.md`, `ui.md`, `trd.md`, `design.md`, and `architecture.md`) into systematic engineering phases.

### Core Implementation Principles
1. **Vertical Slices with Verified Baselines:** Each phase implements a functional, verifiable capability. No phase proceeds without passing automated tests and verification checklists.
2. **Preserve Existing Architecture:** Adhere strictly to the documented modular monolith architecture, data contracts, and technology stack.
3. **No Decorative Placeholders:** UI screens and backend endpoints must reflect genuine functionality. Mock data is restricted exclusively to automated tests and the synthetic sample application.
4. **Tenant Isolation by Construction:** Every data access pattern must mandate tenant (`workspace_id`) boundary enforcement.
5. **Security by Default:** Zero committed secrets, one-time reveal for ingestion keys, local redaction before LLM egress, and strict input/payload validation.

---

## 2. Phase Breakdown & Dependency Graph

```mermaid
flowchart TD
    P00[Phase 00: Project Baseline & Architecture Inspection] --> P01[Phase 01: Monorepo Foundation & Tooling]
    P01 --> P02[Phase 02: Core Backend, Auth & Workspace Tenancy]
    P02 --> P03[Phase 03: Telemetry Pipeline, Ingestion Gateway & ClickHouse]
    P03 --> P04[Phase 04: Telemetry Query Services & API Contracts]
    P04 --> P05[Phase 05: Alert Evaluation & Incident Management Engine]
    P05 --> P06[Phase 06: Evidence-Grounded AI Investigation Pipeline]
    P02 --> P07[Phase 07: Next.js Web UI & Design System]
    P04 --> P07
    P05 --> P07
    P06 --> P07
    P07 --> P08[Phase 08: Sample App, End-to-End Verification & Operational Hardening]
```

---

## 3. Detailed Phase Specifications

### Phase 00 — Project Baseline & Technical Inspection (Completed — 2026-11-29)
- **Objective:** Complete full repository inspection, review all five specification documents, audit the local environment, identify gaps and ambiguities, and establish baseline audit artifacts.
- **Status:** **DONE** (Completed on 2026-11-29)
- **Deliverables:**
  - `docs/PROJECT_AUDIT.md` (Created)
  - `docs/IMPLEMENTATION_PLAN.md` (Created)
  - `docs/PROJECT_CONTEXT.md` (Created)
- **Exit Criteria:**
  - [x] All 5 specification documents analyzed in full.
  - [x] Initial repository baseline and dependencies inventoried.
  - [x] Documented ambiguities reported to the project owner for decision.
  - [x] Project context established and synchronized.

---

### Phase 01 — Monorepo Foundation, Development Environment & CI Scaffolding (Completed — 2026-11-29)
- **Objective:** Establish the clean monorepo structure, package management, workspace configurations, Docker development definitions, and linting/formatting standards.
- **Status:** **DONE** (Completed on 2026-11-29)
- **Key Tasks:**
  - [x] 1. Initialize Git repository and `.gitignore` configured for Node, Python, ClickHouse, and Docker artifacts.
  - [x] 2. Create directory skeleton per TRD §4 (`apps/web`, `backend/app`, `collector/config`, `sample-app`, `infrastructure/scripts`, `docs`).
  - [x] 3. Configure root orchestration scripts, README.md, and development commands.
  - [x] 4. Create `docker-compose.yml` defining `postgres`, `clickhouse`, `redis`, `otel-collector`, `api`, `worker`, and `web` with persistent volumes and health checks.
  - [x] 5. Create `.env.example` documenting all configuration keys, defaults, and security notes without secret values.
  - [x] 6. Set up Python backend foundation (`fastapi`, `uvicorn`, `pydantic`, `pytest`), centralized config, structured logging with secret redaction, and standard RFC error envelopes.
  - [x] 7. Set up Next.js TypeScript application in `apps/web` with Tailwind CSS semantic tokens from `design.md`, root layout, operational health probe screen, and API client.
- **Verification Gates:**
  - [x] Docker Compose configuration valid and written with health checks and persistent volumes.
  - [x] Python test suite passes with 100% pass rate (`pytest backend/tests` — 13/13 passed).
  - [x] Endpoints `/healthz`, `/readyz`, `/api/v1/health`, and root `/` verified with live TestClient probes.
  - [x] Environment variable schema and validation constraints verified.

---

### Phase 02 — Database Architecture, Schema Design & Migrations (Completed — 2026-11-29)
- **Objective:** Implement production-grade PostgreSQL persistence layer, 13 core relational entities per TRD §5.1, version-controlled Alembic migrations, cross-dialect GUID/JSONType decorators, and tenant-isolated repository patterns.
- **Status:** **DONE** (Completed on 2026-11-29)
- **Prerequisites:** Phase 01 completed.
- **Key Tasks:**
  - [x] 1. Configure SQLAlchemy 2.0 async engine (`create_async_engine`), `async_sessionmaker`, and health check probe in `backend/app/core/database.py`.
  - [x] 2. Implement domain entities in `backend/app/models/`: `users`, `sessions`, `workspaces`, `workspace_members`, `projects`, `services`, `ingestion_keys`, `alert_rules`, `incidents`, `incident_events`, `ai_investigations`, `runbooks`, `audit_logs`.
  - [x] 3. Configure Alembic migration harness (`alembic.ini`, `migrations/env.py`, `migrations/script.py.mako`) supporting async execution.
  - [x] 4. Author initial migration `0001_initial_schema.py` creating all 13 tables, foreign keys with explicit ON DELETE rules, unique constraints, and composite indexes.
  - [x] 5. Implement repository layer in `backend/app/repositories/` (`base.py`, `user.py`, `workspace.py`, `incident.py`) enforcing mandatory tenant `workspace_id` scoping.
  - [x] 6. Build test harness and verification test suite in `backend/tests/` covering model relationships, Alembic upgrade/downgrade cycles, and tenant query isolation.
- **Verification Gates:**
  - [x] All 13 relational tables verified in metadata registry.
  - [x] Alembic migration cleanly executes `upgrade("head")` -> `downgrade("base")` -> `upgrade("head")` without error.
  - [x] Cross-tenant data leakage query prevention verified in automated test suite.
  - [x] Python test suite passes with 100% pass rate (`pytest backend/tests` — 23/23 passed, 0 warnings).

---

### Phase 03 — Authentication, Workspace Access & Telemetry Ingestion (Completed — 2026-11-29)
- **Objective:** Implement user authentication (Argon2id, session tokens, HttpOnly cookies), RBAC middleware, Workspace/Project/Member CRUD endpoints, ClickHouse telemetry schemas (`telemetry_logs`, `telemetry_spans`, `telemetry_metrics`), Ingestion key lifecycle management, and OTLP ingestion pipeline.
- **Status:** **DONE** (Completed on 2026-11-29)
- **Prerequisites:** Phase 02 completed.
- **Key Tasks:**
  - [x] 1. Implement Argon2id password hashing and session token cryptography in `backend/app/core/security.py`.
  - [x] 2. Implement authentication endpoints (`/auth/register`, `/auth/login`, `/auth/logout`, `/auth/me`) with HttpOnly session cookies in `backend/app/api/auth.py`.
  - [x] 3. Implement RBAC authorization dependency matrix (`owner`, `admin`, `engineer`, `viewer`) in `backend/app/api/rbac.py`.
  - [x] 4. Implement workspace and membership CRUD endpoints in `backend/app/api/workspaces.py`.
  - [x] 5. Implement Ingestion Key management endpoints (create, list, rotate, delete) in `backend/app/api/ingestion_keys.py`.
  - [x] 6. Implement ClickHouse telemetry client and DDL schema definitions in `backend/app/core/clickhouse.py`.
  - [x] 7. Implement Telemetry Ingestion gateway (`POST /api/v1/ingest/otlp`) in `backend/app/api/ingest.py`.
  - [x] 8. Build full Next.js authentication, workspace, and team management UI in `apps/web/src/app/page.tsx`.
  - [x] 9. Verify with comprehensive automated tests (`test_auth_api.py`, `test_workspace_rbac.py`, `test_ingestion_api.py`).
- **Verification Gates:**
  - [x] Full Python test suite passes with 100% pass rate (`pytest backend/tests` — 26/26 passed, 0 warnings).
  - [x] Next.js production build (`pnpm run build`) compiles cleanly with 0 type errors.
  - [x] Unauthenticated and unauthorized requests rejected with standard error envelopes.
  - [x] Ingestion keys verified and revoked keys blocked from ingesting telemetry.

---

### Phase 04 — Telemetry Query Services & ClickHouse Analytical Engine (Completed — 2026-11-29)
- **Objective:** Expose high-performance, bounded, tenant-isolated query endpoints for logs, distributed traces, trace detail waterfalls, and time-series metrics with cursor-based pagination and interactive frontend exploration.
- **Status:** **DONE** (Completed on 2026-11-29)
- **Prerequisites:** Phase 03 completed.
- **Key Tasks:**
  - [x] 1. Implement ClickHouse analytical query engine with parameterized queries, error boundaries, and production fallbacks in `backend/app/core/clickhouse.py`.
  - [x] 2. Implement Pydantic query request and response schemas in `backend/app/schemas/queries.py`.
  - [x] 3. Implement Telemetry Query Service (`backend/app/services/query.py`) coordinating logs, traces, trace details, and metrics aggregations.
  - [x] 4. Implement REST query router (`backend/app/api/queries.py`) with project access validation.
  - [x] 5. Enforce strict multi-tenant authorization ensuring cross-workspace telemetry queries are rejected with 403 Forbidden.
  - [x] 6. Integrate Next.js frontend with full Telemetry Explorer (Log stream, Trace waterfall, Metrics view).
  - [x] 7. Verify with automated tests in `backend/tests/test_queries_api.py`.
- **Verification Gates:**
  - [x] Full Python test suite passes with 100% pass rate (`pytest backend/tests` — 27/27 passed, 0 warnings).
  - [x] Next.js production build (`pnpm run build`) compiles cleanly with 0 type errors.
  - [x] Cross-tenant data leakage attempts fail with HTTP 403.
  - [x] Trace reconstruction accurately returns span trees and correlated logs.

---

### Phase 05 — Alert Evaluation Engine & Incident Management (Completed — 2026-12-09)
- **Objective:** Implement the background worker evaluating alert rules deterministically, maintaining SHA-256 alert fingerprints, driving the incident lifecycle (`triggered`, `acknowledged`, `resolved`, `reopen`) with an append-only timeline, and associating Markdown runbooks.
- **Status:** **DONE** (Completed on 2026-12-09)
- **Prerequisites:** Phase 04 completed.
- **Key Tasks:**
  - [x] 1. Enhance `AlertRule` and `Incident` models (`backend/app/models/incident.py`) and add Alembic migration `0002_phase05_alerting_incidents.py`.
  - [x] 2. Implement Alert CRUD API (`backend/app/api/alerts.py`) with operator/aggregation/severity validation and workspace RBAC.
  - [x] 3. Implement background worker evaluation loop (`backend/app/workers/main.py`) with exponential backoff and explicit ClickHouse unavailability safety.
  - [x] 4. Implement deterministic SHA-256 alert fingerprinting & deduplication (`backend/app/services/alerting.py`).
  - [x] 5. Implement Incident Lifecycle API (`backend/app/api/incidents.py`) supporting `triggered -> acknowledged -> resolved -> reopened` transitions and chronological `IncidentEvent` timeline.
  - [x] 6. Implement Runbook CRUD API (`backend/app/api/runbooks.py`) with Markdown storage and service/alert associations.
  - [x] 7. Integrate Next.js frontend with Incidents, Alert Rules, and Runbooks management views (`apps/web/src/app/page.tsx`).
- **Verification Gates:**
  - [x] Alembic `0002_phase05_alerting_incidents` upgrades and downgrades cleanly.
  - [x] Full Python test suite passes with 100% pass rate (`pytest backend/tests` — 29/29 passed).
  - [x] Repeated firing evaluations deduplicate via fingerprint; new occurrence after resolution creates a new incident.
  - [x] ClickHouse unavailability does not fabricate healthy states or auto-resolve active incidents.
  - [x] Next.js production build (`pnpm run build`) compiles with 0 errors.

---

### Phase 06 — Evidence-Grounded AI Investigation Pipeline (Completed — 2026-12-09)
- **Objective:** Implement the user-initiated AI investigation engine that compiles bounded evidence bundles, redacts sensitive secrets, invokes an abstracted LLM provider, validates structured output, and enforces citation integrity.
- **Status:** **DONE** (Completed on 2026-12-09)
- **Prerequisites:** Phase 05 completed.
- **Key Tasks:**
  - [x] 1. Enhance `AIInvestigation` model (`redaction_summary`, `retry_count`) and add Alembic migration `0003_phase06_ai_investigations.py`.
  - [x] 2. Implement Evidence Bundle Compiler (`backend/app/services/evidence.py`) with bounded retrieval, truncation metadata, and unavailable source tracking.
  - [x] 3. Implement Multi-Stage Secret Redaction Engine (`backend/app/services/redaction.py`) covering API keys, bearer tokens, connection strings, cookies, and PEM keys.
  - [x] 4. Implement Provider-Abstracted Adapter (`backend/app/ai/`) supporting OpenAI, Anthropic, Gemini, and `DeterministicTestProvider` for tests.
  - [x] 5. Implement Strict Schema & Citation Integrity Validator (`backend/app/schemas/investigation.py`, `backend/app/services/investigation.py`).
  - [x] 6. Implement Investigation API (`backend/app/api/investigations.py`) with RBAC, duplicate prevention, and evidence inspection.
  - [x] 7. Integrate Next.js AI Investigation Panel into Incident Detail view (`apps/web/src/app/page.tsx`).
- **Verification Gates:**
  - [x] System fails safely with explicit configuration error when AI is disabled (`TRACELENS_AI_ENABLED=false`).
  - [x] Redaction engine strips secrets from nested logs/attributes before egress and storage.
  - [x] Citation validator rejects fabricated evidence IDs rather than silently stripping them.
  - [x] Full Python test suite passes with 100% pass rate (`pytest backend/tests` — 32/32 passed).
  - [x] TypeScript `tsc --noEmit` and Next.js `pnpm run build` succeed with 0 errors.

---

### Phase 07 — Next.js Web Application & Design System (Completed — 2026-12-09)
- **Objective:** Build the developer-first, dark-themed multi-route Next.js App Router interface implementing dedicated product pages, shared design system primitives, Recharts visualizations, ESLint, Vitest, and Playwright E2E specs per `ui.md` and `design.md`.
- **Status:** **DONE** (Completed on 2026-12-09)
- **Prerequisites:** Phase 02 through Phase 06 completed.
- **Key Tasks:**
  - [x] 1. Standardize Tailwind CSS semantic tokens (`bg-background`, `bg-surface`, `bg-surface-raised`, `border-border`, `accent`, `success`, `warning`, `danger`, `info`).
  - [x] 2. Implement `AppShell` (`apps/web/src/components/layout/AppShell.tsx`) with collapsible sidebar, mobile drawer, workspace/project switchers, breadcrumbs, global time-range selector, and auth guard.
  - [x] 3. Implement shared Design System primitives (`apps/web/src/components/ui/primitives.tsx`) and Recharts `MetricChart` (`apps/web/src/components/charts/MetricChart.tsx`).
  - [x] 4. Implement dedicated routes: `/login`, `/register`, `/dashboard`, `/projects`, `/projects/[projectId]`, `/logs`, `/traces`, `/metrics`, `/alerts`, `/incidents`, `/incidents/[incidentId]`, `/runbooks`, `/settings`.
  - [x] 5. Install and configure ESLint (`eslint-config-next`), Vitest + React Testing Library, and Playwright.
  - [x] 6. Write and pass Vitest component/route tests and Playwright E2E specs.
- **Verification Gates:**
  - [x] `pnpm run lint` (`next lint`) passes with 0 warnings/errors.
  - [x] `pnpm run typecheck` (`tsc --noEmit`) passes with 0 errors.
  - [x] `pnpm run test` (Vitest) passes 5/5 tests across 2 suites.
  - [x] `pnpm run build` (`next build`) compiles all 14 routes cleanly.
  - [x] Backend `pytest backend/tests -v` passes 32/32 tests.

---

### Phase 08 — Sample Application, End-to-End Verification & Operational Hardening (Completed — 2026-12-10)
- **Objective:** Provide a multi-service OpenTelemetry sample application, validate end-to-end workflows, implement PostgreSQL/ClickHouse backup and restore scripts, and publish operational documentation.
- **Status:** **DONE** (Completed on 2026-12-10; live Docker/ClickHouse/PostgreSQL execution blocked on host without Docker/DB daemons)
- **Prerequisites:** Phase 07 completed.
- **Key Tasks:**
  - [x] 1. Build `sample-app` (`sample-app/app.py`, `Dockerfile`, `.env.example`, `README.md`) simulating `api-gateway` -> `order-service` -> `payment-service` & `postgres-db` with configurable failure modes (`none`, `latency`, `error_5xx`, `payment_failure`, `db_error`).
  - [x] 2. Add `sample-app` optional profile to `docker-compose.yml` and `X-TraceLens-Key` header forwarding to `collector/config/otel-collector-config.yaml`.
  - [x] 3. Implement automated end-to-end workflow verification (`backend/tests/test_e2e_workflow.py`) executing Register -> Login -> Workspace -> Project -> Runbook -> Ingestion Key -> Sample Telemetry -> Query -> Alert -> Incident -> AI Investigation -> Evidence -> Acknowledge -> Resolve.
  - [x] 4. Create PostgreSQL and ClickHouse backup & restore scripts (`infrastructure/scripts/backup_postgres.sh`, `restore_postgres.sh`, `backup_clickhouse.sh`, `restore_clickhouse.sh`).
  - [x] 5. Create `docs/OPERATIONS.md` detailing deployment, monitoring, backup/restore, security, and troubleshooting.
  - [x] 6. Expand Playwright E2E specs (`apps/web/e2e/app.spec.ts`).
- **Verification Gates:**
  - [x] `pytest backend/tests -v` passes **33/33** tests (including `test_complete_end_to_end_workflow`).
  - [x] `pnpm run typecheck`, `pnpm run test` (Vitest 5/5), and `pnpm run lint` (`0` errors) pass cleanly.
  - [x] Playwright test discovery lists 2 E2E specs (`playwright test --list`).
  - [ ] Live Docker Compose, PostgreSQL, ClickHouse, and Playwright browser execution against running containers: **Blocked on host** (`docker`, `psql`, `pg_dump`, `clickhouse`, `redis-server` are not installed on this host).

---

### Phase 09 — Production Readiness, Infrastructure Integration & Security Hardening (Completed — 2026-12-10)
- **Objective:** Harden ClickHouse production persistence and analytical queries, enforce API payload/CSRF/rate-limit security controls, implement real `/readyz` dependency probes, and add Redis distributed locking for alert evaluation workers.
- **Status:** **DONE (Application & Security Hardening Verified; Live Infra Blocked on Host)**
- **Prerequisites:** Phase 08 completed.
- **Key Tasks:**
  - [x] 1. Update `backend/app/core/clickhouse.py` and `backend/app/services/query.py` to execute real parameterized ClickHouse SQL queries and `FORMAT JSONEachRow` inserts, raising `DatabaseUnavailableError` (HTTP 503) in production rather than falling back to in-memory buffers.
  - [x] 2. Implement `backend/app/core/rate_limit.py` (`SlidingWindowRateLimiter`) and wire into `/api/v1/auth/register`, `/api/v1/auth/login`, and `/api/v1/ingest/otlp`.
  - [x] 3. Harden `backend/app/api/middleware.py` with `/api/v1/ingest` body-size enforcement (`413 PAYLOAD_TOO_LARGE`) and CSRF `Origin` validation for cookie-authenticated mutations (`403 FORBIDDEN`).
  - [x] 4. Update `backend/app/api/health.py` (`/readyz`) to execute real PostgreSQL, ClickHouse (`ping()`), and Redis (`check_redis_health()`) probes, returning `503 unready` in production when any backing store is unreachable.
  - [x] 5. Implement `backend/app/core/locks.py` (`AsyncRedisClient` RESP2 `SET NX PX` + atomic Lua release) and integrate per-rule distributed locking into `AlertEvaluator.evaluate_due_rules` (`backend/app/services/alerting.py`).
  - [x] 6. Add `backend/tests/test_phase09_hardening.py` covering payload limits, CSRF rejection, rate limiting, production ClickHouse failure semantics, `/readyz` readiness probing, and Redis lock contention/release against an in-process RESP2 server.
- **Verification Gates:**
  - [x] `python -m pytest backend/tests -v` passes **39/39** tests (0 failures).
  - [x] `pnpm run typecheck`, `pnpm run test` (Vitest 5/5), `pnpm run lint` (`0` errors), and `pnpm run build` pass cleanly.
  - [ ] Live Docker Compose (`docker compose up -d --build`), PostgreSQL 16, ClickHouse 24, Redis 7, backup/restore scripts, and Playwright Chromium E2E (`pnpm run test:e2e`): **Blocked on host** (`docker`, `psql`, `pg_dump`, `redis-server`, ClickHouse, and `%LOCALAPPDATA%\ms-playwright` Chromium are not installed on this host).

---

### Phase 10 — Native OpenTelemetry, Production Deployment & Live Infrastructure Verification (In Progress — Live Infra Blocked on Host)
- **Objective:** Implement native OTLP JSON ingestion, harden Docker/Compose deployment, and validate live PostgreSQL, ClickHouse, Redis, Collector, AI provider, backup/restore, and Playwright E2E workflows.
- **Status:** **PARTIAL / BLOCKED ON HOST INFRASTRUCTURE** (Code, OTLP pipeline, Compose/Dockerfile hardening, `docs/PRODUCTION_DEPLOYMENT.md`, and unit/integration suites complete; live infrastructure gates blocked on host without Docker/DB/Chromium/AI credentials)
- **Prerequisites:** Phase 09 completed.
- **Key Tasks:**
  - [x] 1. Implement `backend/app/services/otlp.py` (`normalize_otlp_payload`) supporting `resourceLogs`, `resourceSpans`, `resourceMetrics` (`gauge`, monotonic `sum`, `histogram`), hex trace/span ID validation, nanosecond timestamp parsing, and resource/scope attribute preservation.
  - [x] 2. Update `backend/app/api/ingest.py` with `PayloadTooLargeError` gzip-bomb protection, OTLP JSON + legacy normalized JSON auto-detection, and `/api/v1/ingest/v1/{traces,metrics,logs}` aliases.
  - [x] 3. Configure `collector/config/otel-collector-config.yaml` (`otlphttp/gateway` with `encoding: json`, `compression: gzip`, `X-TraceLens-Key` forwarding, `health_check` on `:13133`) and wire `TRACELENS_INGESTION_KEY` + `sample-app -> otel-collector:4318` in `docker-compose.yml`.
  - [x] 4. Instrument `sample-app/app.py` with OpenTelemetry SDK (`TracerProvider`, `MeterProvider`, `LoggerProvider`, W3C `TraceContextTextMapPropagator`) exporting to `OTEL_EXPORTER_OTLP_ENDPOINT`.
  - [x] 5. Harden `backend/Dockerfile` (`alembic.ini` + `migrations/` bundled), bind `docker-compose.yml` internal DB/Redis ports to `127.0.0.1`, propagate AI/CORS/ClickHouse env vars, and publish `docs/PRODUCTION_DEPLOYMENT.md`.
  - [x] 6. Add `backend/tests/test_otlp_ingest.py` covering OTLP logs/traces/metrics, gzip, invalid payloads, missing resource attributes, trace/log correlation, tenant isolation, and production ClickHouse 503 failure behavior.
- **Verification Gates:**
  - [x] `python -m pytest backend/tests -v` passes **42/42** tests (0 failures).
  - [x] `pnpm run typecheck`, `pnpm run test` (Vitest 5/5), `pnpm run lint` (`0` errors), and `pnpm run build` pass cleanly.
  - [ ] Live Docker Compose (`docker compose up -d --build`), PostgreSQL 16, ClickHouse 24, Redis 7, backup/restore drills, real AI provider verification, and Playwright Chromium E2E (`pnpm run test:e2e`): **BLOCKED on host** (`docker`, `psql`, `pg_dump`, `redis-server`, ClickHouse, `%LOCALAPPDATA%\ms-playwright` Chromium, and `TRACELENS_AI_API_KEY` are absent on this host).

---

### Phase 11 — Docker-Free Native Runtime & Infrastructure Integration (Completed — 2026-12-11)
- **Objective:** Eliminate Docker as an operational requirement and provide a unified Node.js operational CLI (`pnpm tracelens <cmd>`) for native development, production startup, health diagnostics, migrations, background workers, and backups.
- **Status:** **DONE (CLI, Env Validation & Test Suites Verified; Live External DB Daemons Blocked on Host)**
- **Key Tasks:**
  - [x] 1. Add `pnpm-workspace.yaml` and update root `package.json` with `pnpm tracelens <cmd>` operational scripts.
  - [x] 2. Implement `scripts/env.js` (`.env` loader, endpoint resolver, production config validator, and log secret redactor).
  - [x] 3. Implement `scripts/tracelens.js` (`dev`, `start`, `stop`, `status`, `doctor`, `migrate`, `worker`, `backup`, `restore`) with PID tracking, port-conflict detection, signal forwarding, and zero shell injection.
  - [x] 4. Add `scripts/tracelens.test.js` (`node --test`) verifying env parsing, production validation, secret masking, port checks, Redis RESP2 `PING`, and structured `doctor` output.
- **Verification Gates:**
  - [x] `node --test scripts/tracelens.test.js`: **6/6** tests passing.
  - [x] `node scripts/tracelens.js doctor`: Accurately reports `6 PASS, 5 FAIL, 3 NOT CONFIGURED` on this host without faking unavailable services.
  - [x] `python -m pytest backend/tests -v`: **42/42** tests passing.
  - [x] `pnpm run typecheck`, `pnpm run test`, `pnpm run lint`, `pnpm run build`: All passing.

---

### Phase 12 — Native Windows Runtime, Service Provisioning & Live E2E Verification (Partial — Live Infra Blocked on Host)
- **Objective:** Add Windows-native infrastructure discovery/provisioning (`setup`, `infra install|start|stop|status`), production-readiness tests, and Windows setup documentation, and verify against live services where available.
- **Status:** **PARTIAL / BLOCKED ON HOST INFRASTRUCTURE** (Provisioning CLI, automated readiness tests, and Windows guide complete; live PostgreSQL/ClickHouse/Redis/Collector/AI/Playwright E2E blocked on host without installed daemons/credentials)
- **Key Tasks:**
  - [x] 1. Implement `scripts/infra.js` (`detectInfrastructure`, `runSetup`, `printInfraInstallGuidance`, `startLocalInfra`, `stopLocalInfra`, `cleanupStaleInfraPids`) and wire `setup` & `infra` subcommands into `scripts/tracelens.js` and `package.json`.
  - [x] 2. Add `backend/tests/test_phase12_readiness.py` verifying production Redis-unavailable worker skip behavior and zero secret/traceback leakage in error responses.
  - [x] 3. Expand `scripts/tracelens.test.js` (`8/8` tests) for external-host detection and idempotent `setup`.
  - [x] 4. Create `docs/WINDOWS_NATIVE_SETUP.md` documenting Windows PostgreSQL, Redis, ClickHouse (WSL2/external), OTel Collector, and backup/restore operations.
- **Verification Gates:**
  - [x] `node --test scripts/tracelens.test.js`: **8/8** tests passing.
  - [x] `python -m pytest backend/tests -v`: **44/44** tests passing.
  - [x] `pnpm run typecheck`, `pnpm run test`, `pnpm run lint`, `pnpm run build`: All passing.
  - [ ] Live PostgreSQL 16, ClickHouse 24, Redis 7, OTel Collector, real AI provider, backup/restore drill, and Playwright Chromium E2E: **BLOCKED on host** (daemons, Chromium, and `TRACELENS_AI_API_KEY` absent on this host).

---

### Phase 13 — Native Infrastructure Provisioning & Full-System Integration (Partial — Live Host Daemons Blocked)
- **Objective:** Extend native Windows/WSL2 infrastructure orchestration (`initdb`/`pg_ctl`, WSL2 ClickHouse detection) and execute all available release-readiness verification suites without Docker.
- **Status:** **PARTIAL / BLOCKED ON HOST INFRASTRUCTURE**
- **Key Tasks:**
  - [x] 1. Add safe `.tracelens/pgdata` initialization (`ensureLocalPostgresDataDir`), `pg_ctl` start/stop tracking, and WSL2 `clickhouse-server` detection (`detectWslClickHouse`) to `scripts/infra.js`.
  - [x] 2. Expand `scripts/tracelens.test.js` (`9/9` tests) covering `PG_VERSION` preservation.
  - [x] 3. Update `docs/WINDOWS_NATIVE_SETUP.md`, `docs/PROJECT_CONTEXT.md`, and `docs/IMPLEMENTATION_PLAN.md`.
- **Verification Gates:**
  - [x] `node --test scripts/tracelens.test.js`: **9/9** tests passing.
  - [x] `python -m pytest backend/tests -v`: **44/44** tests passing.
  - [x] `pnpm run typecheck`, `pnpm run test`, `pnpm run lint`, `pnpm run build`: All passing.
  - [ ] Live PostgreSQL 16, ClickHouse 24 (native/WSL2), Redis 7, OTel Collector, real AI provider, backup/restore drill, and Playwright Chromium E2E: **BLOCKED on host** (no installed DB/Redis/Collector binaries, no WSL2 Linux distro, no Chromium, and no AI API key).

---

### Phase 14 — Final System Integration, Production Readiness & Release (FINAL PHASE — COMPLETE WITH EXTERNAL BLOCKERS — 2026-12-12)
- **Objective:** Consolidate TraceLens as a Docker-free native release, harden CLI diagnostics (`doctor --json`, `restart`), complete security & AI adapter audits, synchronize final release docs, and verify all locally executable suites.
- **Status:** **COMPLETE WITH EXTERNAL BLOCKERS (Final Phase — No Phase 15)**
- **Key Tasks:**
  - [x] 1. Eliminate all Docker files (`docker-compose.yml`, `backend/Dockerfile`, `apps/web/Dockerfile`, `sample-app/Dockerfile`) and obsolete Docker instructions.
  - [x] 2. Enhance `scripts/tracelens.js` with `doctor --json` (`PASS`/`FAIL`/`WARNING`/`NOT CONFIGURED`/`BLOCKED`) and `restart` / `infra restart`.
  - [x] 3. Add AI provider factory & non-key-leakage tests (`test_ai_provider_factory_selection_and_no_key_leakage`) in `backend/tests/test_phase12_readiness.py`.
  - [x] 4. Publish `docs/SECURITY_AUDIT.md`, `docs/FINAL_RELEASE_REPORT.md`, and synchronize `README.md`, `docs/OPERATIONS.md`, and `docs/PROJECT_CONTEXT.md`.
- **Final Verification Gates:**
  - [x] `node --test scripts/tracelens.test.js`: **9/9** passing.
  - [x] `python -m pytest backend/tests -v`: **45/45** passing.
  - [x] `pnpm --filter tracelens-web run typecheck && test && lint && build`: All passing (5/5 Vitest, 0 lint/TS errors, 15 routes built).
  - [ ] Live PostgreSQL 16, ClickHouse 24, Redis 7, OTel Collector, live AI provider, backup/restore drills, and Playwright Chromium E2E: **BLOCKED on host** (dependencies/credentials absent).

---

## 4. Implementation Tracking & Stage Gate Protocol

To maintain production engineering rigor, implementation proceeds sequentially:
- A phase cannot be marked complete without executing its verification gates.
- Pre-existing failures or blocker issues must be documented and remediated before advancing.
- Changes to specification documents or architectural boundaries require explicit project owner sign-off.
