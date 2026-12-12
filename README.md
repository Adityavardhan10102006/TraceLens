# TraceLens

> **Self-hosted observability platform with AI-powered, evidence-grounded incident investigation.**

TraceLens unifies OpenTelemetry logs, metrics, and distributed traces with deterministic alert evaluation, structured incident timelines, and advisory AI-assisted investigations.

---

## 1. Architecture Overview

TraceLens uses a modular-monolith architecture designed for both native local development and reproducible containerized self-hosted deployment:

- **Web UI (`apps/web`):** Next.js 14 App Router, TypeScript, Tailwind CSS with semantic dark-first tokens.
- **Application API (`backend/app`):** Python FastAPI ASGI server with standardized JSON response envelopes, structured logging, and health probes.
- **Worker Process (`backend/app/workers`):** Background task processor for alert evaluations and asynchronous jobs.
- **Transactional Persistence:** PostgreSQL 16 (users, workspaces, projects, rules, incidents, audit logs).
- **Analytical Telemetry Store:** ClickHouse 24 LTS (high-volume partitioned logs, spans, metrics).
- **Queue & Ephemeral Cache:** Redis 7 (task broker and session cache).
- **Telemetry Pipeline (`collector/`):** OpenTelemetry Collector Contrib receiving OTLP gRPC/HTTP payloads and exporting standard OTLP JSON (`gzip`) to `/api/v1/ingest/v1/{traces,metrics,logs}` (with `/api/v1/ingest/otlp` also supporting normalized JSON).

---

## 2. Repository Layout

```text
TraceLens/
├── .agent/
│   └── rules/                 # Project-wide engineering rules (21 mandatory principles)
├── apps/
│   └── web/                   # Next.js web application
├── backend/
│   ├── app/
│   │   ├── api/               # API endpoints, middleware, and health probes
│   │   ├── core/              # Config, logging, errors, security
│   │   ├── models/            # SQLAlchemy database models
│   │   ├── schemas/           # Pydantic validation contracts
│   │   ├── repositories/      # Tenant-scoped data access layer
│   │   ├── services/          # Business logic and domain services
│   │   ├── workers/           # Asynchronous worker entrypoint
│   │   └── integrations/      # External adapters (OTel, ClickHouse, LLMs)
│   ├── tests/                 # Pytest test suite
│   ├── requirements.txt       # Python dependencies
│   └── Dockerfile             # Multi-stage backend container
├── collector/
│   └── config/                # OpenTelemetry Collector pipeline configuration
├── docs/
│   ├── PROJECT_AUDIT.md         # Initial baseline audit and gap analysis
│   ├── PROJECT_CONTEXT.md       # Persistent living project reference
│   ├── OPERATIONS.md            # Operational runbook & backup procedures
│   ├── WINDOWS_NATIVE_SETUP.md  # Windows-native Docker-free setup guide
│   ├── SECURITY_AUDIT.md        # Production security audit findings
│   ├── FINAL_RELEASE_REPORT.md  # Phase 14 final release verification matrix
│   └── IMPLEMENTATION_PLAN.md   # Implementation roadmap & phase gates
├── infrastructure/
│   └── scripts/               # Backup and restore utilities
├── sample-app/                # OpenTelemetry-instrumented sample application
├── scripts/
│   ├── env.js                 # Centralized .env loader, validator & redactor
│   ├── infra.js               # Native infrastructure discovery & lifecycle
│   ├── tracelens.js           # Unified Node.js operational CLI
│   └── tracelens.test.js      # Node.js CLI automated test suite
├── package.json               # Root scripts & tracelens CLI
├── pnpm-workspace.yaml        # pnpm workspace definition (apps/*)
├── .env.example               # Full environment configuration specification
└── README.md                  # This file
```

---

## 3. Docker-Free Native Runtime & CLI Setup

TraceLens runs natively using Node.js (`pnpm tracelens`), Python/FastAPI, and Next.js without requiring Docker. Use `pnpm tracelens doctor` to inspect native prerequisites, `pnpm tracelens migrate` to run Alembic/ClickHouse initialization, and `pnpm tracelens dev` (or `start`) to launch the API, Web UI, and background worker together.

TraceLens supports a complete native local development workflow using Node.js and Python without requiring Docker.

### 3.1 Host Prerequisites
- **Python:** 3.11+
- **Node.js:** 20+ (with npm or pnpm)
- **Git**

### 3.2 Installation & Dependency Setup

#### 1. Configure Environment File
Copy the example configuration:
```bash
# In Windows PowerShell:
Copy-Item .env.example .env

# In Windows CMD / Bash:
copy .env.example .env
```
Ensure `POSTGRES_HOST=localhost`, `CLICKHOUSE_HOST=localhost`, and `REDIS_HOST=localhost` in `.env` for native development.

#### 2. Install Root & Web Dependencies
```bash
# Using pnpm (recommended):
pnpm install
cd apps/web && pnpm install && cd ../..

# Or using npm:
npm install
npm --prefix apps/web install
```

#### 3. Install Python Backend Dependencies
```bash
# In Windows PowerShell / CMD:
python -m pip install -r backend/requirements.txt
```

---

## 4. Development Workflow Commands

All frontend and backend processes can be managed from the root directory:

