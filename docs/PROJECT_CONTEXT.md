# TraceLens — Persistent Project Context

**Document Purpose:** Living operational and architectural reference for TraceLens, maintained across all engineering phases to guarantee continuity, trace design decisions, and track implementation progress against specifications.  
**Current Phase:** Phase 14 — Final Release Phase (COMPLETE WITH EXTERNAL BLOCKERS)  
**Last Updated:** 2026-12-12  
**Version:** 2.4.0  

---

## 1. Project Architecture & Repository Structure

### 1.1 Architectural Topology
TraceLens is built as a self-hosted modular monolith designed for single-node containerized deployment via Docker Compose, with independent scaling paths for analytical telemetry ingestion and asynchronous worker processes:

```text
                  +----------------------------------------------+
                  |               Public Network                 |
                  +----------------------------------------------+
                                         |
                                         v
                         +-------------------------------+
                         | Reverse Proxy (TLS / Routing) |
                         +-------------------------------+
                            |                         |
                            v                         v
              +--------------------+     +--------------------------+
              | Next.js Web UI     |     | FastAPI Application API  |
              | (apps/web)         |     | (backend/app)            |
              +--------------------+     +--------------------------+
                        |                             |
                        +--------------+--------------+
                                       |
          +----------------------------+----------------------------+
          |                            |                            |
          v                            v                            v
+--------------------+       +--------------------+       +--------------------+
| PostgreSQL 16      |       | ClickHouse 24 LTS  |       | Redis 7            |
| (Transactional DB) |       | (Telemetry Engine) |       | (Queue & Cache)    |
+--------------------+       +--------------------+       +--------------------+
          ^                            ^                            |
          |                            |                            v
          |                  +--------------------+       +--------------------+
          +------------------| Background Worker  |<------| Asynchronous Tasks |
                             | (backend/app/worker|       +--------------------+
                             +--------------------+
                                       |
                                       v
                             +--------------------+
                             | AI Provider Adapter| (Optional Cloud LLM Egress)
                             +--------------------+
```

### 1.2 Implemented Monorepo Structure (per TRD §4)
```text
C:\aditya\TraceLens\
├── .agent/
│   └── rules/
│       └── tracelens-project.md   # Project-wide engineering rules (21 mandatory principles)
├── apps/
│   └── web/
│       ├── public/
│       │   └── .gitkeep
│       ├── src/
│       │   ├── app/
│       │   │   ├── globals.css    # Design tokens matching design.md §4
│       │   │   ├── layout.tsx     # Root HTML layout (dark theme, accessibility)
│       │   │   └── page.tsx       # System health & operational probe dashboard
│       │   └── lib/
│       │       └── api.ts         # API client with standard envelope unwrapping
│       ├── Dockerfile             # Multi-stage standalone Next.js container
│       ├── next.config.mjs        # Next.js configuration
│       ├── package.json           # Frontend dependencies
│       ├── postcss.config.js      # PostCSS configuration
│       ├── tailwind.config.ts     # Tailwind config with semantic tokens
│       └── tsconfig.json          # TypeScript strict configuration
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── health.py          # /healthz (liveness), /readyz (readiness), /api/v1/health
│   │   │   ├── middleware.py      # Request ID, timing, and security headers
│   │   │   └── __init__.py
│   │   ├── core/
│   │   │   ├── config.py          # Centralized Pydantic v2 settings & validation
│   │   │   ├── errors.py          # Exception hierarchy & TRD §6 error envelope handlers
│   │   │   ├── logging.py         # Structured logging & secret masking filter
│   │   │   └── __init__.py
│   │   ├── integrations/
│   │   │   └── __init__.py        # External adapters (OTel, ClickHouse, LLMs)
│   │   ├── models/
│   │   │   └── __init__.py        # SQLAlchemy entities (Phase 02)
│   │   ├── repositories/
│   │   │   └── __init__.py        # Tenant-scoped data access (Phase 02)
│   │   ├── schemas/
│   │   │   ├── common.py          # Shared response envelopes & health models
│   │   │   └── __init__.py
│   │   ├── services/
│   │   │   └── __init__.py        # Domain business logic (Phase 02+)
│   │   ├── workers/
│   │   │   ├── main.py            # Background worker process entrypoint
│   │   │   └── __init__.py
│   │   ├── main.py                # FastAPI app factory & lifespan diagnostics
│   │   └── __init__.py
│   ├── tests/
│   │   ├── conftest.py            # Test fixtures & isolated TestClient
│   │   ├── test_config.py         # Settings & environment validation tests
│   │   ├── test_errors.py         # Custom exceptions & envelope tests
│   │   ├── test_health.py         # Liveness & readiness probe tests
│   │   ├── test_logging.py        # Secret masking & request ID context tests
│   │   └── __init__.py
│   ├── Dockerfile                 # Multi-stage Python 3.11 container
│   └── requirements.txt           # Pinned backend dependencies
├── collector/
│   └── config/
│       └── otel-collector-config.yaml # OTel Collector pipeline & gateway exporter
├── docs/
│   ├── IMPLEMENTATION_PLAN.md     # 8-phase implementation roadmap
│   ├── PROJECT_AUDIT.md           # Phase 00 technical baseline & gap analysis
│   └── PROJECT_CONTEXT.md         # Persistent living project reference (this file)
├── infrastructure/
│   └── scripts/
│       └── README.md              # Operational scripts placeholder (Phase 08)
├── sample-app/
│   └── README.md                  # Synthetic telemetry generator placeholder (Phase 08)
├── scripts/
│   ├── status.js                  # Service connectivity and health monitor
│   ├── stop.js                    # Local development process stopper
│   └── test-servers.js            # Automated startup verification suite
├── .env.example                   # Full environment configuration specification
├── .gitignore                     # Git ignore rules for Python, Node, DB, OS
├── architecture.md                # System architecture specification
├── design.md                      # Design system, visual language & tokens
├── docker-compose.yml             # Self-hosted container orchestration
├── package.json                   # Root orchestrator scripts (concurrently)
├── PRD.md                         # Product requirements document
├── README.md                      # Operator guide & local development documentation
├── trd.md                         # Technical requirements document
└── ui.md                          # UI screens, flows, and interaction specification
```

