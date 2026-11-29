"""Tests for Configuration Management & Validation."""

import pytest
from pydantic import ValidationError as PydanticValidationError

from app.core.config import Settings


def test_default_settings_instantiation():
    """Verify default settings instantiation and derived values."""
    settings = Settings()
    assert settings.app_name == "TraceLens"
    assert settings.env == "development"
    assert settings.api_port == 8000
    assert "postgresql+asyncpg://" in settings.database_url
    assert settings.is_development is True
    assert settings.is_production is False


def test_port_validation_range():
    """Verify that port validation rejects out-of-range port numbers."""
    with pytest.raises(PydanticValidationError):
        Settings(TRACELENS_API_PORT=99999)

    with pytest.raises(PydanticValidationError):
        Settings(TRACELENS_API_PORT=0)


def test_cors_origins_parsing():
    """Verify parsing of comma-separated string origins into list."""
    settings = Settings(TRACELENS_CORS_ORIGINS="http://localhost:3000, https://app.tracelens.internal")
    assert len(settings.cors_origins) == 2
    assert "http://localhost:3000" in settings.cors_origins
    assert "https://app.tracelens.internal" in settings.cors_origins


def test_production_constraints_enforcement():
    """Verify that production mode mandates secure secret key and debug=False."""
    # Fails if default dev secret key is used in production
    with pytest.raises(ValueError, match="TRACELENS_SECRET_KEY"):
        Settings(
            TRACELENS_ENV="production",
            TRACELENS_SECRET_KEY="dev-insecure-secret-key-change-in-production-min32chars",
        )

    # Fails if debug is True in production
    with pytest.raises(ValueError, match="TRACELENS_DEBUG"):
        Settings(
            TRACELENS_ENV="production",
            TRACELENS_SECRET_KEY="a-very-long-secure-random-production-key-here",
            TRACELENS_DEBUG=True,
        )

    # Succeeds with valid production settings
    prod_settings = Settings(
        TRACELENS_ENV="production",
        TRACELENS_SECRET_KEY="a-very-long-secure-random-production-key-here",
        TRACELENS_DEBUG=False,
    )
    assert prod_settings.is_production is True
