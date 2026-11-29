"""Tests for Application Exceptions & Error Envelope Formats."""

import pytest
from starlette.testclient import TestClient

from app.core.config import Settings
from app.core.errors import (
    AppException,
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    DatabaseUnavailableError,
    NotFoundError,
    ValidationError,
)
from app.main import create_app


def test_exception_properties():
    """Verify standard attributes on custom exception hierarchy."""
    val_err = ValidationError("Field missing", details={"field": "username"})
    assert val_err.status_code == 422
    assert val_err.code == "VALIDATION_ERROR"
    assert val_err.details == {"field": "username"}

    auth_err = AuthenticationError()
    assert auth_err.status_code == 401
    assert auth_err.code == "UNAUTHORIZED"

    not_found = NotFoundError("Project", "proj-123")
    assert not_found.status_code == 404
    assert not_found.code == "NOT_FOUND"


def test_error_envelope_response():
    """Verify that exceptions thrown within routes serialize to standard TRD §6 error envelope."""
    test_settings = Settings(
        TRACELENS_ENV="test",
        TRACELENS_SECRET_KEY="test-key-at-least-32-chars-long!",
    )
    app = create_app(settings=test_settings)

    @app.get("/test/custom-error")
    def trigger_custom_error():
        raise ConflictError("Service with this name already exists in project.")

    with TestClient(app) as client:
        response = client.get("/test/custom-error", headers={"X-Request-ID": "custom-req-id-123"})
        assert response.status_code == 409
        body = response.json()

        # Check standard TRD §6 envelope structure
        assert "error" in body
        assert "meta" in body
        assert body["error"]["code"] == "CONFLICT"
        assert body["error"]["message"] == "Service with this name already exists in project."
        assert body["meta"]["request_id"] == "custom-req-id-123"
        assert "timestamp" in body["meta"]


def test_404_not_found_handling(client: TestClient):
    """Verify that unmapped routes return standard envelope."""
    response = client.get("/non-existent-route")
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "NOT_FOUND"
    assert "meta" in body
