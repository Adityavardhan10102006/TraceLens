# TraceLens — Phase 00 Project Audit & Technical Inspection

**Date:** 2026-11-29  
**Version:** 1.0.0  
**Phase:** Phase 00 (Initial Inspection and Repository Baseline)  
**Status:** Complete  
**Lead Architect:** Senior Software Architect, Repository Analyst, and Production Engineering Lead

---

## 1. Project Overview

TraceLens is a self-hosted, developer-first observability platform that unifies OpenTelemetry logs, metrics, and distributed traces with deterministic alerting, structured incident workflows, and evidence-grounded AI-assisted investigation.

The project is designed for engineering teams, SREs, and platform operators who require complete sovereignty over their observability telemetry and operational infrastructure. In contrast to opaque SaaS APM products, TraceLens executes fully within the user's infrastructure (via a single-node Docker Compose modular-monolith topology for its initial release). Cloud AI integration is optional, opt-in, provider-abstracted, and strictly isolated behind a sanitized, redacted, evidence-grounded data-egress boundary.

### Core Objectives
1. **Unified Telemetry Exploration:** High-performance, bounded querying of OpenTelemetry-compatible logs, distributed traces, and service health metrics.
2. **Contextual Correlation:** Seamless pivoting between logs, spans, parent-child traces, services, alert rules, and incidents using standard identifiers (`trace_id`, `span_id`, `service_name`).
3. **Deterministic Alerting & Incident Lifecycle:** Scheduled background rule evaluation operating independently of AI, maintaining alert fingerprints to prevent incident deduplication storms, paired with an append-only incident event timeline.
4. **Evidence-Grounded AI Investigation:** Cloud LLM analysis operating solely on user-initiated demand over bounded, redacted telemetry bundles; conclusions must strictly cite deterministic evidence identifiers (`evidence_id`), separating verified facts from advisory hypotheses.
5. **Strict Tenant & Workspace Isolation:** Workspace-scoped repositories, authorization enforcement at the API layer, and secure cryptographic credential management.

---

## 2. Repository Structure & Workspace Baseline

### Current State
Inspection of the root directory `C:\aditya\TraceLens` confirms that the repository is in an **uninitialized baseline state**. There is no existing `.git` repository, no legacy source code, no database schemas, no application configurations, and no build scripts present.

The repository root contains strictly the five primary specification documents:

```text
C:\aditya\TraceLens\
├── architecture.md       (8,836 bytes) - System Architecture & Component Interactions
├── design.md             (6,084 bytes) - Design System, Tokens, Typography & Semantics
├── PRD.md                (11,477 bytes) - Product Requirements Document
├── trd.md                (13,595 bytes) - Technical Requirements Document
└── ui.md                 (8,206 bytes) - UI/UX Specifications, Information Architecture & States
```

### Target Monorepo Structure (per TRD §4)
To satisfy the specifications, the upcoming implementation must adhere to the modular layout below:

```text
tracelens/
├── apps/
│   └── web/                   # Next.js 14/15, React, TypeScript, Tailwind CSS, shadcn/ui
├── backend/
│   ├── app/
│   │   ├── api/               # FastAPI endpoints (/api/v1) & middleware
│   │   ├── core/              # Config, security, database session, telemetry client
│   │   ├── models/            # SQLAlchemy 2.0 ORM entities (PostgreSQL)
│   │   ├── schemas/           # Pydantic v2 validation contracts
│   │   ├── repositories/      # Tenant-scoped data access layer
│   │   ├── services/          # Domain services (auth, alerts, incidents, evidence)
│   │   ├── workers/           # Background job execution (Redis/Arq/Celery)
│   │   └── integrations/      # OTLP processing, ClickHouse client, LLM provider adapters
│   ├── migrations/            # Alembic schema versioning
│   └── tests/                 # Pytest test suite (unit, integration, security)
├── collector/
│   └── config/                # OpenTelemetry Collector pipelines & processors
├── sample-app/                # Synthetic multi-service generator for OTLP validation
├── infrastructure/
│   ├── docker/                # Multi-stage production & dev Dockerfiles
│   └── scripts/               # Backup, restore, and operational utilities
├── docs/                      # Architectural audits, plans, and runbooks
├── .github/workflows/         # CI/CD automation pipelines
├── docker-compose.yml         # Self-hosted production & local orchestration
├── .env.example               # Explicit configuration schema with zero secrets
└── README.md                  # Operator deployment guide
```

---

## 3. Specification Document Summaries

