"""TraceLens FastAPI Application Factory & Main Entrypoint.

Spec Reference: architecture.md §2, §3 & trd.md §2, §6
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncGenerator, Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.alerts import router as alerts_router
from app.api.auth import router as auth_router
from app.api.health import router as health_router
from app.api.incidents import router as incidents_router
from app.api.ingest import router as ingest_router
from app.api.ingestion_keys import router as ingestion_keys_router
from app.api.investigations import router as investigations_router
from app.api.middleware import RequestTrackingMiddleware
from app.api.queries import router as queries_router
from app.api.runbooks import router as runbooks_router
from app.api.workspaces import router as workspaces_router
from app.core.config import Settings, get_settings
from app.core.errors import register_error_handlers
from app.core.logging import get_logger, setup_logging

logger = get_logger("tracelens.server")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan manager handling startup diagnostics and clean shutdown."""
    settings: Settings = app.state.settings

    # 1. Startup: Initialize logging and emit startup diagnostics
    setup_logging(
        log_level=settings.log_level,
        log_format=settings.log_format,
    )

    logger.info(
        "TraceLens API starting up [Env: %s, Debug: %s, Version: %s, Ingestion Max: %s bytes]",
        settings.env,
        settings.debug,
        app.version,
        settings.ingestion_max_body_bytes,
    )
    logger.info("CORS origins configured: %s", settings.cors_origins)

    yield

    # 2. Shutdown: Clean up resources
    logger.info("TraceLens API shutting down cleanly.")


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    """Create and configure a production-ready FastAPI application instance."""
    app_settings = settings or get_settings()

    app = FastAPI(
        title=app_settings.app_name,
        description="Self-hosted observability platform with AI-powered, evidence-grounded incident investigation.",
        version="0.1.0",
        docs_url="/docs" if not app_settings.is_production else None,
        redoc_url="/redoc" if not app_settings.is_production else None,
        openapi_url="/openapi.json" if not app_settings.is_production else None,
        lifespan=lifespan,
    )

    # Store settings in application state
    app.state.settings = app_settings

    # 1. Register Middlewares (Order: Outer to Inner)
    app.add_middleware(RequestTrackingMiddleware)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID", "X-Response-Time-Ms"],
    )

    # 2. Register Error Handlers
    register_error_handlers(app)

    # 3. Mount Routers
    app.include_router(health_router)
    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(workspaces_router, prefix="/api/v1")
    app.include_router(ingestion_keys_router, prefix="/api/v1")
    app.include_router(ingest_router, prefix="/api/v1")
    app.include_router(queries_router, prefix="/api/v1")
    app.include_router(alerts_router, prefix="/api/v1")
    app.include_router(incidents_router, prefix="/api/v1")
    app.include_router(runbooks_router, prefix="/api/v1")
    app.include_router(investigations_router, prefix="/api/v1")

    # 4. Root Welcome Route
    @app.get("/", tags=["Root"])
    async def root_index() -> dict:
        return {
            "name": app_settings.app_name,
            "version": "0.1.0",
            "environment": app_settings.env,
            "status": "online",
            "documentation": "/docs" if not app_settings.is_production else "disabled in production",
        }

    return app


# Default ASGI application instance
app = create_app()


if __name__ == "__main__":
    import uvicorn

    config = get_settings()
    uvicorn.run(
        "app.main:app",
        host=config.api_host,
        port=config.api_port,
        reload=config.is_development,
        log_level=config.log_level.lower(),
    )
