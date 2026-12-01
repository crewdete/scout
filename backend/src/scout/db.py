"""PostgreSQL connectivity (architecture §2.1).

The application uses SQLAlchemy 2 (async) over asyncpg. Domain tables arrive in
later phases; this module provides the engine, sessions and the readiness checks
used by the health endpoint.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path

from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from scout.config import Settings

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def create_engine(settings: Settings) -> AsyncEngine:
    return create_async_engine(
        settings.sqlalchemy_url,
        pool_size=settings.db_pool_size,
        pool_pre_ping=True,
        connect_args={"timeout": settings.db_connect_timeout_seconds},
    )


def create_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


async def session_scope(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    async with sessionmaker() as session:
        yield session


def alembic_config(database_url: str | None = None) -> AlembicConfig:
    """Alembic configuration that works from any working directory."""
    cfg = AlembicConfig()
    cfg.set_main_option("script_location", str(MIGRATIONS_DIR))
    if database_url is not None:
        # '%' must be escaped for ConfigParser interpolation.
        cfg.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    return cfg


def expected_migration_heads() -> set[str]:
    return set(ScriptDirectory.from_config(alembic_config()).get_heads())


@dataclass(frozen=True)
class DatabaseStatus:
    reachable: bool
    migrations_current: bool
    current_revisions: frozenset[str]
    expected_revisions: frozenset[str]
    error: str | None = None


async def check_database(engine: AsyncEngine) -> DatabaseStatus:
    """Readiness: the DB answers and its schema is at the expected migration head.

    Error messages are generic so no connection details leak through the API.
    """
    expected = frozenset(expected_migration_heads())
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
            has_version_table = (
                await conn.execute(text("SELECT to_regclass('public.alembic_version') IS NOT NULL"))
            ).scalar_one()
            current: frozenset[str] = frozenset()
            if has_version_table:
                rows = await conn.execute(text("SELECT version_num FROM alembic_version"))
                current = frozenset(r[0] for r in rows)
    except Exception as exc:  # any failure means "not reachable"
        return DatabaseStatus(
            reachable=False,
            migrations_current=False,
            current_revisions=frozenset(),
            expected_revisions=expected,
            error=type(exc).__name__,
        )
    return DatabaseStatus(
        reachable=True,
        migrations_current=current == expected,
        current_revisions=current,
        expected_revisions=expected,
    )
