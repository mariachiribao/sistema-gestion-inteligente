"""Contrato HTTP de /health, /ready, POST /territory y el formato de errores.

POST /api/v1/territory lo consume el frontend: estos tests fijan su contrato de
entrada (alias aceptados, campos opcionales) y la traducción de errores.
"""

from __future__ import annotations

import uuid

from app import __version__
from app.core.config import settings
from app.integrations.usig import USIGClientError
from app.services.geocoding import AddressNotFoundError


def assert_error_envelope(body: dict, code: str) -> None:
    assert set(body) == {"error"}
    assert body["error"]["code"] == code
    assert body["error"]["message"]
    uuid.UUID(body["error"]["request_id"])


# --- /health y /ready -----------------------------------------------------------

def test_health_reports_single_source_version(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}
    uuid.UUID(response.headers["X-Request-ID"])
    assert response.headers["X-Content-Type-Options"] == "nosniff"


def test_ready_exposes_schema_capabilities_outside_production(client):
    body = client.get("/api/v1/ready").json()
    assert body["status"] == "ready"
    assert body["degraded"] is False
    assert "schema_capabilities" in body


def test_ready_hides_schema_capabilities_in_production(client, monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    body = client.get("/api/v1/ready").json()
    assert body["status"] == "ready"
    assert "schema_capabilities" not in body


def test_ready_reports_degraded_optional_capabilities(client, fakes):
    fakes["territory_repository"].capabilities["geometry"] = False
    body = client.get("/api/v1/ready").json()
    assert body["degraded"] is True
    assert body["degraded_capabilities"] == ["geometry"]


def test_ready_fails_when_core_schema_missing_without_leaking_details_in_production(client, fakes, monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    fakes["territory_repository"].capabilities["urban_rules"] = False
    response = client.get("/api/v1/ready")
    assert response.status_code == 503
    body = response.json()
    assert_error_envelope(body, "DATABASE_CORE_SCHEMA_INCOMPATIBLE")
    assert "capabilities" not in body["error"].get("details", {})


def test_ready_returns_503_when_database_unavailable(client, fakes):
    fakes["pool"].fail = True
    response = client.get("/api/v1/ready")
    assert response.status_code == 503
    assert_error_envelope(response.json(), "SERVICE_UNAVAILABLE")


# --- POST /territory: entrada ----------------------------------------------------

def test_territory_passes_canonical_fields_to_flow(client, fakes):
    response = client.post(
        "/api/v1/territory",
        json={"activity": "  Cafetería  ", "address": "Corrientes   2500", "surface_m2": 80},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "resolved"
    call = fakes["flow"].calls[0]
    assert call["activity_input"] == "Cafetería"
    assert call["address_input"] == "Corrientes 2500"
    assert call["surface_m2"] == 80
    assert call["confirm_activity"] is False
    assert call["include_geometry"] is False
    assert isinstance(call["request_id"], uuid.UUID)


def test_territory_accepts_spanish_aliases_and_empty_optional_numbers(client, fakes):
    response = client.post(
        "/api/v1/territory",
        json={"rubro": "Cafetería", "direccion": "Corrientes 2500", "surface_m2": "", "confirm_activity": "",
              "ui_state": {"step": 2}},
    )
    assert response.status_code == 200
    call = fakes["flow"].calls[0]
    assert call["activity_input"] == "Cafetería"
    assert call["address_input"] == "Corrientes 2500"
    assert call["surface_m2"] is None
    assert call["confirm_activity"] is False


def test_territory_accepts_free_text_query(client, fakes):
    response = client.post("/api/v1/territory", json={"consulta": "Quiero abrir una cafetería en Corrientes 2500"})
    assert response.status_code == 200
    assert fakes["flow"].calls[0]["query"] == "Quiero abrir una cafetería en Corrientes 2500"


def test_territory_without_any_input_returns_input_required(client, fakes):
    response = client.post("/api/v1/territory", json={"activity": "   ", "address": ""})
    assert response.status_code == 422
    assert_error_envelope(response.json(), "INPUT_REQUIRED")
    assert fakes["flow"].calls == []


def test_territory_rejects_non_positive_surface_with_field_details(client):
    response = client.post("/api/v1/territory", json={"activity": "Cafetería", "address": "Corrientes 2500",
                                                      "surface_m2": -5})
    assert response.status_code == 422
    body = response.json()
    assert_error_envelope(body, "VALIDATION_ERROR")
    fields = body["error"]["details"]["fields"]
    assert fields[0]["location"][-1] == "surface_m2"
    assert "input" not in fields[0]  # no se refleja el dato ingresado


def test_territory_invalid_json_is_reported(client):
    response = client.post("/api/v1/territory", content="{bad json,}", headers={"Content-Type": "application/json"})
    assert response.status_code == 422
    assert_error_envelope(response.json(), "VALIDATION_ERROR")


# --- POST /territory: errores ----------------------------------------------------

def test_territory_address_not_found_maps_to_404(client, fakes):
    fakes["flow"].error = AddressNotFoundError("sin candidatos")
    response = client.post("/api/v1/territory", json={"activity": "Cafetería", "address": "Calle Falsa 123"})
    assert response.status_code == 404
    assert_error_envelope(response.json(), "ADDRESS_NOT_FOUND")


def test_territory_usig_failure_maps_to_502(client, fakes):
    fakes["flow"].error = USIGClientError("timeout", status_code=504)
    response = client.post("/api/v1/territory", json={"activity": "Cafetería", "address": "Corrientes 2500"})
    assert response.status_code == 502
    assert_error_envelope(response.json(), "UPSTREAM_ERROR")


def test_territory_unexpected_failure_maps_to_503_without_internal_details(client, fakes):
    fakes["flow"].error = RuntimeError("connection refused to 10.0.0.5")
    response = client.post("/api/v1/territory", json={"activity": "Cafetería", "address": "Corrientes 2500"})
    assert response.status_code == 503
    body = response.json()
    assert_error_envelope(body, "SERVICE_UNAVAILABLE")
    assert "10.0.0.5" not in response.text


def test_invalid_request_id_header_is_rejected(client):
    response = client.get("/api/v1/health", headers={"X-Request-ID": "not-a-uuid"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_REQUEST_ID"


def test_valid_request_id_header_is_echoed(client):
    request_id = str(uuid.uuid4())
    response = client.get("/api/v1/health", headers={"X-Request-ID": request_id})
    assert response.headers["X-Request-ID"] == request_id


# --- Endpoints heredados -----------------------------------------------------------

def test_legacy_queries_endpoint_is_retired_by_default(client):
    response = client.post("/api/v1/queries", json={"question": "¿Qué necesito?", "activity": "Cafetería"})
    assert response.status_code == 410
    assert_error_envelope(response.json(), "ENDPOINT_RETIRED")


def test_known_error_codes_have_specific_messages(client, fakes, monkeypatch):
    generic = "No pudimos completar la solicitud."
    retired = client.post("/api/v1/queries", json={"question": "¿Qué necesito?", "activity": "Cafetería"}).json()
    assert retired["error"]["message"] != generic
    monkeypatch.setattr(settings, "app_env", "production")
    fakes["territory_repository"].capabilities["urban_rules"] = False
    schema = client.get("/api/v1/ready").json()
    assert schema["error"]["message"] != generic


class FakeRagRepository:
    def __init__(self, status):
        self.status = status

    async def corpus_status(self, provider, model):
        return self.status


def test_ready_reports_assistant_corpus_when_rag_enabled(client, monkeypatch):
    from app.main import app

    monkeypatch.setattr(settings, "rag_enabled", True)
    embeddings = type("E", (), {"provider_name": "gemini", "model": "emb"})()
    saved = {name: getattr(app.state, name, None) for name in ("embeddings", "rag_repository")}
    try:
        app.state.embeddings = embeddings
        app.state.rag_repository = FakeRagRepository({"chunks": 235, "embedded": 100, "ready": False})
        body = client.get("/api/v1/ready").json()
        assert "assistant_corpus" in body["degraded_capabilities"]
        app.state.rag_repository = FakeRagRepository({"chunks": 235, "embedded": 235, "ready": True})
        assert "assistant_corpus" not in client.get("/api/v1/ready").json()["degraded_capabilities"]
        app.state.embeddings = None
        assert "assistant_corpus" in client.get("/api/v1/ready").json()["degraded_capabilities"]
    finally:
        for name, value in saved.items():
            setattr(app.state, name, value)
