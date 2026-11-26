"""Fixtures compartidas.

Los tests unitarios de la API no abren la base ni llaman a USIG: se instalan dobles
de prueba en `app.state` y se usa TestClient sin ejecutar el lifespan.
Los tests de integración (`-m integration`) usan Supabase local vía SGI_ENV_FILE.
"""

from __future__ import annotations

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


class FakeAssistantService:
    """Registra la llamada y devuelve un resultado fijo (o lanza la excepción indicada)."""

    def __init__(self) -> None:
        from app.rag.assistant import AssistantResult

        self.calls: list[dict[str, Any]] = []
        self.error: Exception | None = None
        self.result = AssistantResult(
            "ok", "Se inicia en TAD [1].",
            citations=[{"n": 1, "chunk_id": 10, "source_code": "F-05", "title": "Ficha", "official": True}],
            sources=[{"codes": ["corpus_f05"], "display_code": "F-05"}], model="flash-lite",
            persistence_status="stored", latency_ms=1200,
        )

    async def answer(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.result


class FakeChatService:
    """Registra la llamada y devuelve una respuesta fija (o lanza la excepción indicada)."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.error: Exception | None = None

    async def handle(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return {"contract_version": "chat-1.0", "conversation_id": "c", "state": "collecting",
                "reply": {"kind": "clarification", "text": "¿Con mesas o para llevar?", "notices": [], "citations": []}}

    async def history(self, conversation_id):
        if self.error is not None:
            raise self.error
        return {"conversation_id": str(conversation_id), "turns": [], "case": None}


class FakeCaseFileService:
    """Registra las llamadas del expediente y devuelve una vista mínima (o lanza el error indicado)."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple]] = []
        self.error: Exception | None = None

    async def _record(self, name, *args):
        self.calls.append((name, args))
        if self.error:
            raise self.error
        return {"conversation_id": str(args[0]), "state": "A_in_progress"}

    async def create(self, cid):
        return await self._record("create", cid) | {"token": "t0k3n", "token_header": "X-SGI-Case-Token"}

    async def get(self, cid, token):
        return await self._record("get", cid, token)

    async def update(self, cid, token, body, request_id):
        return await self._record("update", cid, token, body)

    async def upload(self, cid, token, slot, data):
        return await self._record("upload", cid, token, slot, len(data))

    async def delete_document(self, cid, token, slot):
        return await self._record("delete_document", cid, token, slot)

    async def submit(self, cid, token):
        return await self._record("submit", cid, token)

    async def close(self, cid, token):
        await self._record("close", cid, token)


@pytest.fixture
def fakes():
    return {
        "case_files": FakeCaseFileService(),
        "chat": FakeChatService(),
        "assistant": FakeAssistantService(),
        "flow": FakeTerritoryFlow(),
        "territory_repository": FakeTerritoryRepository(),
        "pool": FakePool(),
    }


@pytest.fixture
def client(fakes, monkeypatch):
    # No se reemplaza el lifespan (detalle interno de FastAPI que cambia entre
    # versiones): se instalan los dobles directamente en app.state y se usa
    # TestClient SIN `with`, que no ejecuta los eventos de startup/shutdown.
    # app.state se guarda y restaura a mano (no con monkeypatch): Starlette cambió
    # entre versiones el borrado de atributos de State. Los tests pueden reasignar
    # libremente app.state.* (p. ej. rate_limiter); el teardown deja todo como estaba.
    replacements = {
        "db_pool": fakes["pool"],
        "territory_repository": fakes["territory_repository"],
        "territory_flow_service": fakes["flow"],
        "source_repository": FakeSourceRepository(),
        "assistant_service": fakes["assistant"],
        "chat_service": fakes["chat"],
        "case_file_service": fakes["case_files"],
        # Límite holgado por defecto; los tests de rate limit instalan uno propio.
        "rate_limiter": SlidingWindowRateLimiter(limits_per_minute={}, default_per_minute=10_000),
    }
    missing = object()
    saved = {name: getattr(app.state, name, missing) for name in replacements}
    for name, value in replacements.items():
        setattr(app.state, name, value)
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "app_env", "local")
    # Independiente del .env de cada desarrollador (p. ej. RAG_ENABLED=true).
    monkeypatch.setattr(settings, "rag_enabled", False)
    try:
        yield TestClient(app)
    finally:
        for name, value in saved.items():
            if value is missing:
                if hasattr(app.state, name):
                    delattr(app.state, name)
            else:
                setattr(app.state, name, value)