---

## 2. Technology Decisions & Established Conventions

| Area | Decision / Selection | Rationale & Constraint |
|---|---|---|
| **Architecture** | Modular Monolith | Simplifies self-hosted deployment and operational complexity while maintaining clean separation of concerns for future service extraction. |
| **Frontend** | Next.js (App Router), TypeScript, Tailwind CSS | High performance, server-side data fetching where appropriate, strict typing, and cohesive developer tool aesthetics per `design.md`. |
| **Backend API** | Python 3.11+, FastAPI, Pydantic v2 | High-throughput asynchronous REST API, native OpenAPI contract generation, and robust schema validation. |
| **Config Management** | Centralized Pydantic v2 `BaseModel` + `python-dotenv` | Type-safe environment loading from `.env`, strict port/debug validation, and production constraint checks. Zero extra dependencies. |
| **Error Handling** | RFC-style standardized JSON envelopes | Consistent shape matching TRD §6: `{ "error": { "code", "message", "details" }, "meta": { "request_id", "timestamp" } }`. |
| **Logging** | Structured logging with secret redaction | Context-aware request IDs, correlation IDs, and automated regex masking for passwords, tokens, connection strings, and Authorization headers. |
| **Health Probes** | Independent `/healthz` (liveness) and `/readyz` (readiness) | Separation of process liveness from operational readiness; extensible component status reporting for PostgreSQL, ClickHouse, and Redis. |
| **Transactional DB** | PostgreSQL 16 with SQLAlchemy 2.0 & Alembic | ACID compliance for users, tenancy, alert rules, incidents, and audit logs. Strict UUID primary keys and UTC timestamps. |
| **Telemetry DB** | ClickHouse 24.x LTS | Columnar analytical database optimized for high-write, partitioned, time-series telemetry queries (logs, spans, metrics). |
| **Queue / Ephemeral Cache** | Redis 7 | Lightweight message broker and fast cache for background workers (alert evaluations, AI jobs) and session key caching. |
| **Telemetry Transport** | OpenTelemetry (OTLP) | Industry-standard protocol for logs, metrics, and traces, eliminating vendor lock-in. |
| **Design System** | Dark-first semantic CSS tokens | `--background`, `--surface`, `--surface-raised`, `--border`, `--text-primary`, `--text-secondary`, `--text-muted`, `--accent`, `--success`, `--warning`, `--danger`, `--info`. |
| **Local Dev Workflow** | Docker-Free Dual Mode (`concurrently`) | Root package.json running FastAPI (`pnpm dev:backend`) and Next.js (`pnpm dev:frontend`) simultaneously via `pnpm dev`, with service monitor (`pnpm status`) and process stopper (`pnpm stop`). Docker Compose preserved as optional deployment. |

