"""Integración contra Supabase LOCAL (Docker) con el flujo real.

Ejecutar:
    SGI_ENV_FILE=.env.local pytest -m integration

Salvaguarda: se omiten si DATABASE_URL no apunta a localhost, para que nunca
corran contra producción. `test_territory_*` llama además al USIG real (red).
"""

from __future__ import annotations

import asyncio
import selectors
import sys
from urllib.parse import urlparse

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings

pytestmark = pytest.mark.integration

_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
_db_host = urlparse(settings.database_url or "").hostname

if _db_host not in _LOCAL_HOSTS:
    pytest.skip(
        "Integración solo contra Supabase local (SGI_ENV_FILE=.env.local).",
        allow_module_level=True,
    )


def _backend_options() -> dict:
    # psycopg async no soporta el ProactorEventLoop por defecto de Windows.
    if sys.platform == "win32":
        return {"loop_factory": lambda: asyncio.SelectorEventLoop(selectors.SelectSelector())}
    return {}


@pytest.fixture(scope="module")
def live_client():
    from app.main import app

    with TestClient(app, backend_options=_backend_options()) as client:
        yield client


def test_anon_and_authenticated_have_no_privileges_on_public():
    with psycopg.connect(settings.database_url) as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT grantee, table_name, privilege_type
            FROM information_schema.role_table_grants
            WHERE table_schema = 'public' AND grantee IN ('anon', 'authenticated')
            """
        )
        assert cur.fetchall() == []
        cur.execute(
            """
            SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public' AND c.relkind = 'r' AND NOT c.relrowsecurity
            """
        )
        assert cur.fetchall() == []


def test_ready_against_local_database(live_client):
    response = live_client.get("/api/v1/ready")
    assert response.status_code == 200
    assert response.json()["status"] == "ready"


def test_territory_pilot_case_resolves_and_persists(live_client):
    response = live_client.post(
        "/api/v1/territory",
        json={
            "activity": "Alimentación en general y gastronomía",
            "activity_code": "1.5",
            "address": "Corrientes 2500",
            "surface_m2": 80,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "resolved"
    assert body["location"]["smp"] == "009-028-010B"
    assert body["sources"], "la respuesta debe declarar sus fuentes"
    query_run_id = body["trace"]["query_run_id"]
    assert body["trace"]["persistence_status"] == "stored"
    with psycopg.connect(settings.database_url) as conn, conn.cursor() as cur:
        cur.execute("SELECT status, execution_mode FROM query_runs WHERE id = %s", (query_run_id,))
        assert cur.fetchone() == ("completed", "deterministic")
        cur.execute("SELECT count(*) FROM query_evidence WHERE query_run_id = %s", (query_run_id,))
        assert cur.fetchone()[0] > 0


def test_cafeteria_alias_is_ambiguous_between_eating_in_and_take_away(live_client):
    # D1 (migración 20261120100000): "Cafetería" sola puede ser 1.5 (consumo en el local) o
    # 1.5.3 (para llevar); la persona elige. Las frases específicas desempatan solas.
    response = live_client.post("/api/v1/territory", json={"activity": "Cafetería", "address": "Corrientes 2500"})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "needs_activity_confirmation"
    assert body["activity"]["status"] == "ambiguous"
    assert sorted(c["code"] for c in body["activity"]["candidates"]) == ["1.5", "1.5.3"]

    take_away = live_client.post(
        "/api/v1/territory", json={"query": "Quiero abrir una cafetería para llevar en Corrientes 2500"}
    ).json()
    assert take_away["activity"]["code"] == "1.5.3"
    assert take_away["activity"]["confirmation_required"] is True  # alias provisional: se confirma con activity_code
    assert take_away["procedure_type_mapping"]["procedure_type_code"] == "DDRR_E"


def test_surface_in_free_text_is_used_without_ai(live_client):
    body = live_client.post(
        "/api/v1/territory",
        json={"query": "Quiero abrir una cafetería para llevar de 40 m2 en Corrientes 2500"},
    ).json()
    parameters = body["query"]["parameters"]
    assert parameters["surface_m2"] == 40 and parameters["extracted_by_pattern"] == ["surface_m2"]
    assert body["compatibility"]["inputs"]["surface_m2"] == 40


def test_parcel_geometry_is_served_from_postgis(live_client):
    # Requiere los polígonos cargados con scripts/load_parcel_geometries.py.
    body = live_client.post(
        "/api/v1/territory",
        json={"activity_code": "1.5.3", "address": "Corrientes 2500", "include_geometry": True},
    ).json()
    parcel = body["territory"]["parcel"]
    if parcel.get("geometry_status") == "source_not_configured":
        pytest.skip("parcel_geometries vacía en la base local")
    assert parcel["geometry_status"] == "cached"
    assert parcel["geometry"]["type"] == "MultiPolygon"


@pytest.mark.skipif(not settings.gemini_key(), reason="requiere GEMINI_API_KEY (una llamada de embedding)")
def test_assistant_out_of_scope_question_is_no_evidence_and_audited(live_client):
    """Pregunta fuera de alcance: no_evidence sin llamar al LLM; la corrida hija queda auditada.

    Requiere el corpus ingerido en la base local (scripts/ingest_corpus.py).
    """
    settings.rag_enabled = True
    territory = live_client.post(
        "/api/v1/territory",
        json={"activity_code": "1.5.3", "activity": "Alimentación en general para llevar", "address": "Corrientes 2500"},
    ).json()
    parent = territory["trace"]["query_run_id"]
    response = live_client.post("/api/v1/assistant", json={"query_run_id": parent, "question": "¿Quién ganó el último mundial?"})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "no_evidence" and body["model"] is None and body["citations"] == []
    assert body["trace"]["persistence_status"] == "stored"
    with psycopg.connect(settings.database_url) as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT execution_mode, parent_query_run_id::text, status FROM query_runs WHERE id = %s",
            (body["query_run_id"],),
        )
        assert cur.fetchone() == ("ai_assisted", parent, "partial")
        cur.execute("SELECT count(*) FROM query_evidence WHERE query_run_id = %s AND evidence_type = %s",
                    (body["query_run_id"], "document_chunk_retrieved"))
        assert cur.fetchone()[0] > 0


def test_chat_cafeteria_corrientes_2500_conversacion_completa(live_client):
    # 0.5.0: la consulta ambigua del frontend se resuelve en dos turnos del chat. Con o sin IA
    # (sin proveedor responde el respaldo determinista), el estado y el caso son los mismos.
    first = live_client.post("/api/v1/chat", json={"message": "quiero abrir una cafeteria en av corrientes 2500"})
    assert first.status_code == 200
    body = first.json()
    assert body["state"] == "collecting" and body["missing"] == ["activity_choice"]
    assert body["reply"]["kind"] == "clarification" and body["reply"]["text"]
    assert [q["option_id"] for q in body["quick_replies"]] == ["1.5", "1.5.3"]
    assert body["case"]["location"]["smp"] and body["case"]["activity"]["status"] == "ambiguous"

    second = live_client.post("/api/v1/chat", json={
        "conversation_id": body["conversation_id"], "message": "Para llevar. El local tiene 40 m2",
    }).json()
    assert second["state"] == "case_ready" and second["reply"]["kind"] == "case_result"
    assert second["case"]["activity"]["code"] == "1.5.3"
    assert second["case"]["procedure_type_mapping"]["procedure_type_code"] == "DDRR_E"
    assert second["case"]["query"]["parameters"]["surface_m2"] == 40

    history = live_client.get(f"/api/v1/chat/{body['conversation_id']}").json()
    assert [t["reply"]["kind"] for t in history["turns"]] == ["clarification", "case_result"]
    with psycopg.connect(settings.database_url) as conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM query_runs WHERE conversation_id = %s", (body["conversation_id"],))
        assert cur.fetchone()[0] == 2
