# TraceLens — UI Specification

**Purpose:** Define information architecture, screens, interaction behavior, and UI states for the TraceLens web application.

## 1. UI principles

- Developer-first: dense enough for operational work, but never visually chaotic.
- Evidence before interpretation: show telemetry and source context before AI conclusions.
- Consistent navigation: workspace, project, service, and time range remain understandable across screens.
- Fast scanning: severity, status, timestamps, and service identity are visually distinct.
- Honest states: loading, empty, partial, stale, and error states must be explicit.
- Responsive: desktop is the primary operational layout; tablet and mobile support review and basic actions.

## 2. Visual direction

Use a dark-first developer-tool interface with a restrained neutral palette, crisp typography, subtle borders, and limited accent colors. The visual quality can take inspiration from modern developer products, but TraceLens must have its own layout, iconography, and identity.

Suggested semantic tokens:
- Background: deep charcoal/navy.
- Surface: slightly elevated dark neutral.
- Border: low-contrast neutral.
- Primary text: near-white.
- Secondary text: muted gray.
- Accent: cool blue or violet, used sparingly.
- Success: green.
- Warning: amber.
- Critical: red.
- Informational: cyan.

Do not use color alone to communicate severity or status; pair it with text and/or an icon.

## 3. Global application shell

### Desktop layout
- Left sidebar: workspace switcher, primary navigation, project/service context.
- Top bar: breadcrumb, global time range, search, notifications, user menu.
- Main content: page title, contextual actions, filters, content panels.
- Optional right-side detail panel for selected log, span, or incident metadata.

### Primary navigation
1. Overview
2. Services
3. Logs
4. Traces
5. Alerts
6. Incidents
7. Runbooks
8. Settings

Navigation visibility must follow authorization, but API authorization remains authoritative.

## 4. Screen specifications

### 4.1 Authentication
**Screens:** Sign in, Sign up, password reset (if implemented).

Components:
- Product mark and concise value proposition.
- Email and password fields.
- Validation messages adjacent to fields.
- Loading and disabled submit states.
- Clear authentication error state without exposing sensitive details.

### 4.2 First-run onboarding
A guided sequence:
1. Create workspace.
2. Create project.
3. Register a service.
4. Generate an ingestion key.
5. Select an instrumentation guide or sample app.
6. Confirm that telemetry has arrived.

Show copyable configuration snippets. Never show a secret again after the one-time creation view.

### 4.3 Workspace overview
Show:
- Service health summary.
- Error and request/throughput trends where data exists.
- Active alerts and open incidents.
- Recent incident activity.
- Recently active services.
- Time-range selector.

If no telemetry exists, show an onboarding CTA instead of empty charts.

### 4.4 Services list
Table columns:
- Service name
- Project
- Environment
- Health/status
- Last telemetry received
- Error rate or selected health signal

Interactions:
- Search and filter.
- Open service details.
- Create or edit service (authorized roles).
- Clear stale/no-data status.

### 4.5 Service detail
Tabs:
- Overview
- Logs
- Traces
- Metrics

Overview panels:
- Service metadata.
- Request/throughput trend when available.
- Error trend.
- Latency distribution or supported percentile view.
- Recent errors and related traces.

Do not display a metric card if the underlying metric is unsupported or absent; use an explicit “No data” state.

### 4.6 Logs explorer
Layout:
- Filter toolbar: time range, service, severity, trace ID, text/attribute filters.
- Results table/list: timestamp, severity, service, message, trace ID.
- Detail drawer: full body and structured attributes.

Interactions:
- Pagination or cursor-based loading.
- Copy trace ID and log fields.
- Open associated trace.
- Preserve filters in URL query parameters where practical.
- Display query duration and result count.

### 4.7 Trace explorer
Layout:
- Search/filter bar.
- Trace result list.
- Trace detail view with span waterfall/tree.
- Span detail panel.

Span detail fields:
- Operation/name
- Service
- Start time and duration
- Status
- Parent span
- Attributes and events
- Related logs, if correlated

Long traces must remain navigable. Provide a clear indication when spans are truncated or limited.

### 4.8 Alerts
List columns:
- Name
- Scope
- Condition summary
- Severity
- Enabled state
- Last evaluated
- Current state

Create/edit form:
- Name and description
- Project/service scope
- Metric or query definition
- Operator and threshold
- Evaluation window
- Severity
- Enabled toggle

Include validation and a preview of the rule's scope. The UI must not imply that a rule is active until the API confirms the save.

### 4.9 Incidents
List:
- Incident title
- Severity
- Status
- Affected service
- Created/updated time
- Assignee

Incident detail:
- Summary and status controls
- Timeline of alert and user events
- Related logs, traces, and metrics
- Runbook references
- AI investigation panel
- Resolution notes

Status transitions should be explicit and auditable.

### 4.10 AI investigation report
Structure:
1. Executive summary.
2. Verified observations.
3. Hypotheses.
4. Evidence references.
5. Suggested investigation checks.
6. Uncertainty and limitations.
7. Provider/model and generation metadata.

Every evidence reference should open the corresponding telemetry or incident item. Distinguish model-generated text from system-derived facts. Include a visible notice that AI output is advisory.

### 4.11 Runbooks
- Searchable runbook list.
- Markdown editor or structured editor.
- Service/alert associations.
- Version or updated-at metadata.
- Preview mode.

### 4.12 Settings
Sections:
- Workspace profile.
- Members and roles.
- Projects and services.
- Ingestion keys.
- Telemetry retention.
- AI provider configuration.
- Redaction rules.
- Audit log.
- Deployment/system status.

Sensitive provider credentials must be write-only after saving; never return secrets in normal read APIs.

## 5. Shared components

- Workspace switcher
- Project/service selector
- Time-range picker
- Search/filter bar
- Severity indicator
- Status badge
- Data table with loading/empty/error states
- Metric card
- Time-series chart
- Log row and log detail drawer
- Trace waterfall and span detail panel
- Incident timeline
- Evidence citation chip
- Confirmation dialog
- Toast/notification
- Copy-to-clipboard control

## 6. Interaction and state requirements

Every data-driven screen must support:
- Initial loading state.
- Empty state.
- Error state with retry where appropriate.
- Partial data state.
- Stale-data indication where freshness matters.
- Disabled/loading state for mutations.
- Success feedback only after server confirmation.

Destructive actions require confirmation. Forms must validate on the client for usability and on the server for security.

## 7. Accessibility

- Semantic headings and landmarks.
- Keyboard navigation for all primary workflows.
- Visible focus indicators.
- Labels for inputs and icon-only buttons.
- Sufficient text contrast.
- Charts must have text summaries or accessible data alternatives.
- Do not rely on red/green alone.

## 8. Responsive behavior

- Desktop: full sidebar, tables, multi-panel investigation.
- Tablet: collapsible sidebar, horizontally scrollable dense tables, stacked panels.
- Mobile: compact navigation, filter drawer, readable incident/log details; complex trace waterfall may use a simplified list view.

## 9. UI acceptance checklist

- A new user can complete onboarding without guessing configuration steps.
- Navigation makes current workspace/project context clear.
- Logs and traces can be filtered and inspected.
- Evidence references in AI reports open the correct source record.
- All key screens have loading, empty, and error states.
- Permission-restricted actions are hidden or disabled in the UI and rejected by the API.
- Keyboard-only users can complete core workflows.