---

## 3. Features Implemented During Current Phase (Phase 01)

Phase 01 established the core application foundation and development environment:
1. **Version Control & Repository Baseline:** Initialized Git repository, established comprehensive `.gitignore`.
2. **Environment & Configuration:** Created `.env.example` documenting all configuration keys with safe development defaults and zero secrets. Implemented centralized, validated Pydantic v2 `Settings` in `backend/app/core/config.py`.
3. **Structured Logging & Redaction:** Implemented contextvar-based request ID tracking and secret masking filter in `backend/app/core/logging.py`.
4. **Error Handling Architecture:** Implemented domain exception hierarchy (`AppException`, `ValidationError`, `NotFoundError`, `ConflictError`, `DatabaseUnavailableError`) and standardized error envelope handlers in `backend/app/core/errors.py`.
5. **FastAPI Application Entrypoint:** Implemented application factory `create_app()` with lifespan startup diagnostics, request tracking middleware, latency measurement, and security headers in `backend/app/main.py` and `backend/app/api/middleware.py`.
6. **Health & Readiness Probes:** Implemented `/healthz`, `/readyz`, `/api/v1/health`, and root `/` in `backend/app/api/health.py`.
7. **Background Worker Scaffolding:** Implemented worker process entrypoint with signal handling and graceful shutdown in `backend/app/workers/main.py`.
8. **Frontend Application Foundation:** Scaffolded Next.js 14 TypeScript app in `apps/web/` with Tailwind CSS semantic tokens matching `design.md`, root layout, operational health probe page, and API client in `apps/web/src/lib/api.ts`.
9. **Collector Configuration:** Created `collector/config/otel-collector-config.yaml` with memory limiter, batch processor, and OTLP HTTP gateway exporter.
10. **Containerization & Orchestration:** Created root `docker-compose.yml` orchestrating `postgres`, `clickhouse`, `redis`, `otel-collector`, `api`, `worker`, and `web` with health checks, and multi-stage `Dockerfile`s for backend and frontend.
11. **Testing Foundation:** Built Pytest test suite covering config validation, custom errors, health probes, and logging secret masking with 100% pass rate (13/13 passed).
12. **Documentation:** Created root `README.md` with complete developer workflows, setup commands, and architectural guides.
13. **Docker-Free Local Development Workflow:** Implemented root `package.json` with `concurrently` orchestrating FastAPI (`dev:backend`) and Next.js (`dev:frontend`), created `scripts/status.js` for port/service monitoring, `scripts/stop.js` for clean process termination, and documented native installation guides for PostgreSQL, ClickHouse, Redis, and OTel Collector for Windows (PowerShell/CMD). Docker Compose preserved as optional deployment environment.

---

## 4. Important Files Created, Modified, or Removed

