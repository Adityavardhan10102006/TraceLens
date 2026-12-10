"""TraceLens Multi-Service Distributed Sample Application.

Simulates an e-commerce request flow across four instrumented services:
1. api-gateway
2. order-service
3. payment-service
4. postgres-db

Uses the OpenTelemetry SDK (TracerProvider, MeterProvider, LoggerProvider, and
W3C TraceContext propagation) to export standard OTLP traces, logs, and metrics
through the OpenTelemetry Collector (`OTEL_EXPORTER_OTLP_ENDPOINT`).
"""

from __future__ import annotations

import asyncio
import logging
import os
import secrets
import signal
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("tracelens.sample_app")

VALID_FAILURE_MODES = ("none", "latency", "error_5xx", "payment_failure", "db_error")


@dataclass
class SampleAppConfig:
    """Environment-driven configuration for the OpenTelemetry sample application."""

    otlp_endpoint: str = os.getenv(
        "OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4318"
    ).rstrip("/")
    api_url: str = os.getenv("TRACELENS_API_URL", "http://localhost:8000").rstrip("/")
    ingestion_key: str = os.getenv("TRACELENS_INGESTION_KEY", "")
    environment: str = os.getenv("SAMPLE_ENVIRONMENT", "production")
    failure_mode: str = os.getenv("SAMPLE_FAILURE_MODE", "none")
    rate_rps: float = min(max(float(os.getenv("SAMPLE_RATE_RPS", "1.0")), 0.1), 10.0)
    max_iterations: int = int(os.getenv("SAMPLE_MAX_ITERATIONS", "0"))  # 0 = run until stopped

    def __post_init__(self) -> None:
        if self.failure_mode not in VALID_FAILURE_MODES:
            raise ValueError(
                f"Invalid SAMPLE_FAILURE_MODE='{self.failure_mode}'. "
                f"Must be one of {VALID_FAILURE_MODES}"
            )


def new_trace_id() -> str:
    return secrets.token_hex(16)


def new_span_id() -> str:
    return secrets.token_hex(8)


