"""ClickHouse analytical telemetry client and query execution engine.

Supports:
- Safe parameterized queries against ClickHouse 24 LTS HTTP interface (port 8123).
- Durable batch inserts via JSONEachRow format.
- DDL schema initialization for telemetry_logs, telemetry_spans, and telemetry_metrics per TRD §5.2.
- Explicit DatabaseUnavailableError in production whenever ClickHouse is unreachable.
- Explicit in-memory fallback strictly for local development/test when ClickHouse is absent.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
import httpx

from app.core.config import get_settings
from app.core.errors import DatabaseUnavailableError

logger = logging.getLogger(__name__)


# Telemetry DDL Statements (TRD §5.2)
CLICKHOUSE_INIT_STATEMENTS = [
    """
    CREATE DATABASE IF NOT EXISTS tracelens
    """,
    """
    CREATE TABLE IF NOT EXISTS tracelens.telemetry_logs (
        timestamp DateTime64(6, 'UTC'),
        ingested_at DateTime64(6, 'UTC') DEFAULT now64(6),
        workspace_id UUID,
        project_id UUID,
        service_id UUID,
        service_name LowCardinality(String),
        severity_text LowCardinality(String),
        severity_number UInt8,
        body String,
        trace_id String,
        span_id String,
        attributes Map(String, String)
    ) ENGINE = MergeTree()
    PARTITION BY toYYYYMM(timestamp)
    ORDER BY (workspace_id, project_id, service_name, severity_text, timestamp)
    TTL timestamp + INTERVAL 30 DAY
    SETTINGS index_granularity = 8192
    """,
    """
    CREATE TABLE IF NOT EXISTS tracelens.telemetry_spans (
        timestamp DateTime64(6, 'UTC'),
        ingested_at DateTime64(6, 'UTC') DEFAULT now64(6),
        workspace_id UUID,
        project_id UUID,
        service_id UUID,
        service_name LowCardinality(String),
        trace_id String,
        span_id String,
        parent_span_id String,
        span_name String,
        duration_ns UInt64,
        status_code LowCardinality(String),
        attributes Map(String, String)
    ) ENGINE = MergeTree()
    PARTITION BY toYYYYMM(timestamp)
    ORDER BY (workspace_id, project_id, service_name, trace_id, timestamp)
    TTL timestamp + INTERVAL 30 DAY
    SETTINGS index_granularity = 8192
    """,
    """
    CREATE TABLE IF NOT EXISTS tracelens.telemetry_metrics (
        timestamp DateTime64(6, 'UTC'),
        ingested_at DateTime64(6, 'UTC') DEFAULT now64(6),
        workspace_id UUID,
        project_id UUID,
        service_id UUID,
        service_name LowCardinality(String),
        metric_name LowCardinality(String),
        metric_type LowCardinality(String),
        unit LowCardinality(String),
        value Float64,
        attributes Map(String, String)
    ) ENGINE = MergeTree()
    PARTITION BY toYYYYMM(timestamp)
    ORDER BY (workspace_id, project_id, service_name, metric_name, timestamp)
    TTL timestamp + INTERVAL 30 DAY
    SETTINGS index_granularity = 8192
    """,
]


def _json_default(obj: Any) -> Any:
    if isinstance(obj, datetime):
        return obj.strftime("%Y-%m-%d %H:%M:%S.%f")
    return str(obj)


class ClickHouseTelemetryClient:
    """Asynchronous HTTP Client for ClickHouse SQL execution, parameterized queries, and batch inserts."""

    def __init__(self, url: Optional[str] = None) -> None:
        self._explicit_url = url

        # In-memory buffer used strictly in non-production dev/test fallback
        self._in_memory_records: Dict[str, List[Dict[str, Any]]] = {
            "telemetry_logs": [],
            "telemetry_spans": [],
            "telemetry_metrics": [],
        }

    @property
    def url(self) -> str:
        if self._explicit_url:
            return self._explicit_url
        settings = get_settings()
        return f"http://{settings.clickhouse_host}:{settings.clickhouse_port}"

    @property
    def user(self) -> str:
        return get_settings().clickhouse_user

    @property
    def password(self) -> str:
        return get_settings().clickhouse_password

    @property
    def database(self) -> str:
        return get_settings().clickhouse_db

    @property
    def is_production(self) -> bool:
        return get_settings().is_production

    @property
    def env(self) -> str:
        return get_settings().env

    async def ping(self) -> Tuple[bool, float, str]:
        """Probe ClickHouse HTTP /ping endpoint."""
        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                res = await client.get(f"{self.url}/ping")
                latency = (time.perf_counter() - start) * 1000.0
                if res.status_code == 200:
                    return True, round(latency, 2), "Connected"
                return False, round(latency, 2), f"HTTP {res.status_code}"
        except Exception as exc:
            latency = (time.perf_counter() - start) * 1000.0
            return False, round(latency, 2), f"Unreachable ({type(exc).__name__})"

    async def execute(self, query: str, params: Optional[Dict[str, Any]] = None) -> str:
        """Execute a SQL statement against ClickHouse HTTP interface."""
        query_params = {f"param_{k}": str(v) for k, v in (params or {}).items()}
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                res = await client.post(
                    self.url,
                    params=query_params or None,
                    content=query.encode("utf-8"),
                    auth=(self.user, self.password),
                    headers={"Content-Type": "text/plain"},
                )
                if res.status_code >= 400:
                    logger.warning("ClickHouse HTTP query error [%s]: %s", res.status_code, res.text)
                    if self.is_production:
                        raise DatabaseUnavailableError(f"ClickHouse query error: HTTP {res.status_code}")
                return res.text
        except httpx.RequestError as exc:
            logger.info("ClickHouse not reachable at %s (%s).", self.url, type(exc).__name__)
            if self.is_production:
                raise DatabaseUnavailableError("Telemetry persistence store is currently unreachable.")
            return ""

    async def query_json(
        self,
        query: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> Optional[List[Dict[str, Any]]]:
        """Execute a parameterized SELECT query returning JSON rows, or None if unreachable in dev/test."""
        json_query = query.strip()
        if not json_query.endswith("FORMAT JSON"):
            json_query = f"{json_query} FORMAT JSON"

        query_params = {f"param_{k}": str(v) for k, v in (params or {}).items()}
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                res = await client.post(
                    self.url,
                    params=query_params or None,
                    content=json_query.encode("utf-8"),
                    auth=(self.user, self.password),
                    headers={"Content-Type": "text/plain"},
                )
                if res.status_code == 200:
                    data = res.json()
                    return data.get("data", [])
                logger.warning("ClickHouse query returned status %s: %s", res.status_code, res.text)
                if self.is_production:
                    raise DatabaseUnavailableError(f"ClickHouse query failed: HTTP {res.status_code}")
                return None
        except httpx.RequestError as exc:
            logger.info("ClickHouse query failed at %s (%s).", self.url, type(exc).__name__)
            if self.is_production:
                raise DatabaseUnavailableError("Telemetry persistence store is currently unreachable.")
            return None

    async def _insert_json_each_row(self, table: str, records: List[Dict[str, Any]]) -> int:
        """Write batch rows to ClickHouse using JSONEachRow; never silently use memory in production."""
        if not records:
            return 0

        ndjson = "\n".join(json.dumps(row, default=_json_default) for row in records)
        sql = f"INSERT INTO {self.database}.{table} FORMAT JSONEachRow\n{ndjson}"

        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                res = await client.post(
                    self.url,
                    content=sql.encode("utf-8"),
                    auth=(self.user, self.password),
                    headers={"Content-Type": "text/plain"},
                )
                if res.status_code < 400:
                    return len(records)
                logger.warning("ClickHouse insert error [%s]: %s", res.status_code, res.text)
                if self.is_production:
                    raise DatabaseUnavailableError(f"ClickHouse insert failed: HTTP {res.status_code}")
        except httpx.RequestError as exc:
            if self.is_production:
                raise DatabaseUnavailableError("Telemetry persistence store is currently unreachable.")
            logger.debug("ClickHouse unreachable during %s insert (%s); using dev/test memory buffer.", table, type(exc).__name__)

        # Only reached in non-production when ClickHouse is unavailable
        self._in_memory_records[table].extend(records)
        return len(records)

    async def init_schema(self) -> bool:
        """Run all DDL initialization statements."""
        for ddl in CLICKHOUSE_INIT_STATEMENTS:
            await self.execute(ddl.strip())
        return True

    async def insert_logs(self, records: List[Dict[str, Any]]) -> int:
        """Insert batch of log records."""
        return await self._insert_json_each_row("telemetry_logs", records)

    async def insert_spans(self, records: List[Dict[str, Any]]) -> int:
        """Insert batch of span records."""
        return await self._insert_json_each_row("telemetry_spans", records)

    async def insert_metrics(self, records: List[Dict[str, Any]]) -> int:
        """Insert batch of metric points."""
        return await self._insert_json_each_row("telemetry_metrics", records)

    def get_in_memory_records(self, table: str) -> List[Dict[str, Any]]:
        """Retrieve telemetry records stored in dev/test memory buffer (disabled in production)."""
        if self.is_production:
            return []
        return self._in_memory_records.get(table, [])


# Global client singleton
telemetry_client = ClickHouseTelemetryClient()
