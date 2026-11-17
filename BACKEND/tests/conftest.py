"""Fixtures compartidas.

Los tests unitarios de la API no abren la base ni llaman a USIG: se reemplaza el
`lifespan` de la app por uno que instala dobles de prueba en `app.state`.
Los tests de integración (`-m integration`) usan Supabase local vía SGI_ENV_FILE.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.rate_limit import SlidingWindowRateLimiter
from app.main import app

CORE_CAPABILITIES = {
    "parcel_identity": {"available": True},
    "administrative_data": True,
    "urban_rules": True,
    "geometry": True,
    "special_districts": True,
    "land_use": True,
    "activity_tramite_mappings": True,
    "procedure_detail_schema": True,
    "structured_query_audit": True,
}


class FakeCursor:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def execute(self, *args, **kwargs):
        return None

    async def fetchone(self):
        return (1,)


class FakeConnection:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def cursor(self):
        return FakeCursor()


class FakePool:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail

    def connection(self):
        if self.fail:
            raise RuntimeError("db down")
        return FakeConnection()


class FakeTerritoryRepository:
    def __init__(self, capabilities: dict[str, Any] | None = None) -> None:
        self.capabilities = capabilities if capabilities is not None else dict(CORE_CAPABILITIES)

    async def schema_capabilities(self) -> dict[str, Any]:
        return self.capabilities


class FakeSourceRepository:
    async def get_versions(self, ids):
        return [{"source_version_id": i, "code": f"src_{i}"} for i in sorted(ids)]


class FakeTerritoryFlow:
    """Registra los argumentos y devuelve una respuesta fija o lanza la excepción indicada."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.response: dict[str, Any] = {"status": "resolved", "request_id": "x", "sources": [], "warnings": []}
        self.error: Exception | None = None

    async def resolve(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.response


@pytest.fixture
def fakes():
    return {
        "flow": FakeTerritoryFlow(),
        "territory_repository": FakeTerritoryRepository(),
        "pool": FakePool(),
    }


@pytest.fixture
def client(fakes, monkeypatch):
    @asynccontextmanager
    async def fake_lifespan(_app):
        _app.state.db_pool = fakes["pool"]
        _app.state.territory_repository = fakes["territory_repository"]
        _app.state.territory_flow_service = fakes["flow"]
        _app.state.source_repository = FakeSourceRepository()
        yield

    monkeypatch.setattr(app.router, "lifespan_context", fake_lifespan)
    # Límite holgado por defecto; los tests de rate limit instalan uno propio.
    monkeypatch.setattr(
        app.state,
        "rate_limiter",
        SlidingWindowRateLimiter(limits_per_minute={}, default_per_minute=10_000),
    )
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "app_env", "local")
    with TestClient(app) as test_client:
        yield test_client
