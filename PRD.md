# TraceLens — Product Requirements Document

**Version:** 1.0  
**Status:** Initial product specification  
**Product type:** Self-hosted observability and AI-assisted incident investigation platform

## 1. Product overview

TraceLens is a self-hosted observability platform that helps engineering teams collect, explore, correlate, and investigate application telemetry. It brings logs, metrics, distributed traces, alert rules, incidents, runbooks, and evidence-grounded AI analysis into one interface.

TraceLens is designed for teams that want control over their observability data and deployment environment. The core platform runs in the user's own infrastructure. An optional cloud LLM integration can analyze a carefully selected and redacted evidence bundle when an administrator enables it.

## 2. Problem statement

Engineering teams often use separate tools for logs, metrics, traces, alerting, and incident documentation. During an incident, engineers must manually correlate events across systems, identify likely causes, and communicate findings. This increases mean time to detect (MTTD) and mean time to resolve (MTTR).

TraceLens aims to reduce this operational friction through:
- Unified telemetry exploration.
- Correlation between logs, traces, services, and incidents.
- Deterministic alert evaluation.
- A structured incident workflow.
- AI-generated investigation reports that cite the telemetry evidence used.

## 3. Goals

1. Provide a self-hostable observability stack with a repeatable Docker-based deployment.
2. Ingest OpenTelemetry-compatible logs, metrics, and traces.
3. Let engineers filter and inspect telemetry by time, service, severity, trace ID, and attributes.
4. Correlate telemetry with alert rules and incidents.
5. Generate evidence-grounded incident summaries and investigation hypotheses using an optional cloud LLM.
6. Maintain tenant/workspace isolation, auditability, and secure credential handling.
7. Provide clear documentation and a working sample application so a new user can verify the deployment.

## 4. Non-goals for the initial release

- Replacing a full-featured APM suite at hyperscale.
- Automatic code changes, shell execution, or autonomous remediation.
- Hosting or training a proprietary foundation model.
- Supporting every vendor-specific telemetry format directly.
- Kubernetes operator and managed SaaS offerings in the first release.
- Guaranteeing root-cause accuracy. AI output is advisory and must be validated by an engineer.

## 5. Target users and roles

| Role | Primary needs | Permissions |
|---|---|---|
| Workspace Owner | Configure workspace, members, billing-free deployment settings | Full workspace control |
| Admin | Manage projects, services, keys, alerts, retention | Administrative access |
| Engineer | Explore telemetry, investigate and update incidents | Operational access |
| Viewer | Read dashboards, logs, traces, and incident reports | Read-only access |

Primary users are developers, SREs, platform engineers, and small engineering teams operating their own applications.

## 6. Core user journeys

### 6.1 First-time setup
1. Operator clones the repository and configures environment variables.
2. Operator starts the stack using Docker Compose.
3. User creates an account and workspace.
4. User creates a project and service.
5. TraceLens generates an ingestion credential.
6. User configures an OpenTelemetry SDK or Collector to send telemetry.
7. User sees incoming telemetry in the service overview.

### 6.2 Telemetry investigation
1. Engineer opens a project or service.
2. Engineer selects a time range and filters.
3. Engineer inspects logs, traces, and related metrics.
4. Engineer opens a trace to inspect its spans and timing.
5. Engineer follows trace IDs or service links to correlate related events.

### 6.3 Incident response
1. An alert rule detects a configured condition.
2. TraceLens creates or updates an incident.
3. Engineer reviews the timeline and supporting telemetry.
4. Engineer optionally requests an AI investigation.
5. TraceLens returns a structured report with evidence references, hypotheses, uncertainty, and recommended checks.
6. Engineer records actions and resolves the incident.

## 7. Functional requirements

### FR-01 — Authentication and workspace access
- Users can register, log in, and log out.
- Passwords must be securely hashed.
- Authenticated users can create or access workspaces according to membership.
- Workspace roles must be enforced by the API, not only hidden in the UI.
- Sessions must be revocable and expire according to configurable policy.

### FR-02 — Projects and services
- Users can create, update, view, and archive projects.
- Projects can contain multiple services.
- Every service belongs to one project and workspace.
- Service identity must be validated during ingestion.

### FR-03 — Ingestion credentials
- Admins can create, rotate, revoke, and label ingestion keys.
- Raw key material is shown only at creation time.
- Store a cryptographic hash of the key, not the plaintext secret.
- Keys must be scoped to a workspace/project and have explicit status.

### FR-04 — Telemetry ingestion
- Accept OpenTelemetry Protocol (OTLP) data through the Collector or a controlled ingestion gateway.
- Support logs, traces, and metrics.
- Validate project identity and payload limits.
- Record ingestion timestamps and preserve source timestamps.
- Reject malformed, oversized, unauthorized, or unsupported payloads safely.
- Ingestion must continue if the AI provider is unavailable.