def simulate_distributed_request(config: SampleAppConfig) -> Dict[str, Any]:
    """Build a correlated multi-service telemetry batch for deterministic offline/test flows."""
    now = datetime.now(timezone.utc)
    trace_id = new_trace_id()

    gw_span_id = new_span_id()
    order_span_id = new_span_id()
    payment_span_id = new_span_id()
    db_span_id = new_span_id()

    mode = config.failure_mode
    env_attrs = {"deployment.environment": config.environment}

    db_dur_ms = 850.0 if mode == "latency" else (420.0 if mode == "db_error" else 18.0)
    db_status = "ERROR" if mode == "db_error" else "OK"

    pay_dur_ms = 650.0 if mode == "latency" else (190.0 if mode == "payment_failure" else 42.0)
    pay_status = "ERROR" if mode in ("payment_failure", "error_5xx") else "OK"

    order_dur_ms = db_dur_ms + pay_dur_ms + 12.0
    order_status = "ERROR" if mode not in ("none", "latency") else "OK"

    gw_dur_ms = order_dur_ms + 8.0
    gw_status = "ERROR" if order_status == "ERROR" else "OK"
    http_status = "500" if gw_status == "ERROR" else "200"

    spans: List[Dict[str, Any]] = [
        {
            "timestamp": now.isoformat(),
            "trace_id": trace_id,
            "span_id": gw_span_id,
            "parent_span_id": "",
            "span_name": "POST /api/orders",
            "duration_ns": int(gw_dur_ms * 1_000_000),
            "status_code": gw_status,
            "service_name": "api-gateway",
            "attributes": {**env_attrs, "http.method": "POST", "http.status_code": http_status},
        },
        {
            "timestamp": now.isoformat(),
            "trace_id": trace_id,
            "span_id": order_span_id,
            "parent_span_id": gw_span_id,
            "span_name": "OrderService.createOrder",
            "duration_ns": int(order_dur_ms * 1_000_000),
            "status_code": order_status,
            "service_name": "order-service",
            "attributes": {**env_attrs, "order.currency": "USD"},
        },
        {
            "timestamp": now.isoformat(),
            "trace_id": trace_id,
            "span_id": db_span_id,
            "parent_span_id": order_span_id,
            "span_name": "SQL INSERT orders",
            "duration_ns": int(db_dur_ms * 1_000_000),
            "status_code": db_status,
            "service_name": "postgres-db",
            "attributes": {**env_attrs, "db.system": "postgresql"},
        },
        {
            "timestamp": now.isoformat(),
            "trace_id": trace_id,
            "span_id": payment_span_id,
            "parent_span_id": order_span_id,
            "span_name": "PaymentService.charge",
            "duration_ns": int(pay_dur_ms * 1_000_000),
            "status_code": pay_status,
            "service_name": "payment-service",
            "attributes": {**env_attrs, "payment.provider": "stripe-sim"},
        },
    ]

    logs: List[Dict[str, Any]] = [
        {
            "timestamp": now.isoformat(),
            "severity_text": "INFO",
            "severity_number": 9,
            "body": f"Received POST /api/orders request (trace={trace_id[:8]})",
            "trace_id": trace_id,
            "span_id": gw_span_id,
            "service_name": "api-gateway",
            "attributes": {**env_attrs, "http.status_code": http_status},
        }
    ]

    if mode == "latency":
        logs.append({
            "timestamp": now.isoformat(),
            "severity_text": "WARN",
            "severity_number": 13,
            "body": f"Slow query detected in postgres-db: {db_dur_ms}ms",
            "trace_id": trace_id,
            "span_id": db_span_id,
            "service_name": "postgres-db",
            "attributes": env_attrs,
        })
    elif mode == "db_error":
        logs.append({
            "timestamp": now.isoformat(),
            "severity_text": "ERROR",
            "severity_number": 17,
            "body": "PostgreSQL connection pool exhausted: timeout waiting for available connection",
            "trace_id": trace_id,
            "span_id": db_span_id,
            "service_name": "postgres-db",
            "attributes": {**env_attrs, "db.error": "pool_timeout"},
        })
    elif mode == "payment_failure":
        logs.append({
            "timestamp": now.isoformat(),
            "severity_text": "ERROR",
            "severity_number": 17,
            "body": "Upstream payment gateway rejected authorization: HTTP 502 Bad Gateway",
            "trace_id": trace_id,
            "span_id": payment_span_id,
            "service_name": "payment-service",
            "attributes": {**env_attrs, "http.status_code": "502"},
        })
    elif mode == "error_5xx":
        logs.append({
            "timestamp": now.isoformat(),
            "severity_text": "ERROR",
            "severity_number": 17,
            "body": "Unhandled InternalServerError in order-service during checkout",
            "trace_id": trace_id,
            "span_id": order_span_id,
            "service_name": "order-service",
            "attributes": {**env_attrs, "http.status_code": "500"},
        })

    metrics: List[Dict[str, Any]] = [
        {
            "timestamp": now.isoformat(),
            "metric_name": "http_request_duration_ms",
            "metric_type": "gauge",
            "unit": "ms",
            "value": gw_dur_ms,
            "service_name": "api-gateway",
            "attributes": {**env_attrs, "http.status_code": http_status},
        },
        {
            "timestamp": now.isoformat(),
            "metric_name": "http_requests_total",
            "metric_type": "counter",
            "unit": "1",
            "value": 1.0,
            "service_name": "api-gateway",
            "attributes": {**env_attrs, "http.status_code": http_status},
        },
    ]

    return {"logs": logs, "spans": spans, "metrics": metrics}


