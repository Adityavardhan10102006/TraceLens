# TraceLens — Technical Requirements Document

**Version:** 1.0  
**Architecture style:** Modular monolith with independently deployable background worker and telemetry infrastructure.

## 1. Technical objectives

- Provide a maintainable self-hosted observability platform.
- Use OpenTelemetry as the primary instrumentation and ingestion standard.
- Separate transactional application data from high-volume telemetry storage.
- Keep AI integration optional, provider-abstracted, and isolated from critical ingestion paths.
- Make local development and self-hosted deployment reproducible.

## 2. Proposed technology stack

| Layer | Technology | Responsibility |
|---|---|---|
| Web | Next.js, React, TypeScript | Application UI and routing |
| Styling | Tailwind CSS, shadcn/ui | Design system and components |
| Charts | Recharts or equivalent | Metrics visualization |
| API | Python, FastAPI, Pydantic | REST API and validation |
| ORM/migrations | SQLAlchemy, Alembic | Relational persistence |
| Transactional DB | PostgreSQL | Users, workspaces, projects, rules, incidents |
| Telemetry DB | ClickHouse | Logs, spans, and analytical telemetry queries |
| Queue/cache | Redis | Background jobs, short-lived cache, coordination |
| Telemetry pipeline | OpenTelemetry Collector | Receive, process, and export OTLP |
| Worker | Python worker process | Alert evaluation, retention, AI jobs |
| Packaging | Docker, Docker Compose | Local and self-hosted deployment |
| Testing | Pytest, Vitest, Playwright | Unit, integration, and browser testing |
| CI | GitHub Actions | Lint, type checks, tests, build |

Pin compatible versions in lockfiles and container images before release. Avoid floating `latest` tags in production examples.

## 3. System boundaries

### 3.1 Web application
Responsible for rendering UI, managing client-side state, and calling the API. It must not connect directly to PostgreSQL, ClickHouse, or Redis.

### 3.2 API
Responsible for authentication, authorization, workspace scoping, resource management, telemetry query endpoints, alert/incident operations, and AI job submission.

### 3.3 Telemetry Collector and ingestion gateway
The Collector receives OTLP data and forwards it through an authenticated, project-aware ingestion path. The Collector must not trust arbitrary client-supplied workspace IDs. Project identity must be established by a validated credential or trusted deployment configuration.

### 3.4 Worker
Runs asynchronous tasks:
- Alert evaluation.
- Incident state processing.
- AI investigation jobs.
- Retention and cleanup.
- Optional scheduled maintenance.

### 3.5 Storage
- PostgreSQL: transactional and relational application data.
- ClickHouse: append-heavy telemetry and analytical queries.
- Redis: queue coordination and ephemeral state; it is not the source of truth.

## 4. Repository layout

```text
tracelens/
├── apps/
│   └── web/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── repositories/
│   │   ├── services/
│   │   ├── workers/
│   │   └── integrations/
│   ├── migrations/
│   └── tests/
├── collector/
│   └── config/
├── sample-app/
├── infrastructure/
│   ├── docker/
│   └── scripts/
├── docs/
├── .github/workflows/
├── docker-compose.yml
├── .env.example
└── README.md
```

## 5. Data architecture

### 5.1 PostgreSQL entities

- `users`: identity and password hash.
- `sessions`: session identifiers, expiry, revocation metadata.
- `workspaces`: tenant boundary.
- `workspace_members`: user membership and role.
- `projects`: workspace-owned project.
- `services`: project-owned service metadata.
- `ingestion_keys`: key hash, scope, status, created/rotated/revoked timestamps.
- `alert_rules`: rule definition, query/metric, threshold, window, severity, enabled state.
- `incidents`: status, severity, title, scope, assignee, resolution data.
- `incident_events`: append-only timeline events.
- `ai_investigations`: provider/model, status, evidence manifest, structured result, usage and failure metadata.
- `runbooks`: content and associations.
- `audit_logs`: security- and administration-relevant actions.

Use UUID primary keys unless a documented reason requires otherwise. Store timestamps in UTC. Add `workspace_id` to tenant-owned records where appropriate and enforce it in repository queries.

### 5.2 ClickHouse telemetry tables

