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


# --------------------------------------------------------------------------- auth
# Fixtures for Phase 04.2 tests. Argon2 cost is lowered here only; production
# minimums are enforced by Settings validation.

import asyncio  # noqa: E402
from dataclasses import dataclass, field  # noqa: E402
from datetime import UTC, datetime, timedelta  # noqa: E402
from typing import Any  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from scout.api.app import create_app  # noqa: E402
from scout.auth.secrets import RecoveryCodeHasher  # noqa: E402
from scout.auth.service import AuthService, IssuedSetupToken  # noqa: E402
from scout.auth.sessions import csrf_cookie_name  # noqa: E402
from scout.db import create_engine, create_sessionmaker  # noqa: E402

ORIGIN = "https://localhost:8443"
RP_ID = "localhost"


@dataclass
class FakeClock:
    current: datetime = field(default_factory=lambda: datetime(2026, 12, 1, 12, 0, tzinfo=UTC))

    def now(self) -> datetime:
        return self.current

    def advance(self, **kwargs: float) -> None:
        self.current += timedelta(**kwargs)


def auth_settings_for(database_url: str, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "webauthn_rp_id": RP_ID,
        "webauthn_origins": [ORIGIN],
        "argon2_time_cost": 1,
        "argon2_memory_kib": 1024,
        "argon2_parallelism": 1,
    }
    values.update(overrides)
    return make_settings(database_url, **values)


def run_async(coro_factory: Callable[[], Any]) -> Any:
    """Run a coroutine in a worker thread with its own event loop."""
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(lambda: asyncio.run(coro_factory())).result()


def sql(settings: Settings, statement: str, params: dict[str, Any] | None = None) -> list[Any]:
    async def _go() -> list[Any]:
        engine = create_engine(settings)
        try:
            async with engine.begin() as conn:
                result = await conn.execute(text(statement), params or {})
                return list(result.fetchall()) if result.returns_rows else []
        finally:
            await engine.dispose()

    rows: list[Any] = run_async(_go)
    return rows


def issue_setup_token(
    settings: Settings, clock: FakeClock, purpose: str, **kwargs: Any
) -> IssuedSetupToken:
    async def _go() -> IssuedSetupToken:
        engine = create_engine(settings)
        try:
            async with create_sessionmaker(engine)() as db:
                svc = AuthService(db, settings, clock, RecoveryCodeHasher(settings))
                return await svc.issue_setup_token(purpose=purpose, issued_by="test", **kwargs)
        finally:
            await engine.dispose()

    issued: IssuedSetupToken = run_async(_go)
    return issued


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def auth_settings(test_database_url: str) -> Settings:
    return auth_settings_for(test_database_url)


@pytest.fixture
def fresh_db(migrations: Migrations) -> Iterator[Migrations]:
    """Recreate all application tables (append-only tables can't be truncated)."""
    migrations.upgrade("head")
    migrations.downgrade("0001_required_extensions")
    migrations.upgrade("head")
    yield migrations


def make_client(settings: Settings, clock: FakeClock) -> TestClient:
    return TestClient(create_app(settings, clock=clock), base_url="https://testserver")


def csrf_headers(client: TestClient, settings: Settings) -> dict[str, str]:
    token = client.cookies.get(csrf_cookie_name(settings))
    return {"X-CSRF-Token": token} if token else {}


@pytest.fixture
def auth_client(
    fresh_db: Migrations, auth_settings: Settings, clock: FakeClock
) -> Iterator[TestClient]:
    with make_client(auth_settings, clock) as client:
        yield client
