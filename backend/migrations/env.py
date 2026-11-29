"""Alembic environment configuration for TraceLens.

Handles async database migrations with SQLAlchemy 2.0 and asyncpg / aiosqlite.
Loads configuration from app.core.config.get_settings() and ORM metadata from app.models.
"""

import asyncio
from logging.config import fileConfig
import os
import sys

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

# Ensure backend directory is in path
current_dir = os.path.dirname(os.path.abspath(__file__))
backend_dir = os.path.dirname(current_dir)
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

# Import application settings and metadata
from app.core.config import get_settings
from app.models import Base

# Alembic Config object
config = context.config

# Interpret the config file for Python logging
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Set target metadata for 'autogenerate' support
target_metadata = Base.metadata

# Dynamic database URL resolution
def get_url() -> str:
    """Retrieve database URL from app settings or environment."""
    # Allow override via alembic -x db_url=... or alembic.ini
    cmd_url = config.get_main_option("sqlalchemy.url")
    settings = get_settings()
    env_url = getattr(settings, "DATABASE_URL", None) or os.getenv("DATABASE_URL")
    if env_url:
        return env_url
    return cmd_url or "postgresql+asyncpg://tracelens:tracelens_dev@localhost:5432/tracelens"


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    Configures the context with just a URL and not an Engine.
    Calls to context.execute() emit the given string to the script output.
    """
    url = get_url()
    # For offline migrations with asyncpg url, convert to sync driver for dialect inspection if needed
    offline_url = url.replace("postgresql+asyncpg://", "postgresql://")
    context.configure(
        url=offline_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """Execute migrations within an active database connection."""
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        render_as_batch=True,  # Enables SQLite batch mode when testing
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Run migrations in 'online' mode with an async Engine."""
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = get_url()

    connectable = async_engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
