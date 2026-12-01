from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from scout import __version__
from scout.api.app import create_app
from scout.config import Environment, Settings
from tests.conftest import UNREACHABLE_DB_URL, Migrations, make_settings


def _client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as client:
        yield client


@pytest.fixture
def unreachable_client() -> Iterator[TestClient]:
    yield from _client(make_settings(UNREACHABLE_DB_URL))


@pytest.fixture
def db_client(test_settings: Settings) -> Iterator[TestClient]:
    yield from _client(test_settings)


def test_live_is_ok_without_database(unreachable_client: TestClient) -> None:
    response = unreachable_client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_ready_reports_unreachable_database_without_leaking_details(
    unreachable_client: TestClient,
) -> None:
    response = unreachable_client.get("/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "unavailable"
    assert body["database"] == {"reachable": False, "migrations_current": False}
    assert body["detail"] == "database unreachable"
    for leaked in ("not-a-real-secret", "127.0.0.1", "nowhere", "scout:"):
        assert leaked not in response.text


@pytest.mark.db
def test_ready_ok_when_database_is_migrated(migrated_db: Migrations, db_client: TestClient) -> None:
    response = db_client.get("/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["environment"] == "test"
    assert body["database"] == {"reachable": True, "migrations_current": True}
    assert body["detail"] is None


@pytest.mark.db
def test_ready_unavailable_when_migrations_are_pending(
    migrated_db: Migrations, db_client: TestClient
) -> None:
    migrated_db.downgrade("base")
    response = db_client.get("/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["database"] == {"reachable": True, "migrations_current": False}
    assert "migrations" in body["detail"]


def test_api_docs_disabled_in_production() -> None:
    settings = make_settings(
        UNREACHABLE_DB_URL,
        environment=Environment.PRODUCTION,
        webauthn_rp_id="scout.example",
        webauthn_origins=["https://scout.example"],
    )
    for client in _client(settings):
        assert client.get("/docs").status_code == 404
        assert client.get("/openapi.json").status_code == 404
        assert client.get("/health/live").status_code == 200


def test_api_docs_available_outside_production(unreachable_client: TestClient) -> None:
    assert unreachable_client.get("/openapi.json").status_code == 200
