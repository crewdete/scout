from __future__ import annotations

import importlib.util

import pytest
from sqlalchemy import text

from scout.config import Settings
from scout.db import MIGRATIONS_DIR, check_database, create_engine, expected_migration_heads
from tests.conftest import Migrations


def _load_extension_migration():  # type: ignore[no-untyped-def]
    path = MIGRATIONS_DIR / "versions" / "0001_required_extensions.py"
    spec = importlib.util.spec_from_file_location("migration_0001", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_single_linear_migration_head() -> None:
    assert expected_migration_heads() == {"0003_conversation"}


def test_required_extensions_match_verified_render_support() -> None:
    # Architecture §9.5.1: the extensions verified as supported on Render Postgres 13+.
    assert set(_load_extension_migration().REQUIRED_EXTENSIONS) == {
        "postgis",
        "pg_trgm",
        "unaccent",
        "fuzzystrmatch",
        "btree_gist",
        "pgcrypto",
    }


async def _installed_extensions(settings: Settings) -> set[str]:
    engine = create_engine(settings)
    try:
        async with engine.connect() as conn:
            rows = await conn.execute(text("SELECT extname FROM pg_extension"))
            return {r[0] for r in rows}
    finally:
        await engine.dispose()


@pytest.mark.db
async def test_upgrade_installs_required_extensions(
    migrated_db: Migrations, test_settings: Settings
) -> None:
    installed = await _installed_extensions(test_settings)
    expected = set(_load_extension_migration().REQUIRED_EXTENSIONS)
    assert expected <= installed


@pytest.mark.db
async def test_postgis_and_trigram_functions_work(
    migrated_db: Migrations, test_settings: Settings
) -> None:
    engine = create_engine(test_settings)
    try:
        async with engine.connect() as conn:
            # Two points ~111 m apart (0.001 degrees of latitude) in Copacabana.
            distance = (
                await conn.execute(
                    text(
                        "SELECT ST_Distance("
                        "ST_SetSRID(ST_MakePoint(-43.1800, -22.9700), 4326)::geography,"
                        "ST_SetSRID(ST_MakePoint(-43.1800, -22.9710), 4326)::geography)"
                    )
                )
            ).scalar_one()
            similarity = (
                await conn.execute(
                    text("SELECT similarity(unaccent('Rua Bolívar'), unaccent('rua bolivar'))")
                )
            ).scalar_one()
    finally:
        await engine.dispose()
    assert 100 < distance < 125
    assert similarity > 0.5


@pytest.mark.db
async def test_round_trip_downgrade_and_upgrade(
    migrated_db: Migrations, test_settings: Settings
) -> None:
    engine = create_engine(test_settings)
    try:
        migrated_db.downgrade("base")
        assert (await check_database(engine)).migrations_current is False
        migrated_db.upgrade("head")
        status = await check_database(engine)
        assert status.migrations_current is True
        assert status.current_revisions == frozenset({"0003_conversation"})
    finally:
        await engine.dispose()


@pytest.mark.db
def test_upgrade_is_idempotent(migrated_db: Migrations) -> None:
    migrated_db.upgrade("head")
    migrated_db.upgrade("head")


@pytest.mark.db
def test_models_and_migrations_are_in_sync(
    migrated_db: Migrations, test_settings: Settings
) -> None:
    """Autogenerate must find no differences between the ORM models and the schema."""
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    import scout.models  # noqa: F401
    from scout.migrations.env_helpers import include_object
    from scout.models.base import Base
    from tests.conftest import run_async

    async def _diff() -> list[object]:
        engine = create_engine(test_settings)
        try:
            async with engine.connect() as conn:
                return await conn.run_sync(
                    lambda sync_conn: compare_metadata(
                        MigrationContext.configure(
                            sync_conn, opts={"include_object": include_object}
                        ),
                        Base.metadata,
                    )
                )
        finally:
            await engine.dispose()

    assert run_async(_diff) == []
