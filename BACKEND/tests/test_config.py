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


def test_settings_reject_zero_rag_weights():
    with pytest.raises(ValidationError):
        Settings(**BASE, rag_vector_weight=0, rag_lexical_weight=0)


def test_database_url_is_required_only_when_pool_opens(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    settings = Settings(_env_file=None)
    with pytest.raises(RuntimeError):
        settings.require_database_url()
