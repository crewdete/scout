"""Shared test fixtures.

Database tests use the URL in ``SCOUT_TEST_DATABASE_URL`` and are skipped with a
clear reason when it is unset. Tests never use production data, never call the
Claude API, and (via pytest-socket) cannot open network connections except to
the local database.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor

import pytest
from alembic import command

from scout.config import Environment, Settings
from scout.db import alembic_config

# Port 1 on localhost: connection is refused immediately (used for "unreachable" tests).
UNREACHABLE_DB_URL = "postgresql://scout:not-a-real-secret@127.0.0.1:1/nowhere"


def make_settings(database_url: str, **overrides: object) -> Settings:
    """Settings built only from explicit values (ignores .env and SCOUT_* env)."""
    values: dict[str, object] = {
        "database_url": database_url,
        "environment": Environment.TEST,
        "db_connect_timeout_seconds": 2.0,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[call-arg, arg-type]


@pytest.fixture(scope="session")
def test_database_url() -> str:
    url = os.environ.get("SCOUT_TEST_DATABASE_URL")
    if not url:
        if os.environ.get("CI"):
            # In CI, database tests must run; a silent skip would hide a broken setup.
            pytest.fail("SCOUT_TEST_DATABASE_URL must be set in CI")
        pytest.skip("SCOUT_TEST_DATABASE_URL is not set; see backend/README.md")
    return url


@pytest.fixture(scope="session")
def test_settings(test_database_url: str) -> Settings:
    return make_settings(test_database_url)


class Migrations:
    """Run Alembic commands against the test database.

    The Alembic environment drives an async engine with ``asyncio.run``, which cannot
    be called from inside a running event loop (async tests). Commands therefore run
    in a short-lived worker thread, which works from both sync and async tests.
    """

    def __init__(self, settings: Settings) -> None:
        self._cfg = alembic_config(settings.sqlalchemy_url)

    def _run(self, fn: Callable[..., None], revision: str) -> None:
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(fn, self._cfg, revision).result()

    def upgrade(self, revision: str = "head") -> None:
        self._run(command.upgrade, revision)

    def downgrade(self, revision: str = "base") -> None:
        self._run(command.downgrade, revision)


@pytest.fixture(scope="session")
def migrations(test_settings: Settings) -> Migrations:
    return Migrations(test_settings)


@pytest.fixture
def migrated_db(migrations: Migrations) -> Iterator[Migrations]:
    """Database at the migration head for the duration of a test."""
    migrations.upgrade("head")
    yield migrations
    migrations.upgrade("head")
