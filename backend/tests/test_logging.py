"""Tests for Logging, Request ID Context, and Secret Masking."""

import logging
from app.core.logging import SecretMaskingFilter, get_current_request_id, set_current_request_id


def test_secret_masking_filter():
    """Verify that sensitive patterns are scrubbed from log messages."""
    log_filter = SecretMaskingFilter()

    # Test password scrubbing
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname="",
        lineno=0,
        msg="User login attempted with password=super_secret_123 in database",
        args=(),
        exc_info=None,
    )
    log_filter.filter(record)
    assert "super_secret_123" not in record.msg
    assert "password=***REDACTED***" in record.msg

    # Test bearer token scrubbing
    bearer_record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname="",
        lineno=0,
        msg="Auth header received: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9",
        args=(),
        exc_info=None,
    )
    log_filter.filter(bearer_record)
    assert "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9" not in bearer_record.msg


def test_request_id_context_binding():
    """Verify context variable request_id binding and unbinding."""
    assert get_current_request_id() is None

    token = set_current_request_id("req-uuid-456")
    assert get_current_request_id() == "req-uuid-456"

    # Log record receives context request ID
    log_filter = SecretMaskingFilter()
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname="",
        lineno=0,
        msg="Processing transaction",
        args=(),
        exc_info=None,
    )
    log_filter.filter(record)
    assert record.request_id == "req-uuid-456"

    set_current_request_id(None)
