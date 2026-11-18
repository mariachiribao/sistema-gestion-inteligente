"""Valida restricciones importantes de configuración."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings

BASE = {"database_url": "postgresql://test/test"}


def test_settings_reject_invalid_pool_bounds():
    with pytest.raises(ValidationError):
        Settings(**BASE, db_min_size=5, db_max_size=4)


def test_settings_reject_non_positive_timeout():
    with pytest.raises(ValidationError):
        Settings(**BASE, db_timeout_seconds=0)


def test_settings_reject_embedding_dimension_outside_gemini_range():
    with pytest.raises(ValidationError):
        Settings(**BASE, embedding_dimension=4096)
    with pytest.raises(ValidationError):
        Settings(**BASE, embedding_dimension=64)


def test_gemini_key_is_secret_and_never_in_repr():
    settings = Settings(**BASE, gemini_api_key="clave-de-prueba-123")
    assert settings.gemini_key() == "clave-de-prueba-123"
    assert "clave-de-prueba-123" not in repr(settings)
    assert "clave-de-prueba-123" not in str(settings.model_dump())


def test_blank_gemini_key_counts_as_missing():
    assert Settings(**BASE, gemini_api_key="   ").gemini_key() is None


def test_app_version_ignores_environment(monkeypatch):
    from app import __version__

    monkeypatch.setenv("APP_VERSION", "9.9.9")
    assert Settings(**BASE).app_version == __version__


def test_database_url_is_required_only_when_pool_opens(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    settings = Settings(_env_file=None)
    with pytest.raises(RuntimeError):
        settings.require_database_url()


def test_frontend_proxy_secret_is_secret_and_must_be_long():
    secret = "x" * 40
    settings = Settings(**BASE, frontend_proxy_secret=secret)
    assert settings.frontend_proxy_key() == secret and secret not in repr(settings)
    assert Settings(**BASE, frontend_proxy_secret="  ").frontend_proxy_key() is None
    with pytest.raises(ValidationError):
        Settings(**BASE, frontend_proxy_secret="corto")
