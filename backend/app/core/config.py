"""TraceLens Core Configuration Management.

Spec Reference: trd.md §2, §6 & architecture.md §3
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any, List, Literal

from dotenv import load_dotenv
from pydantic import BaseModel, Field, field_validator, model_validator


# Search and load .env from repository root or current directory
def _load_env_files() -> None:
    current_dir = Path.cwd()
    env_paths = [
        current_dir / ".env",
        current_dir.parent / ".env",
        current_dir.parent.parent / ".env",
        Path(__file__).resolve().parent.parent.parent.parent / ".env",
    ]
    for env_path in env_paths:
        if env_path.is_file():
            load_dotenv(dotenv_path=env_path, override=False)
            break


_load_env_files()


class Settings(BaseModel):
    """Centralized application settings with strict validation."""

    # 1. Application & Environment
    env: Literal["development", "staging", "production", "test"] = Field(
        default="development", alias="TRACELENS_ENV"
    )
    debug: bool = Field(default=False, alias="TRACELENS_DEBUG")
    app_name: str = Field(default="TraceLens", alias="TRACELENS_APP_NAME")
    api_v1_prefix: str = Field(default="/api/v1", alias="TRACELENS_API_V1_PREFIX")
    api_host: str = Field(default="0.0.0.0", alias="TRACELENS_API_HOST")
    api_port: int = Field(default=8000, alias="TRACELENS_API_PORT")

    # Cryptographic Secret Key
    secret_key: str = Field(
        default="dev-insecure-secret-key-change-in-production-min32chars",
        alias="TRACELENS_SECRET_KEY",
    )

    # CORS Origins
    cors_origins: List[str] = Field(
        default=["http://localhost:3000", "http://127.0.0.1:3000"],
        alias="TRACELENS_CORS_ORIGINS",
    )

    # 2. Logging
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(
        default="INFO", alias="TRACELENS_LOG_LEVEL"
    )
    log_format: Literal["console", "json"] = Field(
        default="console", alias="TRACELENS_LOG_FORMAT"
    )

    # 3. PostgreSQL
    postgres_host: str = Field(default="localhost", alias="POSTGRES_HOST")
    postgres_port: int = Field(default=5432, alias="POSTGRES_PORT")
    postgres_db: str = Field(default="tracelens", alias="POSTGRES_DB")
    postgres_user: str = Field(default="tracelens", alias="POSTGRES_USER")
    postgres_password: str = Field(
        default="tracelens_dev_password", alias="POSTGRES_PASSWORD"
    )
    database_url: str = Field(
        default="",
        alias="DATABASE_URL",
    )

    # 4. ClickHouse
    clickhouse_host: str = Field(default="localhost", alias="CLICKHOUSE_HOST")
    clickhouse_port: int = Field(default=8123, alias="CLICKHOUSE_PORT")
    clickhouse_native_port: int = Field(default=9000, alias="CLICKHOUSE_NATIVE_PORT")
    clickhouse_db: str = Field(default="tracelens", alias="CLICKHOUSE_DB")
    clickhouse_user: str = Field(default="default", alias="CLICKHOUSE_USER")
    clickhouse_password: str = Field(default="", alias="CLICKHOUSE_PASSWORD")
    clickhouse_secure: bool = Field(default=False, alias="CLICKHOUSE_SECURE")

    # 5. Redis
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")

    # 6. OpenTelemetry & Ingestion Limits
    ingestion_max_body_bytes: int = Field(
        default=10485760, alias="TRACELENS_INGESTION_MAX_BODY_BYTES"
    )
    ingestion_rate_limit: int = Field(
        default=1200, alias="TRACELENS_INGESTION_RATE_LIMIT"
    )

    # 7. AI Investigation (Optional)
    ai_enabled: bool = Field(default=False, alias="TRACELENS_AI_ENABLED")
    ai_provider: str = Field(default="mock", alias="TRACELENS_AI_PROVIDER")
    ai_api_key: str = Field(default="", alias="TRACELENS_AI_API_KEY")
    ai_model: str = Field(default="mock-model", alias="TRACELENS_AI_MODEL")
    ai_timeout_seconds: int = Field(default=60, alias="TRACELENS_AI_TIMEOUT_SECONDS")

    model_config = {
        "populate_by_name": True,
        "extra": "ignore",
    }

    @field_validator("api_port", "postgres_port", "clickhouse_port", mode="before")
    @classmethod
    def validate_port_range(cls, v: Any) -> int:
        port = int(v)
        if not (1 <= port <= 65535):
            raise ValueError(f"Port must be between 1 and 65535, got {port}")
        return port

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: Any) -> List[str]:
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        if isinstance(v, list):
            return [str(origin).strip() for origin in v if str(origin).strip()]
        return ["http://localhost:3000"]

    @model_validator(mode="after")
    def validate_production_constraints(self) -> Settings:
        # Construct database_url if not provided explicitly
        if not self.database_url:
            self.database_url = (
                f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}@"
                f"{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
            )

        # Enforce secure configuration in production
        if self.env == "production":
            if (
                not self.secret_key
                or self.secret_key
                == "dev-insecure-secret-key-change-in-production-min32chars"
                or len(self.secret_key) < 32
            ):
                raise ValueError(
                    "TRACELENS_SECRET_KEY must be a secure random string of at least 32 characters in production."
                )
            if self.debug:
                raise ValueError("TRACELENS_DEBUG must be False in production.")

        return self

    @property
    def is_production(self) -> bool:
        return self.env == "production"

    @property
    def is_development(self) -> bool:
        return self.env == "development"

    @property
    def is_test(self) -> bool:
        return self.env == "test"


def load_settings_from_env() -> Settings:
    """Build Settings populated from system environment variables."""
    raw_env = dict(os.environ)
    return Settings(**raw_env)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached singleton accessor for application settings."""
    return load_settings_from_env()
