"""Environment-based configuration (architecture §9.2, §9.6).

All settings come from environment variables prefixed ``SCOUT_`` (a local ``.env``
file is read only outside production). Secrets are ``SecretStr`` so they never
appear in ``repr``/``str`` output or logs.
"""

from __future__ import annotations

import os
from enum import StrEnum
from functools import lru_cache
from typing import Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


_ASYNC_DRIVER_PREFIX = "postgresql+asyncpg://"


def normalize_database_url(raw: str) -> str:
    """Return a SQLAlchemy asyncpg URL for a Postgres connection string.

    Managed providers (e.g. Render) hand out ``postgres://`` or ``postgresql://``
    URLs; the application always talks to Postgres through asyncpg.
    """
    url = raw.strip()
    for prefix in (
        "postgres://",
        "postgresql://",
        "postgresql+psycopg://",
        "postgresql+psycopg2://",
    ):
        if url.startswith(prefix):
            return _ASYNC_DRIVER_PREFIX + url[len(prefix) :]
    if url.startswith(_ASYNC_DRIVER_PREFIX):
        return url
    raise ValueError("database URL must be a PostgreSQL connection string")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SCOUT_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    environment: Environment = Environment.DEVELOPMENT
    database_url: SecretStr = Field(
        ...,
        description="PostgreSQL connection string; secret because it contains credentials.",
    )
    db_pool_size: int = Field(5, ge=1, le=50)
    db_connect_timeout_seconds: float = Field(5.0, gt=0, le=60)
    log_level: str = "INFO"

    # Architecture §9.6: live fetching from listing sources is disabled by default
    # and cannot be enabled before the source registry + legal-review gate exists.
    sources_live_fetch_enabled: bool = False

    @field_validator("database_url", mode="after")
    @classmethod
    def _normalize_db_url(cls, value: SecretStr) -> SecretStr:
        return SecretStr(normalize_database_url(value.get_secret_value()))

    @field_validator("log_level")
    @classmethod
    def _upper_log_level(cls, value: str) -> str:
        level = value.upper()
        if level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError(f"unsupported log level: {value}")
        return level

    @model_validator(mode="after")
    def _enforce_safety_rules(self) -> Self:
        if self.sources_live_fetch_enabled:
            raise ValueError(
                "SCOUT_SOURCES_LIVE_FETCH_ENABLED cannot be true: live collection from listing "
                "sources requires the source registry and a recorded legal review "
                "(SCOUT_SPEC §10A, architecture §9.6), which do not exist yet."
            )
        if self.environment is Environment.PRODUCTION and self.log_level == "DEBUG":
            raise ValueError("DEBUG logging is not allowed in production")
        return self

    @property
    def is_production(self) -> bool:
        return self.environment is Environment.PRODUCTION

    @property
    def sqlalchemy_url(self) -> str:
        """The full connection URL. Only pass it to the engine; never log it."""
        return self.database_url.get_secret_value()


def load_settings() -> Settings:
    """Build settings from the environment.

    In production the ``.env`` file is ignored so that only the platform's secret
    store supplies values.
    """
    if os.environ.get("SCOUT_ENVIRONMENT", "").lower() == Environment.PRODUCTION.value:
        return Settings(_env_file=None)
    return Settings()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()
