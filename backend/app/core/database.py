"""TraceLens Database Engine & Session Lifecycle Management.

Spec Reference: architecture.md §3, §4.3 & trd.md §2, §5.1
"""

from __future__ import annotations

import time
import uuid
from typing import Any, AsyncGenerator, Optional

from sqlalchemy import CHAR, JSON, TypeDecorator, text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger("tracelens.database")


class GUID(TypeDecorator):
    """Platform-independent GUID/UUID type.

    Uses PostgreSQL's native UUID type, otherwise uses CHAR(36) for SQLite / tests.
    """

    impl = CHAR
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(PG_UUID(as_uuid=True))
        else:
            return dialect.type_descriptor(CHAR(36))

    def process_bind_param(self, value, dialect):
        if value is None:
            return value
        elif dialect.name == "postgresql":
            return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))
        else:
            return str(value)

    def process_result_value(self, value, dialect):
        if value is None:
            return value
        if isinstance(value, uuid.UUID):
            return value
        return uuid.UUID(str(value))


class JSONType(TypeDecorator):
    """Platform-independent JSON type.

    Uses PostgreSQL's JSONB for indexing and performance, JSON for SQLite.
    """

    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(JSONB)
        else:
            return dialect.type_descriptor(JSON)


class Base(DeclarativeBase):
    """Declarative base class for all TraceLens ORM models."""

    type_annotation_map = {
        uuid.UUID: GUID,
        dict[str, Any]: JSONType,
    }


_engine: Optional[AsyncEngine] = None
_sessionmaker: Optional[async_sessionmaker[AsyncSession]] = None


def get_async_engine(settings: Optional[Settings] = None) -> AsyncEngine:
    """Retrieve or create the singleton asynchronous SQLAlchemy engine."""
    global _engine
    if _engine is None:
        cfg = settings or get_settings()
        url = cfg.database_url

        # Configure engine options
        engine_kwargs: dict[str, Any] = {
            "echo": cfg.debug,
            "future": True,
        }

        # Connection pooling parameters for non-SQLite databases
        if "sqlite" not in url:
            engine_kwargs.update({
                "pool_size": 10,
                "max_overflow": 20,
                "pool_pre_ping": True,
                "pool_recycle": 1800,
            })

        _engine = create_async_engine(url, **engine_kwargs)
        logger.info("Initialized database async engine for '%s'", url.split("@")[-1] if "@" in url else url)

    return _engine


def get_async_sessionmaker(settings: Optional[Settings] = None) -> async_sessionmaker[AsyncSession]:
    """Retrieve or create the singleton sessionmaker."""
    global _sessionmaker
    if _sessionmaker is None:
        engine = get_async_engine(settings)
        _sessionmaker = async_sessionmaker(
            bind=engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
    return _sessionmaker


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding an asynchronous database session.

    Guarantees clean commit on completion or rollback on unhandled exceptions.
    """
    session_factory = get_async_sessionmaker()
    async with session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def check_database_health(settings: Optional[Settings] = None) -> dict[str, Any]:
    """Check connectivity to PostgreSQL by executing a simple query."""
    engine = get_async_engine(settings)
    start = time.perf_counter()
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        latency_ms = (time.perf_counter() - start) * 1000.0
        return {
            "status": "healthy",
            "message": "Connected",
            "latency_ms": round(latency_ms, 2),
        }
    except Exception as exc:
        return {
            "status": "unhealthy",
            "message": f"Connection error: {str(exc).splitlines()[0]}",
            "latency_ms": None,
        }


async def close_database_connections() -> None:
    """Dispose of engine connection pool on application shutdown."""
    global _engine, _sessionmaker
    if _engine is not None:
        await _engine.dispose()
        _engine = None
        _sessionmaker = None
        logger.info("Disposed of database engine connection pool.")
