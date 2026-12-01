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

    # --- Authentication (architecture §9.1) -------------------------------------------
    # WebAuthn relying-party identity. Passkeys are bound to this value: changing it
    # (e.g. a later domain migration) makes passkeys registered under the old value
    # unusable; recovery codes keep working (architecture §9.1.2).
    webauthn_rp_id: str = "localhost"
    webauthn_rp_name: str = "Scout"
    # Exact origins (scheme://host[:port]) allowed for WebAuthn ceremonies and for
    # state-changing browser requests.
    webauthn_origins: list[str] = Field(default_factory=lambda: ["http://localhost:8000"])
    webauthn_require_user_verification: bool = True
    # Secure cookies (and the __Host- prefix). Must be true in production; may be false
    # only for plain-http local development.
    session_cookie_secure: bool = True
    # Development-only sign-in shortcut (approved decision 6). Rejected in production.
    dev_auth_token: SecretStr | None = None
    # Argon2id cost for recovery-code hashes (production minimums enforced below).
    argon2_time_cost: int = Field(3, ge=1, le=10)
    argon2_memory_kib: int = Field(65536, ge=8, le=1048576)
    argon2_parallelism: int = Field(4, ge=1, le=16)

    # --- Live conversation stream (Phase 04.3, design A6) --------------------------------
    sse_heartbeat_seconds: float = Field(15.0, ge=0.05, le=60)
    sse_max_stream_seconds: float = Field(300.0, ge=0.1, le=3600)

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
        if self.environment is Environment.PRODUCTION:
            self._enforce_production_rules()
        if self.dev_auth_token is not None and len(self.dev_auth_token.get_secret_value()) < 32:
            raise ValueError("SCOUT_DEV_AUTH_TOKEN must be at least 32 characters")
        return self

    def _enforce_production_rules(self) -> None:
        if self.log_level == "DEBUG":
            raise ValueError("DEBUG logging is not allowed in production")
        if self.dev_auth_token is not None:
            raise ValueError(
                "SCOUT_DEV_AUTH_TOKEN (development sign-in shortcut) is not allowed in production"
            )
        if not self.session_cookie_secure:
            raise ValueError("SCOUT_SESSION_COOKIE_SECURE must be true in production")
        if self.webauthn_rp_id in {"localhost", "127.0.0.1", ""}:
            raise ValueError("SCOUT_WEBAUTHN_RP_ID must be set to the production host")
        origins = self.webauthn_origins
        if not origins or any(not o.startswith("https://") for o in origins):
            raise ValueError("SCOUT_WEBAUTHN_ORIGINS must be non-empty and https in production")
        if self.argon2_time_cost < 2 or self.argon2_memory_kib < 19456:
            raise ValueError("Argon2 parameters below the production minimum (t>=2, m>=19456 KiB)")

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