- `.gitignore` (Created): Git ignore patterns for Python, Node, database data, IDEs, and environments.
- `.env.example` (Created): Complete environment variable schema with zero secrets.
- `docker-compose.yml` (Created): Full self-hosted Docker Compose stack with persistent volumes and healthchecks.
- `README.md` (Created): Developer setup guide, architecture layout, and verified commands.
- `collector/config/otel-collector-config.yaml` (Created): OpenTelemetry Collector pipeline definition.
- `package.json` (Created): Root package orchestrating frontend, backend, test, and monitoring scripts via `concurrently`.
- `scripts/status.js` (Created): Service connectivity and port reachability monitor.
- `scripts/stop.js` (Created): Process termination utility for ports 8000 and 3000.
- `scripts/test-servers.js` (Created): Automated startup and probe verification suite.
- `backend/requirements.txt` (Created): Pinned Python backend dependencies.
- `backend/Dockerfile` (Created): Multi-stage container build for FastAPI and Worker.
- `backend/app/core/config.py` (Created): Centralized settings and environment validation.
- `backend/app/core/logging.py` (Created): Structured logging, request ID contextvar, and secret masking.
- `backend/app/core/errors.py` (Created): Custom exception hierarchy and TRD §6 error envelope handlers.
- `backend/app/schemas/common.py` (Created): Shared Pydantic response models.
- `backend/app/api/middleware.py` (Created): Request ID tracking, response latency, and security headers.
- `backend/app/api/health.py` (Created): Liveness (`/healthz`), readiness (`/readyz`), and API health endpoints.
- `backend/app/main.py` (Created): Application factory with lifespan startup diagnostics.
- `backend/app/workers/main.py` (Created): Worker entrypoint with safe shutdown.
- `backend/tests/conftest.py` (Created): Isolated test fixtures and TestClient.
- `backend/tests/test_config.py` (Created): Configuration and validation unit tests.
- `backend/tests/test_errors.py` (Created): Exception and error envelope unit tests.
- `backend/tests/test_health.py` (Created): Probe and status unit tests.
- `backend/tests/test_logging.py` (Created): Secret masking and request ID unit tests.
- `apps/web/package.json` (Created): Next.js dependencies.
- `apps/web/tsconfig.json` (Created): Strict TypeScript compiler options.
- `apps/web/next.config.mjs` (Created): Standalone output configuration.
- `apps/web/tailwind.config.ts` (Created): Semantic token mappings from design.md.
- `apps/web/src/app/globals.css` (Created): CSS custom properties for design tokens.
- `apps/web/src/app/layout.tsx` (Created): Root HTML layout with dark theme.
- `apps/web/src/app/page.tsx` (Created): Operational baseline health probe screen.
- `apps/web/src/lib/api.ts` (Created): API client with standard envelope unwrapping.
- `apps/web/Dockerfile` (Created): Multi-stage Next.js standalone container.

---

## 5. Database Schema & Migration Status

- **PostgreSQL:** No migrations executed yet. Entity specifications defined in `trd.md` §5.1 (`users`, `sessions`, `workspaces`, `workspace_members`, `projects`, `services`, `ingestion_keys`, `alert_rules`, `incidents`, `incident_events`, `ai_investigations`, `runbooks`, `audit_logs`). Scheduled for Phase 02.
- **ClickHouse:** No tables created yet. Target schemas defined in `trd.md` §5.2 (`telemetry_logs`, `telemetry_spans`, `telemetry_metrics`). Scheduled for Phase 03.

---

## 6. API Contracts & Integration Status

- **Implemented Endpoints:**
  - `GET /healthz`: Process liveness probe (200 OK, `{"status": "ok"}`).
  - `GET /readyz`: Operational readiness probe (200 OK / 503 Service Unavailable, returns component statuses).
  - `GET /api/v1/health`: API status wrapped in standard envelope `{ "data": HealthResponse, "meta": MetaResponse }`.
  - `GET /`: Root service index with runtime metadata.
- **OpenAPI Schema:** Automatically exposed at `/openapi.json` and interactive docs at `/docs` (disabled in production per security standards).

---

## 7. Authentication & Authorization Status

- **Design Approved for Implementation:**
  - Password hashing via Argon2id.
  - Stateful session tokens stored in PostgreSQL and cached in Redis.
  - Transmission via `HttpOnly`, `SameSite=Lax` cookies.
  - CSRF protection for mutating requests.
  - Ingestion keys hashed via SHA-256 with single-reveal raw keys at generation.
  - Role-Based Access Control: Workspace Owner, Admin, Engineer, Viewer.
- **Implementation Status:** Unimplemented (Scheduled for Phase 02).

---

## 8. Important Implementation Decisions & Rationale

1. **Pydantic v2 Settings without Extra Packages:** Constructed the settings loader using standard `pydantic` and `python-dotenv` directly, providing full type validation, port bounds checking, and production secret enforcement without requiring external network downloads.
2. **Deterministic Error Envelope:** Implemented custom exception handlers for both FastAPI and Starlette HTTPExceptions ensuring that even unmapped 404s and 405s return the structured envelope `{ "error": { "code", "message" }, "meta": { "request_id", "timestamp" } }`.
3. **Secret Redaction at Logger Level:** Configured a custom `SecretMaskingFilter` on root log handlers to scrub bearer tokens, passwords, API keys, and connection strings from log outputs, satisfying TRD §13 security requirements.
4. **Honest Readiness Probing:** Readiness probe (`/readyz`) reports configured component targets honestly without fabricating live database connections before those services are implemented.
5. **Semantic Design Tokens:** Frontend Tailwind configuration maps directly to CSS custom properties defined in `apps/web/src/app/globals.css`, ensuring full compliance with `design.md` §4 without hardcoded color hexes.

