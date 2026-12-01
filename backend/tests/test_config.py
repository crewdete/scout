from __future__ import annotations

import pytest
from pydantic import ValidationError

from scout.config import Environment, Settings, load_settings, normalize_database_url
from tests.conftest import make_settings

SECRET_PASSWORD = "s3cr3t-pa55"  # noqa: S105 - fake value used to prove redaction
URL_WITH_SECRET = f"postgresql://scout:{SECRET_PASSWORD}@db.example.internal:5432/scout"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("postgres://u:p@h:5432/d", "postgresql+asyncpg://u:p@h:5432/d"),
        ("postgresql://u:p@h/d", "postgresql+asyncpg://u:p@h/d"),
        ("postgresql+psycopg://u:p@h/d", "postgresql+asyncpg://u:p@h/d"),
        ("postgresql+asyncpg://u:p@h/d", "postgresql+asyncpg://u:p@h/d"),
        ("  postgresql://u:p@h/d  ", "postgresql+asyncpg://u:p@h/d"),
    ],
)
def test_database_url_is_normalized_to_asyncpg(raw: str, expected: str) -> None:
    assert normalize_database_url(raw) == expected


@pytest.mark.parametrize("raw", ["mysql://u:p@h/d", "sqlite:///x.db", "not a url"])
def test_non_postgres_urls_are_rejected(raw: str) -> None:
    with pytest.raises(ValueError, match="PostgreSQL"):
        normalize_database_url(raw)


def test_database_url_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SCOUT_DATABASE_URL", raising=False)
    with pytest.raises(ValidationError, match="database_url"):
        Settings(_env_file=None)  # type: ignore[call-arg]


def test_settings_read_prefixed_environment_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SCOUT_DATABASE_URL", "postgres://u:p@h/d")
    monkeypatch.setenv("SCOUT_ENVIRONMENT", "test")
    monkeypatch.setenv("SCOUT_LOG_LEVEL", "warning")
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    assert settings.environment is Environment.TEST
    assert settings.log_level == "WARNING"
    assert settings.sqlalchemy_url == "postgresql+asyncpg://u:p@h/d"


def test_secrets_never_appear_in_repr_str_or_dumps() -> None:
    settings = make_settings(URL_WITH_SECRET)
    for rendered in (repr(settings), str(settings), settings.model_dump_json()):
        assert SECRET_PASSWORD not in rendered
    # The secret is still available to the engine on purpose.
    assert SECRET_PASSWORD in settings.sqlalchemy_url


def test_live_source_fetching_defaults_to_disabled() -> None:
    assert make_settings(URL_WITH_SECRET).sources_live_fetch_enabled is False


def test_live_source_fetching_cannot_be_enabled_yet() -> None:
    with pytest.raises(ValidationError, match="legal review"):
        make_settings(URL_WITH_SECRET, sources_live_fetch_enabled=True)


def test_debug_logging_rejected_in_production() -> None:
    with pytest.raises(ValidationError, match="DEBUG"):
        make_settings(URL_WITH_SECRET, environment=Environment.PRODUCTION, log_level="DEBUG")


def test_invalid_log_level_rejected() -> None:
    with pytest.raises(ValidationError, match="log level"):
        make_settings(URL_WITH_SECRET, log_level="LOUD")


def test_dotenv_is_read_in_development_but_ignored_in_production(
    tmp_path: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file = tmp_path / ".env"  # type: ignore[operator]
    env_file.write_text("SCOUT_LOG_LEVEL=ERROR\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)  # type: ignore[arg-type]
    monkeypatch.setenv("SCOUT_DATABASE_URL", "postgres://u:p@h/d")
    monkeypatch.delenv("SCOUT_LOG_LEVEL", raising=False)

    monkeypatch.setenv("SCOUT_ENVIRONMENT", "development")
    assert load_settings().log_level == "ERROR"

    monkeypatch.setenv("SCOUT_ENVIRONMENT", "production")
    monkeypatch.setenv("SCOUT_WEBAUTHN_RP_ID", "scout.example")
    monkeypatch.setenv("SCOUT_WEBAUTHN_ORIGINS", '["https://scout.example"]')
    assert load_settings().log_level == "INFO"
