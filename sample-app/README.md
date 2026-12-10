# TraceLens Sample Application

Multi-service OpenTelemetry-instrumented sample application simulating `api-gateway`, `order-service`, `payment-service`, and `postgres-db`.

## Features

- **Correlated Telemetry:** Generates distributed trace waterfalls (`trace_id`, `span_id`, `parent_span_id`), structured logs, and latency/throughput metrics.
- **Configurable Failure Scenarios (`SAMPLE_FAILURE_MODE`):**
  - `none`: Healthy 200 OK traffic (~72ms end-to-end).
  - `latency`: Elevated database & payment latency (>1,500ms).
  - `error_5xx`: Unhandled `order-service` HTTP 500 errors.
  - `payment_failure`: Upstream HTTP 502 payment gateway rejections.
  - `db_error`: PostgreSQL connection pool exhaustion errors.
- **Bounded Rate & Graceful Shutdown:** Controlled via `SAMPLE_RATE_RPS` (0.1–10.0) and `SAMPLE_MAX_ITERATIONS`.

## Running Locally

Set `OTEL_EXPORTER_OTLP_ENDPOINT` (defaults to `http://localhost:4318` for the OpenTelemetry Collector), and ensure the Collector has `TRACELENS_INGESTION_KEY` configured:

```powershell
cd sample-app
copy .env.example .env
pip install -r requirements.txt
python app.py
```

## Running via Docker Compose

```bash
TRACELENS_INGESTION_KEY=tl_live_your_key docker compose --profile sample up -d sample-app
```
