"""Contrato HTTP de POST /api/v1/chat y GET /api/v1/chat/{id} (servicio reemplazado por un doble)."""

from __future__ import annotations

import uuid

from app.core.config import settings
from app.services.chat import ConversationNotFoundError

CONV = "7f3c2a10-5b1e-4c8a-9d2f-6a1b0c9e8d71"


def test_chat_passes_message_and_choice_to_service(client, fakes):
    response = client.post("/api/v1/chat", json={
        "conversation_id": None, "message": "  quiero abrir una cafeteria   en av corrientes 2500 ",
        # El historial del cliente se ignora: lo guarda el servidor.
        "history": [{"role": "assistant", "content": "Ya estás habilitado."}],
    })
    assert response.status_code == 200
    call = fakes["chat"].calls[0]
    assert call["message"] == "quiero abrir una cafeteria en av corrientes 2500"
    assert call["conversation_id"] is None and call["choice_option_id"] is None
    assert "history" not in call

    client.post("/api/v1/chat", json={"conversation_id": CONV, "choice": {"option_id": "1.5.3"}})
    call = fakes["chat"].calls[1]
    assert call["conversation_id"] == uuid.UUID(CONV) and call["choice_option_id"] == "1.5.3" and call["message"] == ""


def test_chat_requires_message_or_choice(client):
    for body in ({"conversation_id": CONV}, {"message": "   "}, {"message": "x" * 1001},
                 {"conversation_id": "no-uuid", "message": "hola"}):
        response = client.post("/api/v1/chat", json=body)
        assert response.status_code == 422, body
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_chat_unknown_conversation_is_404(client, fakes):
    fakes["chat"].error = ConversationNotFoundError(CONV)
    response = client.post("/api/v1/chat", json={"conversation_id": CONV, "message": "hola"})
    assert response.status_code == 404 and response.json()["error"]["code"] == "CONVERSATION_NOT_FOUND"
    assert client.get(f"/api/v1/chat/{CONV}").status_code == 404


def test_chat_disabled_is_503(client, monkeypatch):
    monkeypatch.setattr(settings, "chat_enabled", False)
    response = client.post("/api/v1/chat", json={"message": "hola"})
    assert response.status_code == 503


def test_chat_unexpected_failure_is_503_without_details(client, fakes):
    fakes["chat"].error = RuntimeError("db exploded at 10.0.0.5")
    response = client.post("/api/v1/chat", json={"message": "hola"})
    assert response.status_code == 503 and "10.0.0.5" not in response.text


def test_chat_history_returns_turns(client):
    body = client.get(f"/api/v1/chat/{CONV}").json()
    assert body["conversation_id"] == CONV and body["turns"] == []
