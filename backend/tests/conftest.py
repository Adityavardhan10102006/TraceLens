"""TraceLens Pytest Configuration & Test Fixtures.

Spec Reference: trd.md §14
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Generator

import pytest
from starlette.testclient import TestClient

# Ensure backend directory is in sys.path
backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from app.core.config import Settings
from app.main import create_app


@pytest.fixture(scope="session")
def test_settings() -> Settings:
    """Fixture providing isolated, predictable test configuration."""
    return Settings(
        TRACELENS_ENV="test",
        TRACELENS_DEBUG=True,
        TRACELENS_APP_NAME="TraceLens Test",
        TRACELENS_SECRET_KEY="test-secret-key-at-least-32-chars-long!",
        TRACELENS_CORS_ORIGINS=["http://testserver"],
        TRACELENS_LOG_LEVEL="DEBUG",
        TRACELENS_LOG_FORMAT="console",
        DATABASE_URL="postgresql+asyncpg://tracelens:test@localhost:5432/tracelens_test",
        CLICKHOUSE_HOST="localhost",
        CLICKHOUSE_PORT=8123,
        REDIS_URL="redis://localhost:6379/1",
        TRACELENS_AI_ENABLED=False,
    )


@pytest.fixture
def client(test_settings: Settings) -> Generator[TestClient, None, None]:
    """TestClient fixture with test settings applied."""
    app = create_app(settings=test_settings)
    with TestClient(app, base_url="http://testserver") as test_client:
        yield test_client
