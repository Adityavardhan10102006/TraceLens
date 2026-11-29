# TraceLens — System Architecture

## 1. Architecture summary

TraceLens uses a modular-monolith application architecture with separate web, API, worker, telemetry collection, and storage processes. This keeps the initial deployment understandable while allowing high-volume telemetry processing and asynchronous work to scale independently later.

The deployment is self-hosted by the operator. The optional AI investigation feature calls a configured cloud LLM provider; this is an explicit data-egress boundary and must be disabled by default until configured.

## 2. High-level architecture

```mermaid
flowchart LR
    U[Engineer / Admin] --> WEB[Next.js Web UI]
    WEB --> API[FastAPI Application API]
    API --> PG[(PostgreSQL)]
    API --> CH[(ClickHouse)]
    API --> R[(Redis)]

    APP[Instrumented Applications] --> SDK[OpenTelemetry SDK]
    SDK --> OTEL[OpenTelemetry Collector]
    OTEL --> GW[Authenticated Ingestion Gateway]
    GW --> CH
    GW --> R

    R --> W[Background Worker]
    W --> PG
    W --> CH
    W --> AI[AI Provider Adapter]
    AI --> LLM[Configured Cloud LLM API]

    W --> ALERT[Alert Evaluation]
    ALERT --> PG
    ALERT --> INC[Incident Lifecycle]
    INC --> PG
```

## 3. Runtime components

### Web UI
- Renders dashboards, telemetry explorers, alert management, incident workflows, runbooks, and settings.
- Uses the versioned REST API.
- Does not connect directly to databases or Redis.
- Handles loading, empty, partial, stale, and error states.

### API service
- Authenticates users and validates sessions.
- Enforces workspace membership and role permissions.
- Manages workspaces, projects, services, keys, rules, incidents, and runbooks.
- Executes bounded telemetry queries.
- Creates asynchronous investigation jobs.
- Publishes request IDs and structured logs.

### OpenTelemetry Collector
- Receives OTLP logs, metrics, and traces.
- Applies batching, memory limiting, and safe processing.
- Forwards telemetry to the authenticated ingestion gateway.
- Must be configured with secure endpoints and bounded resource usage.

### Ingestion gateway
- Validates ingestion credentials.
- Resolves trusted workspace/project/service identity.
- Validates and normalizes telemetry.
- Writes telemetry to ClickHouse in batches.
- Emits processing metrics and safe rejection diagnostics.
- Does not call the LLM.

### PostgreSQL
Stores transactional data:
- Users and sessions.
- Workspaces and memberships.
- Projects, services, and ingestion key metadata.
- Alert rules and incident lifecycle.
- AI investigation metadata and reports.
- Runbooks and audit records.

### ClickHouse
Stores high-volume telemetry:
- Logs.
- Trace spans.
- Supported metric representations.

Partitioning, ordering keys, indexes, and retention must be selected from actual query patterns and load tests.

### Redis
Provides queue and ephemeral coordination capabilities. It is not the source of truth for users, incidents, or telemetry.

### Background worker
Processes:
- Alert evaluation.
- Incident transitions and notifications (if implemented).
- AI investigation requests.
- Retention and maintenance jobs.

Jobs require bounded retries, idempotency, and structured failure reporting.

### AI provider adapter
- Provides a provider-neutral interface.
- Applies redaction and evidence limits before outbound requests.
- Sends only the user-approved evidence bundle.
- Validates structured model output and evidence references.
- Has timeout, retry, and provider error handling.
- Cannot execute commands or perform remediation.

## 4. Trust boundaries and data flow

### 4.1 User-to-application boundary
Browser requests are untrusted. Validate authentication, authorization, CSRF where applicable, request schemas, and query limits.

### 4.2 Telemetry ingestion boundary
Telemetry payloads are untrusted. A client-supplied workspace or project identifier must not grant access. Resolve tenant identity from a validated ingestion credential or trusted Collector configuration.

### 4.3 Tenant data boundary
Every tenant-scoped API operation must enforce workspace membership. Repository methods should require explicit workspace/project scope. Add automated tests attempting cross-tenant access.