class ServiceTelemetryRuntime:
    """Holds per-service OpenTelemetry SDK providers for multi-service OTLP export."""

    def __init__(self, service_name: str, config: SampleAppConfig) -> None:
        from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
        from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
        from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
        from opentelemetry.sdk.metrics import MeterProvider
        from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        self.service_name = service_name
        resource = Resource.create(
            {
                "service.name": service_name,
                "deployment.environment": config.environment,
            }
        )

        self.tracer_provider = TracerProvider(resource=resource)
        self.tracer_provider.add_span_processor(
            BatchSpanProcessor(
                OTLPSpanExporter(endpoint=f"{config.otlp_endpoint}/v1/traces")
            )
        )
        self.tracer = self.tracer_provider.get_tracer(f"tracelens.sample.{service_name}")

        self.logger_provider = LoggerProvider(resource=resource)
        self.logger_provider.add_log_record_processor(
            BatchLogRecordProcessor(
                OTLPLogExporter(endpoint=f"{config.otlp_endpoint}/v1/logs")
            )
        )
        self.log = logging.getLogger(f"tracelens.sample.{service_name}")
        self.log.setLevel(logging.INFO)
        self.log.addHandler(
            LoggingHandler(level=logging.INFO, logger_provider=self.logger_provider)
        )

        self.meter_provider = MeterProvider(
            resource=resource,
            metric_readers=[
                PeriodicExportingMetricReader(
                    OTLPMetricExporter(endpoint=f"{config.otlp_endpoint}/v1/metrics"),
                    export_interval_millis=5000,
                )
            ],
        )
        self.meter = self.meter_provider.get_meter(f"tracelens.sample.{service_name}")
        self.req_counter = self.meter.create_counter(
            name="http_requests_total",
            unit="1",
            description="Total simulated HTTP requests",
        )
        self.req_duration = self.meter.create_histogram(
            name="http_request_duration_ms",
            unit="ms",
            description="Simulated HTTP request duration in milliseconds",
        )

    def shutdown(self) -> None:
        self.tracer_provider.shutdown()
        self.meter_provider.shutdown()
        self.logger_provider.shutdown()


def execute_distributed_request(
    runtimes: Dict[str, ServiceTelemetryRuntime],
    config: SampleAppConfig,
) -> None:
    """Execute one multi-service request flow propagating W3C traceparent context."""
    from opentelemetry.trace import Status, StatusCode
    from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

    propagator = TraceContextTextMapPropagator()
    mode = config.failure_mode
    db_dur_ms = 850.0 if mode == "latency" else (420.0 if mode == "db_error" else 18.0)
    pay_dur_ms = 650.0 if mode == "latency" else (190.0 if mode == "payment_failure" else 42.0)
    order_dur_ms = db_dur_ms + pay_dur_ms + 12.0
    gw_dur_ms = order_dur_ms + 8.0

    gw = runtimes["api-gateway"]
    order_svc = runtimes["order-service"]
    db_svc = runtimes["postgres-db"]
    pay_svc = runtimes["payment-service"]

    http_status = "500" if mode in ("error_5xx", "payment_failure", "db_error") else "200"

    with gw.tracer.start_as_current_span("POST /api/orders") as gw_span:
        gw_span.set_attribute("http.method", "POST")
        gw_span.set_attribute("http.status_code", http_status)
        gw.log.info("Received POST /api/orders request")

        carrier_gw: Dict[str, str] = {}
        propagator.inject(carrier_gw)
        order_ctx = propagator.extract(carrier_gw)

        with order_svc.tracer.start_as_current_span(
            "OrderService.createOrder", context=order_ctx
        ) as order_span:
            order_span.set_attribute("order.currency", "USD")
            carrier_order: Dict[str, str] = {}
            propagator.inject(carrier_order)
            downstream_ctx = propagator.extract(carrier_order)

            with db_svc.tracer.start_as_current_span(
                "SQL INSERT orders", context=downstream_ctx
            ) as db_span:
                db_span.set_attribute("db.system", "postgresql")
                db_span.set_attribute("simulated.duration_ms", db_dur_ms)
                if mode == "latency":
                    db_svc.log.warning("Slow query detected in postgres-db: %.1fms", db_dur_ms)
                elif mode == "db_error":
                    db_span.set_status(Status(StatusCode.ERROR, "pool_timeout"))
                    db_span.set_attribute("db.error", "pool_timeout")
                    db_svc.log.error(
                        "PostgreSQL connection pool exhausted: timeout waiting for available connection"
                    )
                else:
                    db_span.set_status(Status(StatusCode.OK))

            with pay_svc.tracer.start_as_current_span(
                "PaymentService.charge", context=downstream_ctx
            ) as pay_span:
                pay_span.set_attribute("payment.provider", "stripe-sim")
                pay_span.set_attribute("simulated.duration_ms", pay_dur_ms)
                if mode == "payment_failure":
                    pay_span.set_status(Status(StatusCode.ERROR, "HTTP 502 Bad Gateway"))
                    pay_span.set_attribute("http.status_code", "502")
                    pay_svc.log.error(
                        "Upstream payment gateway rejected authorization: HTTP 502 Bad Gateway"
                    )
                elif mode == "error_5xx":
                    pay_span.set_status(Status(StatusCode.ERROR, "InternalServerError"))
                else:
                    pay_span.set_status(Status(StatusCode.OK))

            if mode in ("error_5xx", "payment_failure", "db_error"):
                order_span.set_status(Status(StatusCode.ERROR, mode))
                if mode == "error_5xx":
                    order_svc.log.error(
                        "Unhandled InternalServerError in order-service during checkout"
                    )
            else:
                order_span.set_status(Status(StatusCode.OK))

        if http_status == "500":
            gw_span.set_status(Status(StatusCode.ERROR, f"HTTP {http_status}"))
        else:
            gw_span.set_status(Status(StatusCode.OK))

        metric_attrs = {
            "deployment.environment": config.environment,
            "http.status_code": http_status,
        }
        gw.req_counter.add(1, attributes=metric_attrs)
        gw.req_duration.record(gw_dur_ms, attributes=metric_attrs)