#### `telemetry_logs`
Suggested fields:
- `timestamp DateTime64`
- `ingested_at DateTime64`
- `workspace_id UUID`
- `project_id UUID`
- `service_id UUID`
- `service_name LowCardinality(String)`
- `severity_text LowCardinality(String)`
- `severity_number UInt8`
- `body String`
- `trace_id String`
- `span_id String`
- `attributes Map(String, String)`

Partition by an appropriate time unit and order by workspace/project/service/time fields based on measured query patterns. Apply retention policies.

#### `telemetry_spans`
Suggested fields:
- `timestamp DateTime64`
- `ingested_at DateTime64`
- `workspace_id UUID`
- `project_id UUID`
- `service_id UUID`
- `trace_id String`
- `span_id String`
- `parent_span_id String`
- `span_name String`
- `duration_ns UInt64`
- `status_code LowCardinality(String)`
- `attributes Map(String, String)`

#### `telemetry_metrics`
Metric storage requires a deliberate representation strategy. For the initial release, define supported metric types and preserve dimensions, temporality, unit, and timestamp. Do not flatten histograms or other structured metric types into misleading scalar values. Document any initial limitations.

## 6. API conventions

- Base path: `/api/v1`.
- JSON request/response bodies for application APIs.
- OpenAPI schema generated from FastAPI.
- UTC ISO-8601 timestamps.
- UUID identifiers.
- Consistent pagination using cursor or limit/offset; prefer cursor pagination for large telemetry results.
- Consistent error envelope with machine-readable code and safe human-readable message.
- Validate request sizes, filter complexity, and time windows.

Example success response:

```json
{
  "data": {},
  "meta": {
    "request_id": "request-identifier"
  }
}
```

