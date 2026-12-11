"""Settings behavior without a database."""

import logging

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings


@pytest.fixture(autouse=True)
def reset_settings_cache():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_missing_database_url_exits_with_clear_error(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    # Ignore any local .env file to simulate a truly empty environment
    monkeypatch.setattr(Settings, "model_config", {**Settings.model_config, "env_file": None})
    with pytest.raises(SystemExit, match="DATABASE_URL"):
        get_settings()


def test_app_starts_without_openrouter_key(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    settings = Settings(_env_file=None, database_url="postgresql+asyncpg://u:p@h/db")
    assert settings.openrouter_api_key is None


def test_api_key_is_masked_in_repr():
    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://u:p@h/db",
        openrouter_api_key="sk-or-secret",
    )
    assert "sk-or-secret" not in repr(settings)
    assert "sk-or-secret" not in str(settings)


def test_validation_error_without_database_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_keys_are_masked(monkeypatch, caplog):
    monkeypatch.setenv("INGEST_API_KEY", "ingest-secret-123")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-secret-456")
    monkeypatch.setenv("LLM_FALLBACK_MODELS", "a/b:free, c/d:free")
    settings = Settings(_env_file=None)

    assert settings.ingest_api_key.get_secret_value() == "ingest-secret-123"
    assert settings.fallback_models == ["a/b:free", "c/d:free"]
    with caplog.at_level(logging.DEBUG):
        logging.getLogger("test").info("settings: %s %r", settings, settings)
    for text in (repr(settings), str(settings), settings.model_dump_json(), caplog.text):
        assert "ingest-secret-123" not in text
        assert "sk-or-secret-456" not in text


def test_missing_ingest_key_exits_with_clear_error(monkeypatch):
    monkeypatch.delenv("INGEST_API_KEY", raising=False)
    monkeypatch.setattr(Settings, "model_config", {**Settings.model_config, "env_file": None})
    with pytest.raises(SystemExit, match="INGEST_API_KEY"):
        get_settings()


@pytest.mark.parametrize("value", ["", "   "])
def test_empty_ingest_key_exits_with_clear_error(monkeypatch, value):
    monkeypatch.setenv("INGEST_API_KEY", value)
    monkeypatch.setattr(Settings, "model_config", {**Settings.model_config, "env_file": None})
    with pytest.raises(SystemExit, match="INGEST_API_KEY"):
        get_settings()