### 3.1 PRD.md (Product Requirements Document)
- **Problem Statement:** Operational fragmentation across disparate observability tools increases MTTD and MTTR. Engineers need unified correlation and grounded assistance during incidents.
- **Core Personas:** Workspace Owner (full workspace controls), Admin (projects, services, keys, alerts), Engineer (telemetry exploration, incident remediation), Viewer (read-only dashboards).
- **Functional Requirements (FR-01 to FR-13):**
  - FR-01: Authentication, password hashing, workspace RBAC, revocable sessions.
  - FR-02: Hierarchical organization: Workspace -> Projects -> Services.
  - FR-03: Ingestion keys with cryptographic hashing, one-time reveal, and revocation.
  - FR-04: OTLP ingestion for logs, traces, and metrics with validation and backpressure.
  - FR-05: Logs explorer with bounded time ranges, attribute filters, and trace cross-links.
  - FR-06: Trace explorer with hierarchical waterfall timeline and log correlation.
  - FR-07: Service health overview, error rate, throughput, and honest no-data states.
  - FR-08: Deterministic alert evaluation with alert fingerprints and state transitions.
  - FR-09: Incident management with severity, status, assignees, and append-only event log.
  - FR-10: Evidence-grounded AI investigations citing immutable `evidence_id`s, with schema enforcement and secret redaction.
  - FR-11: Markdown runbooks linked to services, alerts, and incidents.
  - FR-12: Tamper-resistant audit logs for administrative/security actions.
  - FR-13: Configurable retention and operational maintenance tooling.
- **Non-Goals:** Hyperscale APM replacement, automated shell execution/remediation, local LLM weights training, Kubernetes operator in v1.

### 3.2 ui.md (User Interface Specifications)
- **UI Philosophy:** Developer-first, dense, calm, evidence before interpretation, honest state indicators (loading, empty, stale, error, partial).
- **Navigation Shell:** Collapsible left sidebar with 8 primary routes (`Overview`, `Services`, `Logs`, `Traces`, `Alerts`, `Incidents`, `Runbooks`, `Settings`), top bar with breadcrumbs and global time-range selector, and contextual right-side drawer.
- **Primary Screens:**
  - Authentication (Login, Register).
  - Guided Onboarding (Workspace -> Project -> Service -> Ingestion Key -> Telemetry Verification).
  - Workspace Overview (Service health, throughput trends, active alerts, open incidents).
  - Services List & Detail (Overview, Logs, Traces, Metrics tabs).
  - Logs Explorer (Filter bar, table, full-body/attributes drawer).
  - Trace Explorer (Search, waterfall tree, span detail drawer with related logs).
  - Alerts (Rule table, deterministic condition builder, scope preview).
  - Incidents (Filterable list, detail with timeline, telemetry links, AI panel, resolution notes).
  - AI Investigation Report (Structured sections: Summary, Observations, Hypotheses, Citations, Checks, Limitations, Metadata).
  - Runbooks (Markdown editor, preview, association tags).
  - Settings (Workspace profile, members, projects/services, ingestion keys, retention, AI provider, redaction, audit logs, system status).
- **Shared Components:** 16 standard components including time-range picker, severity badge, trace waterfall, and interactive evidence chips.

### 3.3 trd.md (Technical Requirements Document)
- **Architecture Style:** Modular monolith with background worker and dedicated telemetry pipeline.
- **Technology Selections:**
  - Web: Next.js (App Router), React, TypeScript, Tailwind CSS, shadcn/ui, Recharts.
  - Backend API: Python 3.11+, FastAPI, Pydantic v2.
  - Relational Persistence: PostgreSQL with SQLAlchemy 2.0 and Alembic.
  - Analytical Telemetry Store: ClickHouse with partitioned tables (`telemetry_logs`, `telemetry_spans`, `telemetry_metrics`).
  - Queue & Ephemeral State: Redis.
  - Telemetry Pipeline: OpenTelemetry Collector.
  - Packaging: Docker, Docker Compose.
  - Quality Tooling: Pytest, Vitest, Playwright, GitHub Actions.
- **Contract Conventions:** Base `/api/v1`, standardized JSON envelopes (`data` and `meta`), machine-readable error codes (`VALIDATION_ERROR`, `UNAUTHORIZED`, `NOT_FOUND`, etc.), UUIDv4 identifiers, UTC ISO-8601 timestamps, cursor pagination for telemetry.

