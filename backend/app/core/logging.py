"""TraceLens Structured Logging & Secret Redaction Foundation.

Spec Reference: trd.md §13 & architecture.md §3
"""

from __future__ import annotations

import contextvars
import logging
import re
import sys
from typing import Any, Optional

try:
    from pythonjsonlogger import json as jsonlogger
except ImportError:
    from pythonjsonlogger import jsonlogger

# Context variable storing the current request ID across asynchronous call chains
request_id_ctx_var: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "request_id", default=None
)


def get_current_request_id() -> Optional[str]:
    """Retrieve the active request ID from context."""
    return request_id_ctx_var.get()


def set_current_request_id(request_id: Optional[str]) -> contextvars.Token[Optional[str]]:
    """Bind a request ID to the current asynchronous context."""
    return request_id_ctx_var.set(request_id)


class SecretMaskingFilter(logging.Filter):
    """Filter to scrub potential credentials and sensitive tokens from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        # Attach active request ID to log record
        record.request_id = get_current_request_id() or "-"

        # Scrub sensitive patterns from message if it's a string
        if isinstance(record.msg, str):
            record.msg = re.sub(
                r'(?i)(password|secret|api_key|token|access_token|authorization)(["\']?\s*[:=]\s*["\']?)([^"\'\s,;]+)(["\']?)',
                r'\1\2***REDACTED***\4',
                record.msg,
            )
            record.msg = re.sub(
                r'(?i)(bearer\s+)[a-zA-Z0-9_\-\.]{10,}',
                r'\1***REDACTED***',
                record.msg,
            )
            record.msg = re.sub(
                r'(?i)(postgres(?:ql)?:\/\/[^:]+:)[^@]+(@)',
                r'\1***REDACTED***\2',
                record.msg,
            )

        # Scrub arguments if provided
        if record.args:
            if isinstance(record.args, dict):
                scrubbed_args = {}
                for k, v in record.args.items():
                    if any(secret_term in str(k).lower() for secret_term in ("pass", "secret", "token", "key")):
                        scrubbed_args[k] = "***REDACTED***"
                    else:
                        scrubbed_args[k] = v
                record.args = scrubbed_args

        return True


class TraceLensConsoleFormatter(logging.Formatter):
    """Human-readable console formatter displaying timestamp, level, request_id, and message."""

    def format(self, record: logging.LogRecord) -> str:
        req_id = getattr(record, "request_id", "-")
        record.req_id_display = f"[{req_id[:8]}]" if req_id and req_id != "-" else ""
        return super().format(record)


def setup_logging(
    log_level: str = "INFO",
    log_format: str = "console",
) -> None:
    """Initialize application-wide logging configuration."""
    root_logger = logging.getLogger()
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)
    root_logger.setLevel(numeric_level)

    # Remove existing handlers to prevent duplicate lines
    root_logger.handlers.clear()

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(numeric_level)
    handler.addFilter(SecretMaskingFilter())

    if log_format.lower() == "json":
        formatter = jsonlogger.JsonFormatter(
            fmt="%(asctime)s %(levelname)s %(name)s %(request_id)s %(message)s",
            rename_fields={"levelname": "level", "asctime": "timestamp"},
        )
    else:
        formatter = TraceLensConsoleFormatter(
            fmt="%(asctime)s | %(levelname)-7s | %(name)s %(req_id_display)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

    handler.setFormatter(formatter)
    root_logger.addHandler(handler)

    # Suppress verbose noise from third-party libraries
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """Retrieve a named logger instance configured with TraceLens standards."""
    return logging.getLogger(name)