---

## 9. Tests Executed & Results

- **Automated Pytest Suite (`python -m pytest backend/tests -v`):**
  - `test_default_settings_instantiation`: PASSED
  - `test_port_validation_range`: PASSED
  - `test_cors_origins_parsing`: PASSED
  - `test_production_constraints_enforcement`: PASSED
  - `test_exception_properties`: PASSED
  - `test_error_envelope_response`: PASSED
  - `test_404_not_found_handling`: PASSED
  - `test_liveness_probe_healthz`: PASSED
  - `test_readiness_probe_readyz`: PASSED
  - `test_api_v1_health`: PASSED
  - `test_root_index`: PASSED
  - `test_secret_masking_filter`: PASSED
  - `test_request_id_context_binding`: PASSED
  - `test_alembic_upgrade_and_downgrade`: PASSED
  - `test_all_13_tables_exist`: PASSED
  - `test_user_creation_and_session`: PASSED
  - `test_user_email_uniqueness`: PASSED
  - `test_workspace_and_project_hierarchy`: PASSED
  - `test_incident_and_evidence_graph`: PASSED
  - `test_audit_log_recording`: PASSED
  - `test_user_repository_crud`: PASSED
  - `test_tenant_isolation_enforcement`: PASSED
  - `test_incident_repository_lifecycle`: PASSED
  - `test_auth_registration_and_login`: PASSED (Argon2id hashing, HttpOnly session cookie, /auth/me, logout revocation)
  - `test_workspace_crud_and_rbac`: PASSED (Role enforcement: Owner, Admin, Engineer, Viewer; cross-tenant protection; project creation permissions)
  - `test_ingestion_key_and_telemetry_pipeline`: PASSED (Key generation, X-TraceLens-Key auth, OTLP payload parsing for logs, spans, and metrics, key revocation rejection)
  - `test_telemetry_query_services_and_isolation`: PASSED (Log search by severity/keyword/time, trace aggregation, waterfall span trees, correlated logs, metric time-series queries, strict cross-tenant isolation enforcement)
  - `test_alert_evaluation_deduplication_and_recovery`: PASSED (Alert rule validation, no_data handling, firing, SHA-256 fingerprint deduplication, ClickHouse unavailability safety, auto-resolve on recovery, new incident after resolution)
  - `test_incident_lifecycle_rbac_and_isolation`: PASSED (Triggered -> Acknowledged -> Resolved -> Reopened transitions, invalid 409 transition rejection, Viewer RBAC enforcement, cross-workspace 403 isolation)
  - `test_secret_redaction_nested_and_multiline`: PASSED (API keys, connection strings, bearer tokens, session cookies, PEM private keys, `evidence_id` preservation)
  - `test_citation_integrity_validation`: PASSED (Rejects unknown evidence IDs, validates strict structured schema)
  - `test_investigation_api_end_to_end_and_rbac`: PASSED (Evidence compilation, redaction before egress, unconfigured provider error handling, deterministic test provider retry, Viewer/Outsider 403 isolation)
  - **Summary:** 32 passed in 5.71 seconds, 0 failures, 0 warnings.
- **Frontend Production Build:**
  - `tsc --noEmit` & Next.js production build (`pnpm run build`): Completed with 0 errors.
- **Live Endpoint Verification:**
  - Probed `/healthz`, `/readyz`, `/api/v1/health` with `TestClient`: Status 200 OK, valid JSON envelopes, `X-Request-ID` and `X-Response-Time-Ms` headers confirmed.
- **Docker-Free Server Startup Verification (`node scripts/test-servers.js`):**
  - Independent FastAPI backend startup on port 8000: Responding on `/readyz` (HTTP 200).
  - Independent Next.js frontend startup on port 3000: Responding on `http://localhost:3000` (HTTP 200).
  - Concurrent startup via `pnpm run dev`: Both FastAPI and Next.js responding concurrently on ports 8000 & 3000.
  - Process clean termination verified via `node scripts/stop.js`.

---

## 10. Known Issues & Unresolved Problems