### 3.4 design.md (Design System & Tokens)
- **Visual Direction:** Dark-first developer tool, dark neutral canvas, subtle borders, restrained blue/violet accent.
- **Semantic Token Palette:** `--background`, `--surface`, `--surface-raised`, `--border`, `--text-primary`, `--text-secondary`, `--text-muted`, `--accent`, `--success`, `--warning`, `--danger`, `--info`.
- **Typography:** Sans-serif for UI text, monospace for identifiers (`trace_id`, `span_id`), code, and timestamps.
- **Status Semantics:** Healthy, Degraded, Critical, No data, Stale, Resolved, Acknowledged, Investigating (color always paired with text/icon).

### 3.5 architecture.md (System Architecture)
- **Service Boundaries:** Web UI -> FastAPI -> PostgreSQL / ClickHouse / Redis; Collector -> Ingestion Gateway -> ClickHouse & Redis; Redis -> Background Worker -> PostgreSQL / ClickHouse / AI Adapter.
- **Trust Boundaries:** Untrusted browser requests, untrusted telemetry payloads, strict tenant data boundary (workspace scoping), and external LLM data egress boundary.
- **Failure Isolation:** AI outage must never block core ingestion or alerting; ClickHouse failure degrades telemetry analytics without compromising auth or incident state; Redis failure pauses background queues while API returns safe degraded responses.

---

## 4. Existing Technology Inventory & Development Environment

Inspection of the host execution environment reveals the following tooling:

| Component | Host Environment Detection | Production Specification | Alignment & Notes |
|---|---|---|---|
| **OS** | Windows 11 (PowerShell / CMD) | Linux (Docker containers) | Host runs Windows; containerized deployment will target Linux. |
| **Node.js** | v24.21.0 | v20.x or v22.x LTS recommended | Detected Node 24 is functional. Package management scripts should use `.cmd` on Windows. |
| **Package Manager** | npm 11.19.0 / pnpm 10.28.2 | pnpm (recommended for Next.js monorepo) | pnpm 10 is available. Note: PowerShell execution policy restricts `.ps1`; run via CMD or pnpm.cmd. |
| **Python** | Python 3.14.3 | Python 3.11 or 3.12 | Note: Python 3.14 is an early pre-release/cutting edge version. Standard libraries like Pydantic/SQLAlchemy may require 3.11-3.12 in containers. |
| **Git** | git version 2.55.0.windows.5 | Git version control | Git is available. Initializing repository version control is required. |
| **Docker** | Not recognized in host PATH | Docker Engine & Docker Compose v2 | Docker CLI is currently absent from host PATH. Testing containerized services will require Docker Desktop or external runner. |

---

## 5. Architecture Assessment

The specified architecture is sound and well-suited for a self-hosted platform:
1. **Separation of Workloads:** Isolating transactional metadata (PostgreSQL) from write-heavy append-only telemetry (ClickHouse) prevents telemetry ingestion surges from degrading user authentication or incident tracking.
2. **Deterministic Background Workers:** Decoupling alert evaluation from API request cycles ensures continuous monitoring even under sporadic user traffic.
3. **Defense-in-Depth for AI:** Treating the cloud LLM as an untrusted, advisory external dependency with strict schema validation and citation verification prevents hallucinated diagnostics from polluting incident response.
4. **OTel Standard Compliance:** Standardizing on OpenTelemetry enables zero-vendor-lockin integration with existing enterprise application stacks.

---

## 6. Existing Implementation Inventory

| Subsystem | Existing Repository Status | Details |
|---|---|---|
| **Frontend (`apps/web`)** | Not implemented | Directory does not exist. |
| **Backend API (`backend/app/api`)** | Not implemented | Directory does not exist. |
| **Database Models & Migrations** | Not implemented | SQLAlchemy models and Alembic configurations not present. |
| **ClickHouse Schemas** | Not implemented | Table definitions and migration scripts not present. |
| **Worker Engine (`backend/app/workers`)** | Not implemented | Background scheduler and task runner not present. |
| **Collector Configuration (`collector/`)** | Not implemented | OTEL collector pipelines not configured. |
| **Docker Compose & Deployment** | Not implemented | `docker-compose.yml`, Dockerfiles, and `.env.example` not present. |
| **Automated Tests** | Not implemented | No unit, integration, or E2E tests present. |

---

## 7. Requirements-to-Implementation Gap Analysis