Example error response:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "The request could not be validated."
  },
  "meta": {
    "request_id": "request-identifier"
  }
}
```

## 7. Initial API surface

### Authentication
- `POST /auth/register`
- `POST /auth/login`
- `POST /auth/logout`
- `GET /auth/me`

### Workspaces and membership
- `GET /workspaces`
- `POST /workspaces`
- `GET /workspaces/{workspace_id}`
- `POST /workspaces/{workspace_id}/members`
- `PATCH /workspaces/{workspace_id}/members/{member_id}`

### Projects and services
- `GET /workspaces/{workspace_id}/projects`
- `POST /workspaces/{workspace_id}/projects`
- `GET /projects/{project_id}/services`
- `POST /projects/{project_id}/services`

### Ingestion keys
- `POST /projects/{project_id}/ingestion-keys`
- `GET /projects/{project_id}/ingestion-keys`
- `POST /ingestion-keys/{key_id}/rotate`
- `DELETE /ingestion-keys/{key_id}`

### Telemetry queries
- `GET /projects/{project_id}/logs`
- `GET /projects/{project_id}/traces`
- `GET /projects/{project_id}/traces/{trace_id}`
- `GET /projects/{project_id}/metrics/query`

### Alerts and incidents
- `GET /workspaces/{workspace_id}/alerts`
- `POST /workspaces/{workspace_id}/alerts`
- `PATCH /alerts/{alert_id}`
- `GET /workspaces/{workspace_id}/incidents`
- `POST /workspaces/{workspace_id}/incidents`
- `GET /incidents/{incident_id}`
- `POST /incidents/{incident_id}/events`
- `PATCH /incidents/{incident_id}`

### AI investigations and runbooks
- `POST /incidents/{incident_id}/investigations`
- `GET /investigations/{investigation_id}`
- `GET /incidents/{incident_id}/investigations`
- CRUD endpoints for runbooks under workspace scope.

OTLP ingestion should use a dedicated authenticated Collector/gateway route, not ordinary browser-session endpoints.

## 8. Authentication and authorization

- Use secure password hashing such as Argon2id or bcrypt with appropriate parameters.
- Prefer secure, HttpOnly, SameSite cookies for browser sessions when using cookie-based auth.
- Apply CSRF protections where required by the chosen session design.
- Validate workspace membership and role on every tenant-scoped operation.
- Use least-privilege roles.
- Hash ingestion keys with a suitable one-way keyed or password-hashing approach; compare safely.
- Support key revocation and rotation.
- Never log raw credentials or provider secrets.

## 9. Telemetry ingestion and processing

1. SDK sends OTLP to the configured Collector endpoint.
2. Collector applies batching, memory limits, and safe processors.
3. An authenticated gateway validates the ingestion credential and resolves project identity.
4. Payloads are validated and normalized.
5. Telemetry is written to ClickHouse in batches.
6. Relevant alert evaluation work is queued or scheduled.
7. Ingestion returns an appropriate success or rejection response.

Requirements:
- Backpressure and payload limits.
- Batching and bounded retries.
- Idempotency strategy where feasible.
- Dead-letter or rejected-payload observability for failed processing.
- No dependency on the LLM provider.
- Explicit handling of partial success where the protocol supports it.

## 10. Alert evaluation

- Evaluate rules on a predictable schedule.
- Use deterministic query and threshold logic.
- Define missing-data behavior per rule.
- Maintain alert fingerprints to prevent duplicate active incidents.
- Record state transitions.
- Ensure worker retries do not create duplicate incidents.
- Test threshold boundaries, delayed data, missing data, and duplicate events.

## 11. AI investigation pipeline

1. User explicitly requests an investigation.
2. API authorizes the user and creates a queued investigation record.
3. Worker retrieves a bounded set of incident events, logs, spans, metrics, and relevant runbooks.
4. Redaction rules remove configured secrets and sensitive attributes.
5. Each item receives a stable evidence ID.
6. Provider adapter sends the prompt and evidence bundle to the configured cloud LLM.
7. Response is parsed into a strict schema.
8. Validate that all cited evidence IDs exist in the supplied manifest.
9. Store the report, provider/model, prompt version, evidence manifest, token usage, duration, and failure metadata.
10. UI renders observations, hypotheses, citations, and limitations separately.

AI safety requirements:
- No shell, database write, or infrastructure tools exposed to the model.
- No automatic remediation.
- No unbounded telemetry export.
- Admin-controlled provider configuration.
- AI can be disabled.
- Provider timeout, rate limit, and error handling.
- Treat telemetry content as untrusted input; defend against prompt injection embedded in log messages.

## 12. Background jobs

Use a durable queue pattern appropriate to the selected worker implementation. Jobs should have:
- Unique job IDs.
- Retry policy with backoff.
- Maximum attempt count.
- Idempotency key where applicable.
- Status and failure metadata.
- Structured logs and correlation IDs.

## 13. Security requirements

- Tenant isolation at repository and service layers.
- Input validation and output encoding.
- Rate limits for authentication, ingestion, and expensive queries.
- Request body and query complexity limits.
- Secret redaction.
- Audit trail for administrative actions.
- Secure default CORS and trusted proxy configuration.
- Container least privilege where practical.
- Dependency and image scanning in CI.
- Backup encryption and access control documented.

## 14. Testing strategy

### Unit
- Domain services and validation.
- Authorization policy.
- Key hashing/verification.
- Alert evaluation.
- Redaction.
- AI response schema and citation validation.

### Integration
- PostgreSQL repositories and migrations.
- ClickHouse writes and bounded queries.
- Redis/worker job lifecycle.
- OTLP ingestion and project identity mapping.
- Provider adapter with mocked LLM responses.

### End-to-end
- Register → workspace → project → service → key → sample telemetry → logs/traces → alert → incident → AI report → resolve.

### Security
- Cross-workspace access attempts.
- Revoked key rejection.
- Role escalation attempts.
- Secret leakage in logs/API responses.
- Prompt injection in telemetry.
- Oversized payload and query abuse.

### Load/reliability
- Ingestion throughput and rejection behavior.
- Query latency under representative data volume.
- Worker retry and restart behavior.
- Database outage and recovery behavior.
- AI provider timeout without core platform failure.

## 15. Deployment and operations

Docker Compose services:
- `web`
- `api`
- `worker`
- `postgres`
- `clickhouse`
- `redis`
- `otel-collector`
- optional reverse proxy

Provide:
- `.env.example` with safe placeholders.
- Persistent volumes.
- Health checks and startup dependencies.
- Migration command.
- Backup/restore scripts and instructions.
- Upgrade notes.
- TLS/reverse-proxy guidance.
- Resource sizing guidance.
- No production secrets committed to source control.

## 16. Definition of done

A feature is complete only when its API and UI behavior are implemented, authorization is enforced, errors and empty states are handled, automated tests exist, documentation is updated, and the feature works in the Docker Compose deployment.
