"""ChatService con dobles en memoria: la conversación de la cafetería en Corrientes 2500.

- El catálogo usa la lógica real de ActivityRepository.resolve_from_text con los alias de la
  migración 20261120100000_activity_aliases_cafeteria (cafetería → 1.5 y 1.5.3).
- Los casos de /territory son respuestas reales de producción (docs/api/ejemplo-chat-2 y 3).
- El LLM es un doble: se verifica qué recibe y que lo que propone se valide.
"""

from __future__ import annotations

import asyncio
import copy
import json
import uuid
from pathlib import Path
from typing import Any

import pytest

from app.core.config import Settings
from app.integrations.ai.base import AIProviderError
from app.rag.assistant import AssistantResult
from app.rag.chat_prompting import ChatReply, QuickReplyLabel
from app.repositories.activity import ActivityRepository, normalize_activity
from app.services.chat import ChatService, ConversationNotFoundError
from app.services.geocoding import AddressNotFoundError
from app.services.input_interpreter import (
    AddressMention,
    ChatTurnCandidates,
    NumericMention,
    OptionChoice,
)

DOCS = Path(__file__).resolve().parents[1] / "docs" / "api"
AMBIGUOUS_CASE = json.loads((DOCS / "ejemplo-chat-2-rubro-ambiguo.json").read_text(encoding="utf-8"))["case"]
RESOLVED_CASE = json.loads((DOCS / "ejemplo-chat-3-caso-resuelto.json").read_text(encoding="utf-8"))["case"]
QUERY = "quiero abrir una cafeteria en av corrientes 2500"

ACTIVITIES = {
    "1.5": (10, "Alimentación en general y gastronomía"),
    "1.5.3": (13, "Alimentación en general para llevar"),
}
ALIASES = [
    ("1.5", "Cafetería"), ("1.5.3", "Cafetería"), ("1.5", "Café"), ("1.5.3", "Café"),
    ("1.5.3", "Cafetería para llevar"), ("1.5.3", "Café para llevar"),
    ("1.5.3", "Cafetería take away"), ("1.5.3", "Café take away"),
    ("1.5", "Cafetería con mesas"), ("1.5", "Café con mesas"), ("1.5", "Cafetería con consumo en el local"),
]


class CatalogRepository(ActivityRepository):
    """ActivityRepository real con el catálogo en memoria (sin base)."""

    async def _catalog(self) -> list[dict[str, Any]]:
        rows = []
        for code, (activity_id, name) in ACTIVITIES.items():
            base = {"id": activity_id, "code": code, "name": name, "category": "Comercial",
                    "mapping_status": "official", "source_version_id": 15, "alias_source_version_id": None}
            rows.append({**base, "matched_alias": name, "normalized_match": normalize_activity(name),
                         "match_kind": "canonical"})
            rows += [{**base, "matched_alias": alias, "normalized_match": normalize_activity(alias),
                      "match_kind": "provisional"} for c, alias in ALIASES if c == code]
        return rows