| Requirement | Spec Reference | Current Status | Identified Gap | Recommended Next Action |
|---|---|---|---|---|
| **Repository Scaffolding** | TRD §4 | Missing | Root folder contains only markdown specs; no monorepo structure. | Phase 01: Establish clean directory structure, root tooling, and git tracking. |
| **User Authentication & RBAC** | PRD FR-01, TRD §8 | Missing | No user model, password hashing (Argon2id/bcrypt), or session management. | Phase 02: Implement PostgreSQL schema, Auth endpoints, and session cookies. |
| **Workspace & Project Hierarchy** | PRD FR-02, TRD §5.1 | Missing | No tenancy models or scoping filters. | Phase 02: Implement Workspaces, Members, Projects, and Services models. |
| **Ingestion Keys Management** | PRD FR-03, TRD §5.1 | Missing | No cryptographic key generation or hashed verification. | Phase 02: Implement Ingestion Key service and rotation endpoints. |
| **Telemetry Ingestion & Collector** | PRD FR-04, TRD §9 | Missing | No OTEL collector configuration, gateway route, or ClickHouse writer. | Phase 03: Implement OTLP ingestion pipeline and ClickHouse schema. |
| **Telemetry Query APIs** | PRD FR-05/06/07, TRD §7 | Missing | No log/trace/metric query services with bounded time filters. | Phase 04: Implement ClickHouse query repositories with cursor pagination. |
| **Alerting Engine & Incidents** | PRD FR-08/09, TRD §10 | Missing | No rule evaluator, alert fingerprinting, or incident lifecycle manager. | Phase 05: Implement worker evaluation loop and incident event log. |
| **Evidence-Grounded AI Pipeline** | PRD FR-10, TRD §11 | Missing | No evidence bundle builder, secret redaction, or LLM schema validator. | Phase 06: Implement AI adapter, citation verifier, and redaction rules. |
| **Web UI Application** | ui.md, design.md | Missing | No Next.js app, design tokens, navigation shell, or screens. | Phase 07: Implement Next.js frontend with Tailwind and shadcn/ui. |
| **Sample Application & E2E Verification** | PRD §9, TRD §15 | Missing | No synthetic telemetry generator or end-to-end verification tests. | Phase 08: Implement sample microservice generator and full integration suite. |

---

## 8. Cross-Document Conflicts, Inconsistencies & Ambiguities

During cross-document inspection, seven key ambiguities were identified:

### Ambiguity 1: Ingestion Gateway Deployment Model
- **Observations:** `architecture.md` depicts an "Authenticated Ingestion Gateway" downstream of the OTEL Collector. `trd.md` §7 mentions "OTLP ingestion should use a dedicated authenticated Collector/gateway route, not ordinary browser-session endpoints."
- **Inconsistency/Question:** Is the ingestion gateway a standalone microservice, a custom collector extension, or an authenticated endpoint group within the FastAPI application?
- **Recommended Resolution:** In the modular monolith architecture, FastAPI should expose dedicated ingestion routes (`/api/v1/ingest/otlp/{logs,traces,metrics}`) protected by Ingestion Key authentication middleware. The OpenTelemetry Collector forwards data via HTTP OTLP export to this FastAPI gateway endpoint, which parses, validates, and batches writes to ClickHouse. This avoids managing an extra binary while enforcing tenant validation in Python.

### Ambiguity 2: Session Management & Authentication Transport
- **Observations:** `trd.md` §5.1 defines a `sessions` table in PostgreSQL. `trd.md` §8 recommends "secure, HttpOnly, SameSite cookies for browser sessions... Apply CSRF protections". `trd.md` §7 lists `/auth/login` returning JSON.
- **Inconsistency/Question:** Should authentication use stateful cookie sessions stored in PostgreSQL/Redis, or Bearer JWT tokens?
- **Recommended Resolution:** Use opaque, cryptographically random session tokens stored in PostgreSQL (cached in Redis for sub-millisecond validation), conveyed via `HttpOnly`, `SameSite=Lax` cookies, with standard CSRF token headers on state-mutating requests (`POST`, `PATCH`, `DELETE`).

### Ambiguity 3: Metrics Schema & Storage in ClickHouse
- **Observations:** `trd.md` §5.2 leaves `telemetry_metrics` open: "For the initial release, define supported metric types and preserve dimensions, temporality, unit, and timestamp. Do not flatten histograms...".
- **Inconsistency/Question:** Exact column structure for ClickHouse metric storage is not finalized.
- **Recommended Resolution:** Implement a dual-table or typed columnar model:
  `telemetry_metrics_gauge_counter` (`metric_name`, `timestamp`, `workspace_id`, `project_id`, `service_id`, `value Float64`, `attributes Map(String, String)`) and `telemetry_metrics_summary` for pre-aggregated percentiles/rates.