| Command | Description |
|---|---|
| `pnpm dev` *(or `npm run dev`)* | **Starts FastAPI backend and Next.js frontend concurrently** |
| `pnpm dev:backend` *(or `npm run dev:backend`)* | Starts FastAPI development server on `http://localhost:8000` with auto-reload |
| `pnpm dev:frontend` *(or `npm run dev:frontend`)* | Starts Next.js development server on `http://localhost:3000` |
| `pnpm dev:worker` *(or `npm run dev:worker`)* | Starts Python background worker process |
| `pnpm test` *(or `npm test`)* | Executes automated Pytest backend suite |
| `pnpm status` *(or `npm run status`)* | **Monitors connection status of all services & ports** |
| `pnpm stop` *(or `npm run stop`)* | **Cleanly terminates running dev servers on ports 8000 & 3000** |
| `pnpm health:check` | Probes `/healthz` and `/readyz` endpoints |
| `pnpm build:frontend` | Compiles Next.js production build |

### PowerShell vs. Command Prompt (CMD) Execution Examples

#### In Windows PowerShell:
```powershell
# Set environment variables for current session if needed:
$env:TRACELENS_LOG_LEVEL="DEBUG"

# Start backend & frontend together:
pnpm dev

# Check service reachability:
pnpm status

# Stop active development servers:
pnpm stop
```

#### In Windows CMD:
```cmd
:: Set environment variables for current session if needed:
set TRACELENS_LOG_LEVEL=DEBUG

:: Start backend & frontend together:
pnpm dev

:: Check service reachability:
pnpm status

:: Stop active development servers:
pnpm stop
```

---

## 5. Native Infrastructure Installation Guide (Docker-Free)

When running completely without Docker, install and configure the following native services on your machine:

### 5.1 PostgreSQL 16 (Transactional Database)
- **Windows Installation:**
  - Install via Windows Package Manager:
    ```powershell
    winget install PostgreSQL.PostgreSQL.16
    ```
  - Or download installer from [EnterpriseDB PostgreSQL](https://www.enterprisedb.com/downloads/postgres-postgresql-downloads).
- **Database & User Initialization:**
  ```sql
  -- Run in psql as superuser:
  CREATE USER tracelens WITH PASSWORD 'tracelens_dev_password';
  CREATE DATABASE tracelens OWNER tracelens;
  GRANT ALL PRIVILEGES ON DATABASE tracelens TO tracelens;
  ```
- **Service Management:**
  - Start on Windows: `net start postgresql-x64-16` (or open `services.msc` and start PostgreSQL).
  - Test connection: `psql -h localhost -U tracelens -d tracelens`

### 5.2 ClickHouse 24 LTS (Analytical Telemetry Store)
- **Windows Installation:**
  - Native binary via WSL2 or official installer:
    ```bash
    curl https://clickhouse.com/ | sh
    ./clickhouse server
    ```
  - Or via WSL2: `sudo apt-get install clickhouse-server clickhouse-client && sudo service clickhouse-server start`
- **Database Initialization:**
  ```bash
  clickhouse-client --query "CREATE DATABASE IF NOT EXISTS tracelens;"
  ```
- **Verification:**
  - Test HTTP interface: `curl http://localhost:8123/ping` (returns `Ok.`)

### 5.3 Redis 7 (Queue & Cache)
- **Windows Installation:**
  - Native Windows port / Memurai:
    ```powershell
    winget install Redis.Redis
    # or install Memurai (developer edition)
    ```
  - Or via WSL2: `sudo apt install redis-server && sudo service redis-server start`
- **Verification:**
  - Test via ping: `redis-cli ping` (returns `PONG`)

### 5.4 OpenTelemetry Collector (Contrib)
- **Installation:**
  - Download pre-compiled binary for Windows (`otelcol-contrib_*_windows_amd64.tar.gz`) from [OpenTelemetry Collector Releases](https://github.com/open-telemetry/opentelemetry-collector-releases/releases).
  - Extract `otelcol-contrib.exe` into your tools path.
- **Run with TraceLens Configuration:**
  ```powershell
  .\otelcol-contrib.exe --config .\collector\config\otel-collector-config.yaml
  ```
- **Ports Opened:**
  - `4317`: OTLP gRPC
  - `4318`: OTLP HTTP

---

## 6. Optional Docker Deployment

Docker Compose remains fully supported as an alternative containerized environment:
```bash
docker compose up -d
```
This orchestrates `postgres`, `clickhouse`, `redis`, `otel-collector`, `api`, `worker`, and `web` with automated health checks and persistent volume storage.

---

## 7. Testing & Verification

1. **Automated Backend Tests:**
   ```bash
   pnpm test
   # or
   python -m pytest backend/tests -v
   ```
2. **Server Startup Verification:**
   ```bash
   node scripts/test-servers.js
   ```
3. **Interactive API Documentation:**
   - Swagger UI: `http://localhost:8000/docs`
   - ReDoc: `http://localhost:8000/redoc`

---

## 8. Specification & Continuity Documents
- [PRD.md](file:///c:/aditya/TraceLens/PRD.md) — Product Requirements Document
- [ui.md](file:///c:/aditya/TraceLens/ui.md) — UI & Screen Specifications
- [trd.md](file:///c:/aditya/TraceLens/trd.md) — Technical Requirements Document
- [design.md](file:///c:/aditya/TraceLens/design.md) — Design System & Semantic Tokens
- [architecture.md](file:///c:/aditya/TraceLens/architecture.md) — System Architecture & Trust Boundaries
- [.agent/rules/tracelens-project.md](file:///c:/aditya/TraceLens/.agent/rules/tracelens-project.md) — 21 Permanent Project-Wide Engineering Rules
- [docs/PROJECT_CONTEXT.md](file:///c:/aditya/TraceLens/docs/PROJECT_CONTEXT.md) — Persistent living project reference
- [docs/IMPLEMENTATION_PLAN.md](file:///c:/aditya/TraceLens/docs/IMPLEMENTATION_PLAN.md) — Phased execution roadmap
- [docs/PROJECT_AUDIT.md](file:///c:/aditya/TraceLens/docs/PROJECT_AUDIT.md) — Baseline technical audit