### 4.4 LLM egress boundary
Telemetry may contain secrets, personal data, or prompt-injection text. Before sending evidence externally:
1. Apply configured redaction rules.
2. Limit records and total payload size.
3. Assign evidence IDs.
4. Clearly disclose that data leaves the self-hosted environment.
5. Send only when AI is configured and the user initiates an investigation.

The model output is untrusted. Validate its schema and every evidence reference before displaying it.

## 5. AI evidence-grounding design

An investigation evidence bundle should contain:
- Incident metadata and timeline events.
- A bounded set of relevant logs.
- Relevant spans and trace summaries.
- Selected metric aggregates.
- Relevant runbook excerpts.
- A stable evidence ID for each item.

The model response should be structured into:
- Summary.
- Observations.
- Hypotheses.
- Evidence references.
- Suggested verification steps.
- Uncertainty and limitations.

Validation rules:
- Every evidence ID must exist in the submitted manifest.
- A hypothesis must not be presented as a verified fact.
- Unsupported citations are rejected or flagged.
- The model cannot create new telemetry facts.
- The system records provider, model, prompt version, evidence manifest, generation time, usage, and error state.

## 6. Deployment topology

Initial self-hosted deployment uses Docker Compose:

```text
Public network
    |
Reverse proxy (TLS termination)
    |
    +---- Web UI
    |
    +---- API
             |
             +---- PostgreSQL volume
             +---- ClickHouse volume
             +---- Redis
             +---- Worker
             +---- OTEL Collector / ingestion gateway
```

Only the reverse proxy and explicitly required ingestion endpoint should be exposed publicly. Databases and Redis should remain on an internal Docker network. Use persistent volumes and documented backup procedures.

## 7. Failure isolation

| Failure | Expected behavior |
|---|---|
| LLM provider unavailable | AI job fails or retries; ingestion and alerting continue |
| Redis unavailable | New asynchronous jobs may be delayed; API reports safe degraded state |
| ClickHouse unavailable | Telemetry ingestion/query degrades; transactional app features remain available where possible |
| PostgreSQL unavailable | Auth and transactional operations fail safely; no false success |
| Worker restart | In-progress jobs recover or retry according to queue semantics |
| Collector restart | SDK/Collector retry and buffering behavior follows configured limits |

Do not promise zero data loss. Document buffering, retry, and persistence guarantees for the selected configuration.

## 8. Scalability path

Initial release:
- Single-node Docker Compose.
- One API deployment.
- One or more worker processes.
- Single PostgreSQL and ClickHouse instances.

Future options:
- Separate ingestion gateway scaling.
- Multiple worker replicas.
- ClickHouse cluster or managed ClickHouse.
- PostgreSQL high availability.
- Object storage for long-term archives.
- Kubernetes deployment and Helm chart.
- External queue if operational scale requires it.

Scale only after measuring ingestion volume, query latency, storage growth, and worker throughput.

## 9. Architecture decisions

| Decision | Rationale |
|---|---|
| Modular monolith API | Faster development and simpler self-hosted operations than premature microservices |
| PostgreSQL + ClickHouse | Separate transactional workload from analytical telemetry workload |
| OpenTelemetry | Vendor-neutral instrumentation and standard telemetry transport |
| Redis-backed jobs | Keeps slow alert/AI/maintenance tasks out of request handlers |
| Optional cloud LLM | Stronger analysis capability without requiring users to host a model |
| Evidence IDs and schema validation | Makes AI output auditable and reduces unsupported claims |
| Docker Compose first | Reproducible single-host deployment and easier onboarding |

## 10. Architecture validation checklist

- [ ] Compose stack starts with health checks passing.
- [ ] Sample app sends logs, metrics, and traces.
- [ ] Ingestion identity is resolved from a valid key.
- [ ] Invalid and revoked keys are rejected.
- [ ] Tenant-scoped queries cannot cross workspace boundaries.
- [ ] Telemetry is queryable through the API and UI.
- [ ] Alert evaluation is deterministic and idempotent.
- [ ] AI provider outage does not interrupt ingestion or alerting.
- [ ] AI output citations are validated against the evidence manifest.
- [ ] Backup and restore are tested.
- [ ] Public network exposure is limited to intended endpoints.