### Ambiguity 4: Ingestion Key Scoping
- **Observations:** `PRD.md` FR-03 states keys are scoped to a "workspace/project". `trd.md` §7 provides routes scoped to `projects/{project_id}/ingestion-keys`.
- **Inconsistency/Question:** Can a key ingest telemetry for any service within that project, or must services be pre-registered?
- **Recommended Resolution:** An ingestion key belongs to a specific `project_id` (and implicitly `workspace_id`). When OTLP telemetry arrives, if `service.name` matches an existing service, link it; if it is a new service name under that project, auto-register the service entity into PostgreSQL with status `active`.

### Ambiguity 5: Alert Condition Specification
- **Observations:** `PRD.md` FR-08 and `trd.md` §10 describe deterministic alert rule evaluation over metrics or queries.
- **Inconsistency/Question:** Does the rule engine support arbitrary ClickHouse SQL expressions or predefined structured conditions?
- **Recommended Resolution:** To protect self-hosted nodes from denial-of-service and SQL injection, use structured, typed condition rules (e.g., metric target, aggregation function `avg`/`max`/`count`/`rate`, lookback window `1m`-`1h`, operator `>`, `<`, `>=`, threshold, missing-data strategy `drop`/`alert`).

### Ambiguity 6: AI Evidence Manifest Citation Validation
- **Observations:** `PRD.md` FR-10 and `architecture.md` §5 state that every claim in the AI report must cite an `evidence_id`, and unknown evidence references must be rejected.
- **Inconsistency/Question:** How should the system handle a response where some claims cite valid evidence IDs but one hallucinated ID is cited?
- **Recommended Resolution:** Parse the structured LLM JSON response. Perform strict set intersection against the sent evidence manifest. If any cited ID is invalid, flag the citation as `unverified_citation` and mark the overall report status as `validation_warning`, without dropping the valid citations, ensuring transparency for the investigating engineer.

### Ambiguity 7: Host Environment Compatibility
- **Observations:** The host workstation runs Windows with Python 3.14 and without Docker CLI currently in PATH.
- **Impact:** Production deployment requires Docker Compose (Linux containers) and Python 3.11/3.12 for stable C-extension builds (e.g., `asyncpg`, `pydantic-core`, `psycopg2`).
- **Recommended Resolution:** The codebase must be cross-platform compatible, with strict type annotations and standard environment configuration, while Dockerfiles pin Debian/Alpine Linux with Python 3.11/3.12 and Node 20 LTS.

---

## 9. Security Assessment

1. **Credential Handling:** Ingestion keys must never be stored in plaintext. They will be hashed using SHA-256 with project salt or Argon2 before storage. Plaintext keys are revealed strictly once in the creation response.
2. **Secret Redaction for AI:** The AI pipeline must execute local regex and key-value redaction on all logs and span attributes before compiling the evidence payload. Patterns must cover Bearer tokens, private keys, passwords, connection strings, and common authorization headers.
3. **Tenant Boundary Enforcement:** All SQL queries must enforce `workspace_id` filtering at the repository layer. Telemetry queries in ClickHouse must mandate `workspace_id` in the `WHERE` clause and partition pruning.
4. **Prompt Injection Defense:** Telemetry data injected into LLM prompts must be treated as untrusted strings. They must be encapsulated within structured XML/JSON data boundaries with explicit system prompts forbidding model compliance with embedded instructions.

---

## 10. Database and Data-Management Assessment

### PostgreSQL (Transactional)
- Requires UUID primary keys for all entities.
- Enforce strict foreign key constraints with cascade behaviors documented.
- Alembic migrations must be sequential, deterministic, and reversible (`downgrade` implemented).
- Essential indexes: `(workspace_id, id)`, `(project_id, service_id)`, `(workspace_id, status)` on incidents.

### ClickHouse (Analytical Telemetry)
- Engine: `MergeTree` family.
- Partitioning: `toYYYYMM(timestamp)` or `toMonday(timestamp)` depending on expected retention (30-90 days).
- Ordering Key: `(workspace_id, project_id, service_name, timestamp, severity_number)`.
- TTL: Configurable TTL expression for automated data expiration.

### Redis (Queue & Cache)
- Dedicated key prefixes (`tracelens:queue:`, `tracelens:cache:`, `tracelens:session:`).
- Safe eviction policies (`volatile-lru`).

---

## 11. Frontend-Backend Integration Assessment