1. **Host Docker CLI:** Docker CLI is not registered in the host `%PATH%`. Running containerized compose checks locally on the host machine requires launching Docker Desktop or configuring an external runner.
2. **PowerShell Script Policy:** The Windows host blocks execution of `.ps1` scripts by default. Node and Python commands must be invoked via CMD or `.cmd` binaries (`cmd /c ...`).
3. **Live ClickHouse Instance:** ClickHouse is not running locally on port 8123; automated evaluation tests run against the in-memory telemetry buffer and mocked `DatabaseUnavailableError` failure injection. Live ClickHouse alert evaluation remains unverified until a ClickHouse daemon is started.

---

## 11. Incomplete Work & Remaining Tasks

- Phase 05 scope (Alert rules, Worker evaluation loop, SHA-256 fingerprinting & deduplication, Incident state machine & timeline events, Runbook Markdown CRUD, and Next.js Incidents/Alerts/Runbooks UI) is complete and verified against isolated tests.
- Evidence-grounded AI root-cause investigation belongs to Phase 06.

---

## 12. Dependencies & Prerequisites for Upcoming Phases

- **Phase 06 Prerequisites:** Phase 05 complete (Satisfied).
- **Phase 06 Target Scope:** Evidence-grounded AI investigation pipeline (`POST /incidents/{id}/investigations`, bounded evidence bundle builder, secret redaction, provider adapter, structured output validation, and citation integrity).

---

## 13. Exact Current Implementation Status