async def run_generator(config: SampleAppConfig) -> None:
    """Continuously generate and export OTLP telemetry via OpenTelemetry Collector."""
    from opentelemetry import metrics, trace
    from opentelemetry._logs import set_logger_provider

    services = ("api-gateway", "order-service", "payment-service", "postgres-db")
    runtimes = {name: ServiceTelemetryRuntime(name, config) for name in services}

    trace.set_tracer_provider(runtimes["api-gateway"].tracer_provider)
    metrics.set_meter_provider(runtimes["api-gateway"].meter_provider)
    set_logger_provider(runtimes["api-gateway"].logger_provider)

    stop_event = asyncio.Event()

    def _handle_stop() -> None:
        logger.info("Shutdown signal received, flushing OpenTelemetry exporters...")
        stop_event.set()

    loop = asyncio.get_running_loop()
    if sys.platform != "win32":
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, _handle_stop)

    interval = 1.0 / config.rate_rps
    iteration = 0
    logger.info(
        "Sample-app OTel SDK started [otlp=%s, mode=%s, rate=%.2f rps, env=%s]",
        config.otlp_endpoint,
        config.failure_mode,
        config.rate_rps,
        config.environment,
    )

    try:
        while not stop_event.is_set():
            if config.max_iterations > 0 and iteration >= config.max_iterations:
                break
            execute_distributed_request(runtimes, config)
            iteration += 1
            if iteration % 5 == 0:
                logger.info("Generated %d distributed OTLP request trace(s).", iteration)
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=interval)
            except asyncio.TimeoutError:
                pass
    finally:
        for rt in runtimes.values():
            rt.shutdown()
        logger.info("Sample-app stopped cleanly after %d iterations.", iteration)


if __name__ == "__main__":
    cfg = SampleAppConfig()
    try:
        asyncio.run(run_generator(cfg))
    except KeyboardInterrupt:
        logger.info("Sample-app interrupted by keyboard.")