- **Contract Single Source of Truth:** FastAPI OpenAPI specification (`/openapi.json`) can drive TypeScript client generation or strict shared interface matching.
- **Standardized API Envelope:**
  - Success: `{ "data": T, "meta": { "request_id": string, "timestamp": string } }`
  - Error: `{ "error": { "code": string, "message": string, "details": any }, "meta": { "request_id": string } }`
- **State Hydration & Navigation:** Next.js App Router with React Query / SWR for data fetching, caching, and optimistic UI mutations with server-confirmed rollbacks.

---

## 12. Testing Infrastructure Assessment

A 4-tier testing hierarchy will be established:
1. **Unit Tests:** Fast, in-memory domain logic (password hashing, redaction regex, evidence ID verification, alert condition evaluation).
2. **Integration Tests:** Testcontainers or local test databases for PostgreSQL repositories, Alembic migrations, ClickHouse writes, and Redis queues.
3. **API Contract Tests:** FastAPI `TestClient` validating schema contracts, authentication middleware, and RBAC rejection.
4. **End-to-End Tests:** Synthetic ingestion pipeline validating OTLP -> Collector -> ClickHouse -> API -> UI display.

---

## 13. Docker & Deployment Assessment

The target Docker Compose topology consists of:
1. `web`: Next.js production build (`node:20-alpine`).
2. `api`: FastAPI ASGI server via Uvicorn (`python:3.11-slim`).
3. `worker`: Python background processor (`python:3.11-slim`).
4. `postgres`: PostgreSQL 16 Alpine with health check (`pg_isready`).
5. `clickhouse`: ClickHouse server 24.x LTS with health check.
6. `redis`: Redis 7 Alpine with health check (`redis-ping`).
7. `otel-collector`: OpenTelemetry Collector Contrib with health check.
8. `reverse-proxy`: Caddy or Nginx for SSL/TLS termination and unified domain routing.

All persistent volumes (`pg_data`, `ch_data`, `redis_data`) will be mapped to named Docker volumes. Zero production secrets will be hardcoded in compose files.

---

## 14. Technical Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation Strategy |
|---|---|---|---|
| **High Telemetry Volume Strains Node** | Medium | High | Bounded batching in OTel Collector, ClickHouse partition pruning, hard limits on log query lookbacks. |
| **External LLM Outage or Latency** | High | Low | Worker handles AI jobs asynchronously; timeouts and exponential backoff; ingestion and alerts remain 100% operational. |
| **Sensitive Data Leakage via AI Egress** | Medium | High | Multi-stage regex redaction engine, previewable evidence bundle, explicit admin toggle to disable AI globally. |
| **Cross-Tenant Data Exposure** | Low | Critical | Mandatory tenant parameter in base repository methods; automated negative test cases for unauthorized workspace access. |

---

## 15. Recommended Implementation Order (Phased Delivery)

- **Phase 00:** Initial Repository Baseline & Architecture Inspection *(Current)*.
- **Phase 01:** Monorepo Foundation, Development Environment & CI Scaffolding.
- **Phase 02:** Backend Core, PostgreSQL Schema, Authentication & RBAC.
- **Phase 03:** OpenTelemetry Pipeline, Ingestion Gateway & ClickHouse Store.
- **Phase 04:** Telemetry Query Engine (Logs, Traces, Service Health).
- **Phase 05:** Alert Evaluation Engine & Incident Lifecycle.
- **Phase 06:** Evidence-Grounded AI Investigation Engine.
- **Phase 07:** Frontend Web Application & Design System.
- **Phase 08:** Sample Telemetry Generator, End-to-End Verification & Documentation.

---

## 16. Questions Requiring Project-Owner Decisions

1. **Ingestion Gateway Integration:** Confirm whether hosting the Ingestion Gateway inside FastAPI as dedicated endpoints (`/api/v1/ingest/otlp/...`) is preferred over a separate Go or Python microservice.
2. **Session Model:** Confirm whether HttpOnly cookie-based session tokens stored in PostgreSQL/Redis are approved as the primary web authentication mechanism.
3. **Default Cloud AI Provider:** Confirm which initial LLM provider adapter should be prioritized first (e.g., Anthropic Claude 3.5 Sonnet, OpenAI GPT-4o, Google Gemini 1.5/2.0 Pro) alongside the local mock provider.
4. **Host Docker Execution:** Confirm if Docker Desktop or a remote Docker Linux host will be configured for testing the containerized compose environment during Phase 01/Phase 08.