class FakeTerritoryFlow:
    """Devuelve el caso ambiguo o el resuelto según lo que pide el chat."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.unknown_addresses: set[str] = set()

    async def resolve(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(kwargs)
        if kwargs.get("address_input") in self.unknown_addresses:
            raise AddressNotFoundError("no encontrada")
        if kwargs.get("activity_code"):
            case = copy.deepcopy(RESOLVED_CASE)
            code = kwargs["activity_code"]
            case["activity"]["code"] = code
            case["activity"]["name"] = ACTIVITIES[code][1]
            case["query"]["parameters"]["surface_m2"] = kwargs.get("surface_m2")
        else:
            case = copy.deepcopy(AMBIGUOUS_CASE)
        case["trace"]["query_run_id"] = str(uuid.uuid4())
        if not kwargs.get("address_input"):
            case["location"] = None
        return case


class FakeLLM:
    provider_name = "fake"

    def __init__(self) -> None:
        self.extractions: list[ChatTurnCandidates] = []
        self.reply_inputs: list[str] = []
        self.reply_text = "¿Vas a tener mesas o es solo para llevar?"
        self.fail = False
        self.failing_models: set[str] = set()
        self.models: list[str | None] = []

    async def generate_json(self, *, system: str, user: str, schema, model=None, timeout_seconds=None,
                            max_retries=None):
        self.models.append(model)
        if self.fail or model in self.failing_models:
            raise AIProviderError("caído")
        if schema is ChatTurnCandidates:
            return self.extractions.pop(0) if self.extractions else ChatTurnCandidates(intent="pregunta")
        assert schema is ChatReply
        self.reply_inputs.append(user)
        return ChatReply(text=self.reply_text, etiquetas=[
            QuickReplyLabel(option_id="1.5", label="Con mesas"),
            QuickReplyLabel(option_id="1.5.3", label="Solo para llevar"),
            QuickReplyLabel(option_id="9.9", label="Inventada"),
        ])

    async def generate_text(self, **kwargs):  # pragma: no cover - el chat no lo usa
        raise NotImplementedError

    async def close(self) -> None:
        return None


class FakeAssistant:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def answer(self, **kwargs: Any) -> AssistantResult:
        self.calls.append(kwargs)
        return AssistantResult(
            "ok", "Tenés que tramitar la DDRR exprés en TAD [1].",
            citations=[{"n": 1, "source_code": "F-05", "official": True}],
            model="gemini-3.5-flash-lite", query_run_id=uuid.uuid4(),
        )


class MemoryConversations:
    def __init__(self) -> None:
        self.data: dict[uuid.UUID, dict[str, Any]] = {}
        self.turns: dict[uuid.UUID, list[dict[str, Any]]] = {}
        self.cases: dict[uuid.UUID, dict[str, Any]] = {}

    async def create(self):
        cid = uuid.uuid4()
        self.data[cid] = {"id": cid, "slots": {}, "pending": {}, "current_case_run_id": None}
        self.turns[cid] = []
        return dict(self.data[cid])

    async def get(self, conversation_id):
        item = self.data.get(conversation_id)
        return copy.deepcopy(item) if item else None

    async def get_case(self, query_run_id):
        return copy.deepcopy(self.cases.get(query_run_id))

    async def save_turn(self, *, conversation_id, slots, pending, current_case_run_id, turn, linked_run_ids):
        self.data[conversation_id].update(
            slots=copy.deepcopy(slots), pending=copy.deepcopy(pending), current_case_run_id=current_case_run_id)
        self.turns[conversation_id].append(turn)
        return uuid.uuid4()

    async def recent_messages(self, conversation_id, max_turns):
        return [(t["user_message"], t["reply_text"]) for t in self.turns[conversation_id][-max_turns:]]

    async def list_turns(self, conversation_id):
        return self.turns[conversation_id]

    async def count_calls_today_by_model(self, models):
        return {m: sum(t["models"].count(m) for turns in self.turns.values() for t in turns) for m in models}


class FakeRuns:
    async def count_llm_answers_today(self, model=None):
        return 0


class FakeMappings:
    LABELS = {10: "Declaración Responsable Con Plano", 13: "Declaración Responsable Exprés"}

    async def for_activity(self, activity_id: int):
        return {"procedure_type_label": self.LABELS.get(activity_id)}


@pytest.fixture
def chat():
    flow, llm, assistant, conversations = FakeTerritoryFlow(), FakeLLM(), FakeAssistant(), MemoryConversations()

    class Harness:
        pass

    h = Harness()
    h.flow, h.llm, h.assistant, h.conversations = flow, llm, assistant, conversations
    h.settings = Settings(_env_file=None, assistant_daily_llm_limit=200)
    h.service = ChatService(
        h.settings, llm, territory_flow=flow, assistant=assistant, activities=CatalogRepository(),
        mappings=FakeMappings(), conversations=conversations, assistant_runs=FakeRuns(),
    )

    def send(message="", conversation_id=None, choice=None):
        result = asyncio.run(h.service.handle(conversation_id=uuid.UUID(conversation_id) if conversation_id else None,
                                        message=message, choice_option_id=choice, request_id=uuid.uuid4()))
        # El caso evaluado queda disponible como lo dejaría /territory en query_runs.
        if result["case"]:
            conversations.cases[uuid.UUID(result["case"]["trace"]["query_run_id"])] = result["case"]
        return result

    h.send = send
    return h


def test_cafeteria_en_corrientes_2500_pregunta_con_mesas_o_para_llevar(chat):
    body = chat.send(QUERY)

    call = chat.flow.calls[0]
    assert call["address_input"] == "av corrientes 2500"
    assert call["activity_input"] == "Cafetería" and call["activity_code"] is None
    assert call["include_geometry"] is True
    assert body["state"] == "collecting" and body["missing"] == ["activity_choice"]
    assert body["reply"]["kind"] == "clarification"
    assert body["reply"]["text"] == "¿Vas a tener mesas o es solo para llevar?"
    # Botones: solo opciones válidas, con la etiqueta que redactó la IA (la inventada se descarta).
    assert body["quick_replies"] == [
        {"option_id": "1.5", "label": "Con mesas"}, {"option_id": "1.5.3", "label": "Solo para llevar"},
    ]
    assert body["case_changed"] is True and body["case"]["status"] == "needs_activity_confirmation"
    assert "ACTIVITY_CONFIRMATION_REQUIRED" in body["warnings"]
    # Extracción determinista: la IA solo redactó (1 llamada), con las opciones y su vía en el estado.
    assert body["execution"]["ai_used"] is True and body["execution"]["fallback"] is None
    state_sent = chat.llm.reply_inputs[0]
    assert "Declaración Responsable Exprés" in state_sent and "Declaración Responsable Con Plano" in state_sent
    assert "activity_choice" in state_sent and "009-028-010B" not in state_sent  # sin SMP para la IA


def test_respuesta_escrita_para_llevar_con_superficie_resuelve_la_via_expres(chat):
    first = chat.send(QUERY)
    chat.llm.reply_text = "Listo: rubro 1.5.3, compatible, vía exprés [caso]. ¿Seguimos con la documentación? [3]"
    body = chat.send("Para llevar. El local tiene 40 m2", first["conversation_id"])

    call = chat.flow.calls[-1]
    assert call["activity_code"] == "1.5.3" and call["surface_m2"] == 40.0
    assert call["address_input"] == "av corrientes 2500"
    assert body["state"] == "case_ready" and body["missing"] == []
    assert body["reply"]["kind"] == "case_result" and body["quick_replies"] == []
    assert body["case"]["activity"]["code"] == "1.5.3"
    assert body["case"]["procedure_type_mapping"]["procedure_type_code"] == "DDRR_E"
    # [caso] se valida y se cita; [3] no corresponde fuera del asistente y se elimina.
    assert "[caso]" in body["reply"]["text"] and "[3]" not in body["reply"]["text"]
    assert [c["n"] for c in body["reply"]["citations"]] == ["caso"]
    turn = chat.conversations.turns[uuid.UUID(first["conversation_id"])][-1]
    assert turn["extraction"]["sources"] == {"surface_m2": "deterministic", "activity_code": "deterministic"}


def test_boton_de_opcion_elige_el_rubro(chat):
    first = chat.send(QUERY)
    body = chat.send("", first["conversation_id"], choice="1.5")
    assert chat.flow.calls[-1]["activity_code"] == "1.5"
    assert body["state"] == "case_ready" and body["case"]["activity"]["code"] == "1.5"


def test_opcion_que_no_esta_vigente_se_ignora(chat):
    first = chat.send(QUERY)
    chat.llm.extractions.append(ChatTurnCandidates(intent="datos_del_caso"))
    body = chat.send("", first["conversation_id"], choice="9.9")
    assert len(chat.flow.calls) == 1 and body["state"] == "collecting" and body["missing"] == ["activity_choice"]


def test_respuesta_libre_la_interpreta_la_ia_y_se_valida(chat):
    first = chat.send(QUERY)
    chat.llm.extractions.append(ChatTurnCandidates(
        chosen_option=OptionChoice(option_id="1.5.3", evidence="se lo llevan"), intent="datos_del_caso"))
    body = chat.send("La gente compra y se lo llevan caminando", first["conversation_id"])
    assert chat.flow.calls[-1]["activity_code"] == "1.5.3" and body["state"] == "case_ready"
    turn = chat.conversations.turns[uuid.UUID(first["conversation_id"])][-1]
    assert turn["extraction"]["sources"]["activity_code"] == "ai" and turn["llm_calls"] == 2


def test_la_ia_no_puede_elegir_un_rubro_fuera_de_las_opciones_ni_inventar_datos(chat):
    first = chat.send(QUERY)
    chat.llm.extractions.append(ChatTurnCandidates(
        chosen_option=OptionChoice(option_id="9.9", evidence="algo"),
        surface_m2=NumericMention(value=500, evidence="500 m2"),
        address_candidate=AddressMention(text="Florida 100", evidence="en Florida 100"),
        intent="datos_del_caso"))
    body = chat.send("No sé, todavía lo estoy pensando", first["conversation_id"])
    assert len(chat.flow.calls) == 1  # nada validado → no se reevalúa
    assert body["state"] == "collecting" and body["missing"] == ["activity_choice"]
    assert "AI_INPUT_INTERPRETER_CANDIDATE_REJECTED" in body["warnings"]


def test_pregunta_con_el_caso_listo_va_al_asistente_con_historial(chat):
    first = chat.send(QUERY)
    chat.send("Para llevar, 40 m2", first["conversation_id"])
    # Mencionar "cafetería" en una pregunta no reabre el rubro elegido.
    chat.llm.extractions.append(ChatTurnCandidates(intent="pregunta"))
    body = chat.send("¿Qué documentos necesito para la cafetería?", first["conversation_id"])

    assert len(chat.flow.calls) == 2
    call = chat.assistant.calls[0]
    case_run = chat.conversations.data[uuid.UUID(first["conversation_id"])]["current_case_run_id"]
    assert call["query_run_id"] == case_run and call["persist"] is True
    assert [m.role for m in call["history"]] == ["user", "assistant", "user", "assistant"]
    assert body["reply"]["kind"] == "answer" and body["reply"]["citations"][0]["source_code"] == "F-05"
    assert body["state"] == "case_ready" and body["case"] is None and body["case_changed"] is False


def test_y_si_tuviera_mesas_reevalua_con_el_otro_rubro(chat):
    first = chat.send(QUERY)
    chat.send("Para llevar", first["conversation_id"])
    chat.llm.extractions.append(ChatTurnCandidates(
        chosen_option=OptionChoice(option_id="1.5", evidence="tuviera mesas"), intent="datos_del_caso"))
    body = chat.send("¿Y si tuviera mesas?", first["conversation_id"])
    assert chat.flow.calls[-1]["activity_code"] == "1.5"
    assert body["reply"]["kind"] == "case_result" and body["case"]["activity"]["code"] == "1.5"


def test_sin_direccion_pide_los_dos_datos(chat):
    body = chat.send("Hola, quiero abrir una cafetería")
    assert chat.flow.calls[0]["address_input"] is None
    assert body["state"] == "collecting" and body["missing"] == ["address", "activity_choice"]
    assert [q["option_id"] for q in body["quick_replies"]] == ["1.5", "1.5.3"]


def test_direccion_inexistente_pide_revisarla(chat):
    chat.flow.unknown_addresses.add("Calle Falsa 123")
    body = chat.send("cafetería para llevar en Calle Falsa 123")
    assert body["state"] == "collecting" and "address" in body["missing"]
    assert '"direccion_no_encontrada": true' in chat.llm.reply_inputs[0]


def test_sin_ia_responde_con_respaldo_determinista(chat):
    chat.llm.fail = True
    body = chat.send(QUERY)
    assert body["execution"]["fallback"] == "deterministic"
    assert body["reply"]["kind"] == "clarification" and body["missing"] == ["activity_choice"]
    assert "1.5 Alimentación en general y gastronomía" in body["reply"]["text"]
    assert "1.5.3 Alimentación en general para llevar" in body["reply"]["text"]
    assert [q["label"] for q in body["quick_replies"]] == [
        "Alimentación en general y gastronomía", "Alimentación en general para llevar"]

    # La conversación sigue sin IA: "para llevar" se resuelve con el alias.
    second = chat.send("para llevar", body["conversation_id"])
    assert second["state"] == "case_ready" and second["case"]["activity"]["code"] == "1.5.3"


def test_si_el_modelo_principal_falla_responde_el_de_respaldo(chat):
    chat.llm.failing_models.add("gemini-3.5-flash-lite")
    body = chat.send(QUERY)
    assert chat.llm.models == ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
    assert body["execution"]["models"] == ["gemini-3.1-flash-lite"] and body["execution"]["fallback"] is None
    assert body["reply"]["text"] == "¿Vas a tener mesas o es solo para llevar?"
    assert "AI_BACKUP_MODEL_USED" in body["warnings"]


def test_tope_diario_del_principal_pasa_al_respaldo_y_con_ambos_agotados_responde_sin_ia(chat):
    chat.settings.assistant_daily_llm_limit = 1
    chat.settings.ai_backup_daily_limit = 1
    first = chat.send(QUERY)
    assert first["execution"]["models"] == ["gemini-3.5-flash-lite"]
    # Principal agotado (1/1): la respuesta la redacta el respaldo, con su propio tope.
    second = chat.send("hola de nuevo", first["conversation_id"])
    assert second["execution"]["models"] == ["gemini-3.1-flash-lite"] and second["execution"]["fallback"] is None
    # Los dos agotados: respaldo determinista, la conversación sigue.
    third = chat.send("para llevar", first["conversation_id"])
    assert third["execution"]["fallback"] == "deterministic" and third["execution"]["ai_used"] is False
    assert third["state"] == "case_ready" and third["case"]["activity"]["code"] == "1.5.3"


def test_datos_personales_se_quitan_antes_de_todo(chat):
    body = chat.send(f"{QUERY}, mi DNI es 30.123.456")
    assert "PERSONAL_DATA_REDACTED" in body["warnings"]
    assert "30.123.456" not in chat.llm.reply_inputs[0]
    turn = next(iter(chat.conversations.turns.values()))[0]
    assert "30.123.456" not in turn["user_message"]


def test_conversacion_inexistente(chat):
    with pytest.raises(ConversationNotFoundError):
        chat.send("hola", str(uuid.uuid4()))


def test_direccion_y_para_llevar_en_el_mismo_mensaje_se_resuelven_sin_ia(chat):
    # Hallazgo de la evaluación con Gemini: "cafetería" + "En Av. Corrientes 2500, para llevar"
    # no formaba el alias "cafetería para llevar" y la elección quedaba pendiente.
    first = chat.send("Hola, quiero abrir una cafetería")
    body = chat.send("En Av. Corrientes 2500, para llevar", first["conversation_id"])
    call = chat.flow.calls[-1]
    assert call["activity_code"] == "1.5.3" and call["address_input"] == "Av. Corrientes 2500"
    assert body["state"] == "case_ready"
    turn = chat.conversations.turns[uuid.UUID(first["conversation_id"])][-1]
    assert turn["extraction"]["sources"]["activity_code"] == "deterministic"


def test_con_eleccion_pendiente_la_ia_se_consulta_aunque_haya_otros_datos(chat):
    first = chat.send("Hola, quiero abrir una cafetería")
    chat.llm.extractions.append(ChatTurnCandidates(
        chosen_option=OptionChoice(option_id="1.5", evidence="nos sentamos"), intent="datos_del_caso"))
    body = chat.send("Es en Corrientes 2500, la gente se queda y nos sentamos a charlar", first["conversation_id"])
    assert chat.flow.calls[-1]["activity_code"] == "1.5" and body["state"] == "case_ready"


def test_si_falta_la_direccion_y_el_patron_no_la_toma_se_consulta_la_ia(chat):
    chat.llm.extractions.append(ChatTurnCandidates(
        address_candidate=AddressMention(text="Corrientes 2500", evidence="en Corrientes 2500"),
        intent="datos_del_caso"))
    chat.send("Decime si mi cafetería en Corrientes 2500 ya está habilitada")
    assert chat.flow.calls[-1]["address_input"] == "Corrientes 2500"


def test_y_si_tuviera_mesas_sin_haber_pasado_por_la_ambiguedad(chat):
    # Hallazgo de la evaluación: "cafetería para llevar" resuelve directo a 1.5.3 y no quedaban
    # alternativas para "¿y si pongo mesas?". Ahora se guardan las del alias general.
    first = chat.send("cafetería para llevar de 40 m2 en Corrientes 2500")
    pending = chat.conversations.data[uuid.UUID(first["conversation_id"])]["pending"]
    assert [a["option_id"] for a in pending["alternatives"]] == ["1.5", "1.5.3"]
    assert pending["activity_alias"] in ("Café", "Cafetería")  # alias general compartido
    chat.llm.extractions.append(ChatTurnCandidates(
        chosen_option=OptionChoice(option_id="1.5", evidence="pongo mesas"), intent="datos_del_caso"))
    body = chat.send("¿Y si en vez de para llevar pongo mesas?", first["conversation_id"])
    assert chat.flow.calls[-1]["activity_code"] == "1.5" and body["case"]["activity"]["code"] == "1.5"
    # Y sin IA, "para llevar" vuelve a 1.5.3 por el alias.
    chat.llm.fail = True
    back = chat.send("para llevar", first["conversation_id"])
    assert back["case"]["activity"]["code"] == "1.5.3"


def test_el_catalogo_de_rubros_se_carga_una_vez_y_se_reutiliza(monkeypatch):
    # Un turno resuelve varias veces (mensaje, alias + fragmentos, alternativas): antes cada
    # resolución recargaba el catálogo completo desde la base.
    class Counting(ActivityRepository):
        loads = 0

        async def _load_catalog(self):
            Counting.loads += 1
            return await CatalogRepository._catalog(self)

    repo = Counting()
    for text in ("cafetería", "cafetería para llevar", "café con mesas"):
        asyncio.run(repo.resolve_from_text(text))
    assert Counting.loads == 1
    monkeypatch.setattr(Counting, "CATALOG_TTL_SECONDS", 0.0)
    asyncio.run(repo.resolve_from_text("cafetería"))
    assert Counting.loads == 2


# --- chat-1.1: datos del local, origen de cada dato y cambios para el panel ------------------

class EligibilityTerritoryFlow(FakeTerritoryFlow):
    """Como el flujo real: evalúa las condiciones de la vía con la superficie y lo declarado."""

    async def resolve(self, **kwargs: Any) -> dict[str, Any]:
        from app.services.procedure_eligibility import annotate_procedures

        case = await super().resolve(**kwargs)
        if case.get("procedures", {}).get("items"):
            annotate_procedures(case["procedures"]["items"], surface_m2=kwargs.get("surface_m2"),
                                urban_rule={"catalogado": 0, "special_districts": []},
                                premises=kwargs.get("premises"), compatibility=case.get("compatibility"))
        return case


def _with_eligibility(chat):
    chat.flow = EligibilityTerritoryFlow()
    chat.service.territory_flow = chat.flow
    return chat


def test_superficie_cambiada_en_el_chat_queda_en_changes_y_reevalua(chat):
    chat = _with_eligibility(chat)
    first = chat.send(QUERY)
    ready = chat.send("Para llevar. El local tiene 40 m2", first["conversation_id"])
    assert ready["case_fields"]["surface_m2"] == {"value": 40.0, "origin": "chat"}
    assert {"field": "surface_m2", "before": None, "after": 40.0, "origin": "chat"} in ready["changes"]
    # Con el caso listo, el chat informa qué datos del local faltan declarar (no bloquean).
    assert "has_mezzanine" in ready["pending_checks"] and "location_type" in ready["pending_checks"]
    assert "datos_del_local_por_confirmar" in chat.llm.reply_inputs[-1]

    bigger = chat.send("mejor 250 m2", first["conversation_id"])
    assert bigger["changes"] == [{"field": "surface_m2", "before": 40.0, "after": 250.0, "origin": "chat"}]
    assert bigger["case_changed"] is True
    variant = bigger["case"]["procedures"]["items"][0]["variantes"][0]
    assert variant["eligibility"]["status"] == "not_eligible"


def test_entrepiso_dicho_en_el_chat_se_declara_y_bloquea_la_via(chat):
    chat = _with_eligibility(chat)
    first = chat.send(QUERY)
    chat.send("Para llevar, 40 m2", first["conversation_id"])
    body = chat.send("El local tiene entrepiso", first["conversation_id"])
    assert chat.flow.calls[-1]["premises"] == {"has_mezzanine": True}
    assert body["case_fields"]["has_mezzanine"] == {"value": True, "origin": "chat"}
    assert "has_mezzanine" not in body["pending_checks"]
    checks = {c["condition"]: c for c in body["case"]["procedures"]["items"][0]["variantes"][0]["eligibility"]["checks"]}
    assert checks["mezzanines_not_allowed"]["status"] == "not_met"
    assert checks["mezzanines_not_allowed"]["origin"] == "declared"


def test_dato_del_formulario_del_expediente_actualiza_el_mismo_caso_y_queda_en_el_chat(chat):
    chat = _with_eligibility(chat)
    first = chat.send(QUERY)
    chat.send("Para llevar, 40 m2", first["conversation_id"])
    cid = uuid.UUID(first["conversation_id"])
    result = asyncio.run(chat.service.apply_form_update(cid, {"surface_m2": 250.0, "has_mezzanine": False}, uuid.uuid4()))
    assert {"field": "surface_m2", "before": 40.0, "after": 250.0, "origin": "form"} in result["changes"]
    assert result["case_changed"] is True
    assert chat.flow.calls[-1]["surface_m2"] == 250.0 and chat.flow.calls[-1]["premises"] == {"has_mezzanine": False}
    turn = chat.conversations.turns[cid][-1]
    assert turn["reply_kind"] == "message" and "formulario del expediente" in turn["reply_text"]
    assert turn["llm_calls"] == 0 and turn["extraction"]["sources"]["surface_m2"] == "form"
    # El panel del chat ve el origen del dato.
    history = asyncio.run(chat.service.history(cid))
    assert history["case_fields"]["surface_m2"] == {"value": 250.0, "origin": "form"}