| Milestone | Status | Details |
|---|---|---|
| **Phase 00: Project Baseline & Technical Inspection** | **DONE** | Complete audit, gap analysis, and baseline documentation. |
| **Phase 01: Core Project Foundation & Tooling** | **DONE** | Monorepo layout, settings, logging, errors, health probes, Next.js baseline, Docker Compose, 13/13 tests passing. |
| **Phase 02: Database Architecture, Schema Design & Migrations** | **DONE** | 13 relational tables, Alembic async migrations, cross-dialect GUID/JSONType, tenant-scoped repositories, 23/23 tests passing. |
| **Phase 03: Authentication, RBAC & Ingestion Pipeline** | **DONE** | Argon2id auth, session cookies, RBAC matrix, ClickHouse DDL, Ingestion gateway & keys, Next.js UI, 26/26 tests passing. |
| **Phase 04: Telemetry Query Services** | **DONE** | ClickHouse query service, log search, trace waterfall, metrics timeseries, multi-tenant isolation, Telemetry Explorer UI, 27/27 tests passing. |
| **Phase 05: Alerts & Incidents Engine** | **DONE** | Alert rules, worker evaluator with backoff, SHA-256 fingerprinting, incident state machine & timeline, runbooks, Incidents/Alerts/Runbooks UI, 29/29 tests passing. |
| **Phase 06: Evidence-Grounded AI Pipeline** | **DONE** | Evidence compiler, secret redaction, OpenAI/Anthropic/Gemini abstraction, citation integrity, Investigation API & UI, 32/32 tests passing. |
| **Phase 07: Next.js Web UI & Design System** | **DONE** | Multi-route App Router (`/login`, `/register`, `/dashboard`, `/projects`, `/logs`, `/traces`, `/metrics`, `/alerts`, `/incidents`, `/runbooks`, `/settings`), Design System primitives, Recharts `MetricChart`, `AppShell`, ESLint, Vitest (5/5), `tsc --noEmit`, `next build` passing. |
| **Phase 08: Sample App & Verification** | **DONE** | Multi-service `sample-app`, `docker-compose.yml` sample profile, `infrastructure/scripts/` PG/CH backup & restore, `docs/OPERATIONS.md`, E2E workflow test (`33/33` pytest passing), Vitest (`5/5`), ESLint (`0` errors), Playwright E2E specs (`2` tests listed). |
| **Phase 09: Production Readiness & Security Hardening** | **DONE (Code & Unit/Integration Verified; Live Infra Blocked on Host)** | Real ClickHouse `JSONEachRow` writes & parameterized SQL queries (no silent fallback in production), `/readyz` real PG/CH/Redis probes (`503` in prod), ingestion payload limit (`413`), CSRF origin checks (`403`), sliding-window rate limiting (`429`), Redis RESP2 distributed worker locking (`tracelens:lock:alert_rule:{id}`), `39/39` pytest passing, frontend `typecheck`/`vitest`/`lint`/`next build` passing. Live Docker/PG/CH/Redis & Chromium E2E blocked on host without daemons/browsers. |
| **Phase 10: Native OTLP & Production Deployment Readiness** | **PARTIAL (Code, OTLP, Compose/Dockerfile & Deployment Docs Complete; Live Infra & AI Provider Verification BLOCKED on Host)** | Native OTLP JSON normalization (`backend/app/services/otlp.py`), gzip & `/v1/{traces,metrics,logs}` ingestion, Collector `otlphttp/gateway` + `health_check:13133`, OTel SDK `sample-app`, `backend/Dockerfile` (`alembic.ini` + `migrations/`), `docker-compose.yml` localhost port binding & env propagation, `docs/PRODUCTION_DEPLOYMENT.md`, `42/42` pytest passing, frontend `typecheck`/`vitest`/`lint`/`next build` passing. Live Docker/PG/CH/Redis, real AI provider, backup/restore drills, and Playwright Chromium E2E are BLOCKED on this host due to absent Docker/DB daemons, Chromium binaries, and AI API credentials. |
| **Phase 11: Docker-Free Native Runtime & CLI** | **DONE (Native CLI & Tests Verified; Live External Services Blocked on Host)** | Added `pnpm-workspace.yaml`, `scripts/env.js` (`.env` loader, production validator, secret redactor), `scripts/tracelens.js` (`pnpm tracelens dev|start|stop|status|doctor|migrate|worker|backup|restore`), `scripts/tracelens.test.js` (`6/6` passing), `42/42` backend pytest passing, frontend `typecheck`/`vitest`/`lint`/`next build` passing. Live PostgreSQL/ClickHouse/Redis daemons remain absent on this host (reported accurately by `pnpm tracelens doctor`). |
| **Phase 12: Windows-Native Provisioning & Live Verification** | **PARTIAL (Provisioning CLI, Readiness Tests & Windows Guide Complete; Live Daemons Blocked on Host)** | Added `scripts/infra.js` (`setup`, `infra install|start|stop|status`, binary/external-host discovery, stale PID cleanup), `backend/tests/test_phase12_readiness.py`, `docs/WINDOWS_NATIVE_SETUP.md`, expanded `scripts/tracelens.test.js` (`8/8` passing). Live PostgreSQL, ClickHouse, Redis, OTel Collector, AI provider, backup/restore, and Playwright Chromium E2E remain **BLOCKED** on this host due to absent local daemons, Chromium, and AI API keys. |
| **Phase 13: Native Provisioning & Full-System Integration** | **PARTIAL (Safe `initdb`/`pg_ctl` & WSL2 ClickHouse Orchestration Complete; Live Host Daemons Blocked)** | Added safe `.tracelens/pgdata` `initdb` + `pg_ctl` lifecycle management and WSL2 `clickhouse-server` detection/start in `scripts/infra.js`, expanded `scripts/tracelens.test.js` (`9/9` passing), `44/44` backend pytest passing, frontend `typecheck`/`vitest`/`lint`/`next build` passing. Live PostgreSQL/ClickHouse/Redis/Collector/AI/Playwright verification remains **BLOCKED** on this host without installed daemons/WSL distro/Chromium/AI keys. |
| **Phase 14: Final Integration, Security Audit & Release** | **COMPLETE WITH EXTERNAL BLOCKERS (Final Phase)** | Removed all Dockerfiles and `docker-compose.yml`; added `doctor --json` (`PASS`/`FAIL`/`WARNING`/`NOT CONFIGURED`/`BLOCKED`) and `restart`/`infra restart`; verified AI provider factory & no-key-leakage tests (`45/45` pytest, `9/9` CLI tests, frontend `typecheck`/`vitest`/`lint`/`build`); published `docs/SECURITY_AUDIT.md` and `docs/FINAL_RELEASE_REPORT.md`. Live PG/CH/Redis/Collector/AI/Playwright/Backup drills remain **BLOCKED** on host without external services/credentials. |

---

## 14. Project Release Status (Final)

**Phase 14 is the final development phase.** No Phase 15 exists. On a target host with PostgreSQL 16, ClickHouse 24, Redis 7, and optional OpenTelemetry Collector / AI credentials provisioned, run `pnpm tracelens doctor --json`, `pnpm tracelens migrate upgrade`, `pnpm tracelens migrate clickhouse`, and `pnpm tracelens start`.