### FR-05 — Logs explorer
- Search logs by time range, service, severity, trace ID, and supported attributes.
- Support pagination and bounded query windows.
- Display timestamp, severity, service, body, trace ID, and selected attributes.
- Make the distinction between event time and ingestion time visible where useful.

### FR-06 — Trace explorer
- Search traces by time, service, trace ID, duration, and status.
- Display spans in a hierarchical timeline.
- Show span duration, parent-child relationship, status, and attributes.
- Link trace spans to related logs when correlation identifiers exist.

### FR-07 — Metrics and service overview
- Show key service health indicators and metric trends.
- Allow time-range selection.
- Display missing-data states honestly; do not fabricate zero values.
- Initial release may support a focused set of common metric types and aggregations.

### FR-08 — Alert rules
- Admins can create, edit, enable, disable, and delete alert rules.
- Rules must define a query/metric, condition, evaluation window, severity, and target scope.
- Evaluation must be deterministic and independent of AI.
- Avoid duplicate incident creation for the same active alert fingerprint.
- Record evaluation results and alert state transitions.

### FR-09 — Incidents
- Create incidents from alert transitions and allow manual creation.
- Support status, severity, assignee, title, description, timeline, and resolution notes.
- Maintain an append-only event history for important incident actions.
- Allow filtering and searching incidents.

### FR-10 — AI investigation
- AI investigation is optional and disabled until a provider is configured.
- Build a bounded evidence bundle from selected logs, traces, metrics, incident events, and runbooks.
- Redact configured secrets and sensitive fields before external transmission.
- Assign stable evidence IDs and require the model to cite those IDs.
- Validate the response schema and reject unknown evidence references.
- Display hypotheses separately from verified observations.
- Include limitations and uncertainty.
- Never allow the model to execute commands, change infrastructure, or perform remediation.

### FR-11 — Runbooks
- Users can create, edit, view, and archive runbooks.
- Runbooks can be associated with services, alert rules, or incidents.
- AI may reference runbook content but must distinguish it from observed telemetry.

### FR-12 — Audit logs
- Record security- and administration-relevant actions.
- Include actor, workspace, action, target, timestamp, and safe metadata.
- Never record passwords, raw API keys, or full secret values.

### FR-13 — Retention and operations
- Provide configurable retention settings for telemetry.
- Include health checks and structured application logs.
- Document backup and restore procedures for persistent stores.
- Provide a documented upgrade and migration process.

## 8. Non-functional requirements

| Area | Requirement |
|---|---|
| Security | Workspace isolation, hashed credentials, least privilege, input validation, secret redaction |
| Reliability | AI failure must not block ingestion, alert evaluation, or incident management |
| Performance | Paginated queries, bounded time windows, indexed filters, background processing |
| Maintainability | Typed contracts, migrations, modular code, automated tests |
| Deployability | Docker Compose deployment with documented configuration |
| Observability | Health endpoints, structured logs, internal metrics where practical |
| Accessibility | Keyboard-accessible controls, clear focus states, readable contrast |
| Data integrity | UTC timestamps, explicit event/ingestion times, migration discipline |

## 9. MVP acceptance criteria

The first usable release is accepted when:
- A developer can deploy TraceLens from documented instructions.
- A user can register, create a workspace, project, service, and ingestion key.
- A sample application can send OTLP telemetry into the deployment.
- Logs and traces are queryable from the UI.
- A configured alert can create an incident.
- An engineer can inspect the incident timeline.
- When configured, AI can produce a report whose claims cite valid evidence IDs.
- AI can be disabled without affecting core observability features.
- Workspace access controls and ingestion-key revocation are tested.
- Backup, restore, retention, and troubleshooting instructions exist.

## 10. Product success measures

Track these as product measurements rather than promises:
- Time from deployment to first telemetry event.
- Percentage of sample deployments that complete the onboarding journey.
- Median query response time for representative bounded queries.
- Alert evaluation delay.
- Incident creation-to-first-investigation time.
- Percentage of AI report claims with valid evidence references.
- Failed ingestion rate and rejected-payload reasons.
- Successful backup/restore test rate.

## 11. Risks and mitigations

| Risk | Mitigation |
|---|---|
| External LLM receives sensitive telemetry | Explicit opt-in, redaction, previewable evidence, provider configuration |
| AI invents unsupported conclusions | Evidence IDs, schema validation, claim/evidence separation, uncertainty |
| Telemetry volume overwhelms a single-node deployment | Limits, retention, batching, documented sizing, load tests |
| Cross-workspace data leakage | Tenant-scoped repository methods and automated isolation tests |
| Deployment complexity | Docker Compose, health checks, `.env.example`, one-command smoke test |
| Scope becomes too large | Deliver vertical slices; defer advanced analytics and integrations |

## 12. Release boundaries

The 8-week build should prioritize a reliable single-node self-hosted deployment and a complete end-to-end workflow. Advanced clustering, enterprise SSO, complex billing, automated remediation, and broad integrations are post-MVP work.
