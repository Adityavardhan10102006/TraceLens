"""Tests for Alembic migration cycle and schema verification."""

import pytest
from alembic import command
from alembic.config import Config


def test_alembic_upgrade_and_downgrade():
    """Verify that Alembic migrations apply cleanly to head and revert to base without error."""
    cfg = Config("backend/alembic.ini")
    cfg.set_main_option("sqlalchemy.url", "sqlite+aiosqlite:///:memory:")
    cfg.set_main_option("script_location", "backend/migrations")

    # Run upgrade to head
    command.upgrade(cfg, "head")

    # Run downgrade back to base
    command.downgrade(cfg, "base")

    # Re-apply to head to ensure re-entrancy
    command.upgrade(cfg, "head")
