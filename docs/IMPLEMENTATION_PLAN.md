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

### Phase 05 — Alert Evaluation Engine & Incident Management
- **Objective:** Implement the background worker evaluating alert rules deterministically, maintaining alert fingerprints, and driving the incident lifecycle with an append-only timeline.
- **Prerequisites:** Phase 04 completed.
- **Key Tasks:**
  1. Implement PostgreSQL models for `alert_rules`, `incidents`, `incident_events`, and `runbooks`.
  2. Implement Alert CRUD API (`/workspaces/{workspace_id}/alerts`) with condition validation and scope previews.
  3. Implement background worker evaluation loop (scheduled via Redis/Arq) running deterministic queries against ClickHouse.
  4. Implement alert fingerprinting to prevent duplicate incident creation for active alert states.
  5. Implement Incident Lifecycle API (`/workspaces/{workspace_id}/incidents`, `/incidents/{id}/events`) supporting status transitions (`open`, `investigating`, `mitigated`, `resolved`), severity adjustments, and resolution notes.
  6. Implement Runbook CRUD API with markdown storage and service/alert associations.
- **Verification Gates:**
  - Worker runs alert evaluation on schedule without memory leaks or race conditions.
  - Breach of configured threshold creates an incident with valid event logs.
  - Subsequent breaches within the same alert fingerprint update existing incidents rather than creating duplicates.
  - Manual and automated incident timeline events record complete audit metadata.

---

### Phase 06 — Evidence-Grounded AI Investigation Pipeline
- **Objective:** Implement the user-initiated AI investigation engine that compiles bounded evidence bundles, redacts sensitive secrets, invokes the cloud LLM, validates structured output, and enforces citation integrity.
- **Prerequisites:** Phase 05 completed.
- **Key Tasks:**
  1. Implement PostgreSQL model for `ai_investigations` storing provider, model, prompt version, evidence manifest, and structured results.
  2. Implement Evidence Bundle Builder: gathers incident events, related logs, spans, metric snapshots, and runbooks, assigning stable `evidence_id`s (e.g. `LOG-001`, `SPAN-042`).
  3. Implement Multi-Stage Redaction Engine: redacts API keys, bearer tokens, passwords, authorization headers, and custom user-defined regexes.
  4. Implement Provider-Abstracted Adapter interface (`BaseLLMProvider`) supporting Anthropic, OpenAI, and a local MockProvider for tests.
  5. Implement Strict Schema Validation: enforces JSON output structure (Summary, Verified Observations, Hypotheses, Citations, Checks, Limitations).
  6. Implement Citation Verifier: ensures all cited `evidence_id`s exist in the submitted manifest; flags ungrounded references.
  7. Implement Investigation API endpoints (`POST /incidents/{incident_id}/investigations`, `GET /investigations/{id}`).
- **Verification Gates:**
  - System operates normally with AI disabled (feature flag / no API key configured).
  - Redaction engine strips secrets from logs before dispatching to provider.
  - Citation validator rejects or flags hallucinated evidence IDs.
  - Unit and integration tests verify investigation generation with mock provider.

---

### Phase 07 — Next.js Web Application & Design System
- **Objective:** Build the developer-first, dark-themed user interface implementing all screens, shared components, and honest state handlers per `ui.md` and `design.md`.
- **Prerequisites:** Phase 02 through Phase 06 completed.
- **Key Tasks:**
  1. Configure Tailwind CSS tokens matching `design.md` semantic color palette and typography.
  2. Implement core application shell: Collapsible Sidebar, Header, Breadcrumbs, Time-Range Selector, and User Menu.
  3. Implement shared components: Severity Badges, Status Badges, Data Tables, Metric Cards, Time-Series Charts (Recharts), and Modal/Drawer containers.
  4. Implement Authentication and Guided First-Run Onboarding flows (Workspace -> Project -> Service -> Key -> Telemetry check).
  5. Implement Workspace Overview and Services List / Detail views with tabbed navigation.
  6. Implement Logs Explorer with filter bar, streaming cursor pagination, and log detail drawer.
  7. Implement Trace Explorer with hierarchical span waterfall chart and log correlation links.
  8. Implement Alert Rules configuration and Incident Management views with timeline feeds.
  9. Implement AI Investigation Panel: interactive evidence chips linking to telemetry, visual separation of verified observations vs hypotheses, and advisory disclaimers.
  10. Implement Runbook editor (Markdown) and Settings management panels.
  11. Implement complete loading, empty, stale, error, and permission-restricted UI states.
- **Verification Gates:**
  - Complete UI test suite (Vitest + React Testing Library) passes.
  - WCAG contrast ratios and keyboard navigation validated across all views.
  - Responsive layout verified on desktop, tablet, and mobile widths.
  - End-to-end user navigation flows operate without console errors.

---

### Phase 08 — Sample Application, End-to-End Verification & Operational Hardening
- **Objective:** Provide a synthetic telemetry generator, validate complete end-to-end workflows in Docker Compose, execute security audits, and provide operational documentation.
- **Prerequisites:** Phase 07 completed.
- **Key Tasks:**
  1. Build `sample-app`: lightweight multi-service Python/Node application instrumented with OpenTelemetry SDK that simulates normal traffic, high latency, and intermittent HTTP 500 error spikes.
  2. Complete `docker-compose.yml` orchestrating `web`, `api`, `worker`, `postgres`, `clickhouse`, `redis`, and `otel-collector`.
  3. Implement automated end-to-end smoke test script validating:
     Deploy -> Register -> Onboard -> Ingest -> Query -> Alert Fire -> Incident Created -> AI Investigate -> Resolve.
  4. Create database backup and restore scripts (`infrastructure/scripts/backup.sh`, `restore.sh`).
  5. Create comprehensive operator documentation (`docs/OPERATIONS.md`, `README.md`) detailing installation, configuration, troubleshooting, and retention tuning.
- **Verification Gates:**
  - One-command deployment boots with all health checks passing.
  - Sample application telemetry arrives in ClickHouse and renders in the Web UI.
  - End-to-end smoke test passes automatically.
  - Backup and restore procedures verified against live containers.
  - Security verification confirms zero exposed secrets and strict tenant isolation.

---

## 4. Implementation Tracking & Stage Gate Protocol

To maintain production engineering rigor, implementation proceeds sequentially:
- A phase cannot be marked complete without executing its verification gates.
- Pre-existing failures or blocker issues must be documented and remediated before advancing.
- Changes to specification documents or architectural boundaries require explicit project owner sign-off.
