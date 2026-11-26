"""Chat conversacional: un turno = extraer → validar → evaluar → estado → responder.

Reparto de responsabilidades:
  - Determinista: qué datos se aceptan (catálogo de rubros, dirección por USIG, números con evidencia
    literal), qué falta, qué opciones son válidas y el resultado del caso (TerritoryFlowService).
  - IA: entender mensajes que la extracción determinista no cubre, decidir qué preguntar y redactar.
    Las preguntas sobre el trámite con el caso listo van al asistente con RAG y citas validadas.

Sin IA (proveedor caído, cuota o tope diario) la conversación sigue: extracción determinista y un
mensaje genérico que lista lo que falta (`execution.fallback = "deterministic"`).
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from app.core.config import Settings
from app.integrations.ai.base import ChatMessage, LLMProvider
from app.integrations.usig import USIGClientError
from app.rag import citations as cites
from app.rag.chat_prompting import (
    CHAT_SYSTEM_PROMPT,
    ChatReply,
    build_reply_input,
    case_changes,
    fallback_reply,
)
from app.rag.privacy import redact_personal_data
from app.rag.prompting import case_notice
from app.repositories.activity import ActivityRepository
from app.repositories.activity_tramite_mappings import ActivityTramiteMappingRepository
from app.repositories.assistant import AssistantRepository
from app.repositories.conversations import ConversationRepository
from app.services.chat_state import (
    CASE_READY,
    ChatOption,
    ChatState,
    activity_candidates,
    compute_state,
    empty_slots,
    premises_from_slots,
    resolved_activity,
)
from app.services.geocoding import AddressNotFoundError
from app.services.initial_query import extract_address, extract_surface_m2
from app.services.input_interpreter import InputInterpreterError, InputInterpreterService
from app.services.llm_budget import LLMBudget
from app.services.premises_extraction import extract_premises
from app.services.procedure_eligibility import PREMISES_FIELDS

logger = logging.getLogger(__name__)

CONTRACT_VERSION = "chat-1.1"
_FRAGMENT_SPLIT = re.compile(r"[,.;:¿?¡!]|\s+(?:y|pero|aunque)\s+", re.IGNORECASE)
CASE_FIELDS = ("address", "activity_code", "activity_text", "surface_m2", "street_width_m", "frontage_m")
# Datos del caso que ve el panel (con su origen) y cuyos cambios se informan en `changes`.
PANEL_FIELDS = ("address", "activity_code", "surface_m2", "street_width_m", "frontage_m", *PREMISES_FIELDS)
ORIGINS_KEY = "_origins"


async def _none() -> None:
    return None


async def _empty() -> list:
    return []


class ConversationNotFoundError(LookupError):
    pass


def record_changes(
    slots: dict[str, Any], before: dict[str, Any], *, origin: str, methods: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Registra el origen de cada dato que cambió y devuelve los cambios (para resaltar en el panel).

    `origin`: chat | form | document | system. Entre chat y formulario gana el último valor
    declarado, y el cambio queda en `changes` (antes → ahora).
    """
    origins = dict(slots.get(ORIGINS_KEY) or {})
    now = datetime.now(timezone.utc).isoformat()
    changes: list[dict[str, Any]] = []
    for name, previous in before.items():
        current = slots.get(name)
        if current == previous:
            continue
        entry = {"origin": origin, "at": now}
        if methods and methods.get(name):
            entry["method"] = methods[name]
        origins[name] = entry
        changes.append({"field": name, "before": previous, "after": current, "origin": origin})
    slots[ORIGINS_KEY] = origins
    return changes


def case_fields(slots: dict[str, Any]) -> dict[str, Any]:
    """Datos del caso con su origen, para el panel. Sin valor = sin declarar."""
    origins = slots.get(ORIGINS_KEY) or {}
    result: dict[str, Any] = {}
    for name in PANEL_FIELDS:
        value = slots.get(name)
        if name == "address" and slots.get("address_error"):
            value = None
        if value is None:
            continue
        result[name] = {"value": value, "origin": (origins.get(name) or {}).get("origin", "chat")}
    return result


@dataclass
class TurnExtraction:
    """Lo que se aceptó del mensaje (ya validado) y de dónde salió."""
    address: str | None = None
    activity_code: str | None = None
    activity_text: str | None = None
    surface_m2: float | None = None
    street_width_m: float | None = None
    frontage_m: float | None = None
    premises: dict[str, Any] = field(default_factory=dict)  # datos del local declarados
    intent: str | None = None
    message: str = ""
    sources: dict[str, str] = field(default_factory=dict)  # campo → deterministic | ai | choice

    def has_case_data(self) -> bool:
        return bool(self.premises) or any(getattr(self, name) is not None for name in CASE_FIELDS)

    def as_dict(self) -> dict[str, Any]:
        data = {name: getattr(self, name) for name in CASE_FIELDS if getattr(self, name) is not None}
        return {"accepted": {**data, **self.premises}, "sources": self.sources, "intent": self.intent}


class ChatService:
    def __init__(
        self,
        settings: Settings,
        llm: LLMProvider | None,
        *,
        territory_flow: Any,
        assistant: Any,
        interpreter: InputInterpreterService | None = None,
        activities: ActivityRepository | None = None,
        mappings: ActivityTramiteMappingRepository | None = None,
        conversations: ConversationRepository | None = None,
        assistant_runs: AssistantRepository | None = None,
    ) -> None:
        self.settings = settings
        self.llm = llm
        self.territory_flow = territory_flow
        self.assistant = assistant
        self.interpreter = interpreter or InputInterpreterService(llm, model=settings.gemini_extract_model)
        self.activities = activities or ActivityRepository()
        self.mappings = mappings or ActivityTramiteMappingRepository()
        self.conversations = conversations or ConversationRepository()
        self.assistant_runs = assistant_runs or AssistantRepository()
        self.budget = LLMBudget(settings, conversations=self.conversations)
        # Vía de trámite por rubro (para las opciones): cambia solo con migraciones.
        self._procedure_cache: dict[int, tuple[float, str | None]] = {}

    # ------------------------------------------------------------------ API
    async def handle(
        self,
        *,
        conversation_id: uuid.UUID | None,
        message: str,
        choice_option_id: str | None,
        request_id: uuid.UUID,
    ) -> dict[str, Any]:
        started = time.monotonic()
        is_new = conversation_id is None
        if conversation_id is None:
            conversation = await self.conversations.create()
        else:
            conversation = await self.conversations.get(conversation_id)
            if conversation is None:
                raise ConversationNotFoundError(str(conversation_id))
        conversation_id = conversation["id"]
        slots = {**empty_slots(), **(conversation.get("slots") or {})}
        pending = conversation.get("pending") or {}
        case_run_id = conversation.get("current_case_run_id")
        timings: dict[str, int] = {}
        mark = time.monotonic()
        # Lecturas independientes en paralelo: caso vigente, historial y uso de la IA de hoy.
        primaries = [self.settings.gemini_extract_model, self.settings.gemini_chat_model]
        case, recent, usage = await asyncio.gather(
            self.conversations.get_case(case_run_id) if case_run_id else _none(),
            _empty() if is_new else self.conversations.recent_messages(
                conversation_id, max(1, self.settings.assistant_max_history // 2)),
            self.budget.usage(primaries) if self.llm else _none(),
        )
        # Modelos con tope disponible hoy: principal → respaldo. Vacío = respaldo determinista.
        extract_models = self.budget.allowed(self.settings.gemini_extract_model, usage) if self.llm else []
        reply_models = self.budget.allowed(self.settings.gemini_chat_model, usage) if self.llm else []
        timings["load"] = int((time.monotonic() - mark) * 1000)
        mark = time.monotonic()

        # Datos personales fuera antes de extraer, enviar a la IA o guardar.
        message, redacted = redact_personal_data(" ".join((message or "").split()))
        warnings: list[str] = ["PERSONAL_DATA_REDACTED"] if redacted else []
        models: list[str] = []  # un modelo por llamada al LLM (para los topes diarios)
        fallback: str | None = None

        # 1-2. Extraer y validar
        options = [ChatOption(**o) for o in pending.get("options") or []]
        extraction = await self._extract_deterministic(message, choice_option_id, slots, pending, options)
        if extract_models and message and self._needs_ai_extraction(extraction, slots, options):
            # Sin opciones pendientes se ofrecen los rubros alternativos ("¿y si tuviera mesas?").
            offered = [o.as_dict() for o in options] or pending.get("alternatives") or []
            ai = None
            for index, model in enumerate(extract_models):
                # Fallar rápido en el principal (pasa al respaldo); un reintento solo en el último.
                retries = 1 if index == len(extract_models) - 1 else 0
                per_try = self.settings.ai_input_interpreter_timeout_seconds
                try:
                    ai = await asyncio.wait_for(
                        self.interpreter.interpret_turn(
                            message, offered, model=model, timeout_seconds=per_try, max_retries=retries),
                        timeout=per_try * (retries + 1) + 2,
                    )
                    models.append(model)
                    break
                except (InputInterpreterError, asyncio.TimeoutError) as exc:
                    logger.warning("chat_extraction_failed model=%s (%s)", model, type(exc).__name__)
            if ai is None:
                warnings.append("AI_INPUT_INTERPRETER_UNAVAILABLE")
            else:
                self._merge_ai(extraction, ai, slots)
                if ai.get("rejected_candidate_count"):
                    warnings.append("AI_INPUT_INTERPRETER_CANDIDATE_REJECTED")
        if extraction.intent is None:
            extraction.intent = "datos_del_caso" if extraction.has_case_data() else (
                "pregunta" if resolved_activity(case) else "datos_del_caso"
            )

        timings["extract"] = int((time.monotonic() - mark) * 1000)
        mark = time.monotonic()
        # 3. Evaluar el caso si cambió algún dato
        before_fields = {name: slots.get(name) for name in PANEL_FIELDS}
        changed = self._apply(extraction, slots)
        field_changes = record_changes(slots, before_fields, origin="chat", methods=extraction.sources)
        case_changed = False
        previous_case = case
        linked_runs: list[uuid.UUID] = []
        if changed and (slots["address"] or slots["activity_code"] or slots["activity_text"]):
            new_case = await self._evaluate(slots, request_id)
            if new_case is not None:
                case, case_changed = new_case, True
                run_id = (new_case.get("trace") or {}).get("query_run_id")
                if run_id:
                    case_run_id = uuid.UUID(str(run_id))
                    linked_runs.append(case_run_id)
                warnings.extend(w for w in new_case.get("warnings") or [] if w == "ACTIVITY_CONFIRMATION_REQUIRED")

        timings["evaluate"] = int((time.monotonic() - mark) * 1000)
        mark = time.monotonic()
        # 4. Estado determinista
        options = await self._options(case) if activity_candidates(case) else []
        state = compute_state(slots, case, options)
        alias = self._common_alias(case) or pending.get("activity_alias")
        alternatives = [o.as_dict() for o in options] or pending.get("alternatives") or []
        chosen = resolved_activity(case)
        if case_changed and chosen and chosen.get("code") not in {a["option_id"] for a in alternatives}:
            # Rubro al que se llegó sin ambigüedad ("cafetería para llevar"): se guardan igual los
            # rubros que comparten su alias general, para "¿y si tuviera mesas?".
            group = await self.activities.ambiguity_group(str(chosen["code"]))
            alternatives = [o.as_dict() for o in await self._options_for(group["candidates"])] if group else []
            alias = group["alias"] if group else None
        pending = {
            "options": [o.as_dict() for o in state.options],
            # Alias del último rubro ambiguo: "cafetería" + "para llevar" desambigua sin IA.
            "activity_alias": alias,
            # Rubros alternativos del caso para "¿y si fuera con mesas?".
            "alternatives": alternatives,
        }

        timings["state"] = int((time.monotonic() - mark) * 1000)
        mark = time.monotonic()
        # 5. Responder
        history = [
            m for user_msg, reply in recent
            for m in (ChatMessage("user", user_msg), ChatMessage("assistant", cites.strip_markers(reply)))
            if m.content
        ]
        reply: dict[str, Any]
        quick_replies: list[dict[str, str]] = []
        assistant_run_id: uuid.UUID | None = None
        assistant_model: str | None = None
        ask_assistant = (
            state.state == CASE_READY and not case_changed and extraction.intent == "pregunta" and message
        )
        if ask_assistant and case_run_id is not None:
            summary = conversation.get("case_file_summary") or {}
            question = message
            if summary.get("paso_actual_titulo") and not message.startswith("Sobre el paso"):
                question = f'Sobre el paso "{summary["paso_actual_titulo"]}" del trámite: {message}'[:1000]
            result = await self.assistant.answer(
                query_run_id=case_run_id, question=question, request_id=request_id, history=history, persist=True,
            )
            assistant_run_id = result.query_run_id
            if assistant_run_id:
                linked_runs.append(assistant_run_id)
            # La respuesta del asistente ya cuenta en su tope (query_runs): no se suma a `models`.
            assistant_model = result.model
            warnings.extend(result.warnings)
            kind = {"ok": "answer", "no_evidence": "no_evidence", "unsupported": "no_evidence"}.get(
                result.status, "unavailable")
            reply = {"kind": kind, "text": result.answer, "notices": [], "citations": result.citations}
            if result.retry_after_seconds:
                reply["retry_after_seconds"] = round(result.retry_after_seconds)
        else:
            text, labels = None, {}
            for index, model in enumerate(reply_models):
                try:
                    generated = await self.llm.generate_json(
                        timeout_seconds=self.settings.ai_chat_timeout_seconds,
                        max_retries=1 if index == len(reply_models) - 1 else 0,
                        system=CHAT_SYSTEM_PROMPT,
                        user=build_reply_input(state, history, message, case_changed=case_changed,
                                               changes=case_changes(previous_case, case) if case_changed else [],
                                               intent=extraction.intent,
                                               case_file=conversation.get("case_file_summary")),
                        schema=ChatReply,
                        model=model,
                    )
                    models.append(model)
                    text = generated.text.strip()
                    labels = {e.option_id: e.label.strip() for e in generated.etiquetas}
                    break
                except Exception as exc:  # noqa: BLE001 - incluye AIProviderError y salidas inválidas
                    logger.warning("chat_reply_failed model=%s (%s)", model, type(exc).__name__)
            if text is None:
                fallback = "deterministic"
            if text is None:
                text = fallback_reply(state, case_changed=case_changed)
            # Las marcas [n] no aplican fuera del asistente; [caso] solo con un caso evaluado.
            check = cites.validate_citations(text, 0)
            text = check.text if state.state == CASE_READY else cites.strip_markers(text)
            citations = []
            if state.state == CASE_READY and check.cites_case:
                citations = [{
                    "n": cites.CASE_MARKER, "source_code": "CASO",
                    "title": "Resultado de la consulta territorial (flujo determinista)", "official": True,
                    "sources": [s.get("code") for s in (case or {}).get("sources") or [] if s.get("code")],
                }]
            notices = []
            if state.state == CASE_READY and case_changed and state.case_context:
                notice = case_notice(state.case_context)
                if notice:
                    notices.append({"code": notice[0], "text": notice[1]})
            kind = self._reply_kind(state, case_changed, extraction.intent)
            quick_replies = [
                {"option_id": o.option_id, "label": (labels.get(o.option_id) or o.name)[:80]}
                for o in state.options
            ]
            reply = {"kind": kind, "text": text, "notices": notices, "citations": citations}

        timings["reply"] = int((time.monotonic() - mark) * 1000)
        mark = time.monotonic()
        llm_calls = len(models)
        if self.budget.backup_model and self.budget.backup_model in models:
            warnings.append("AI_BACKUP_MODEL_USED")
        used_models = list(dict.fromkeys([*models, *([assistant_model] if assistant_model else [])]))
        latency_ms = int((time.monotonic() - started) * 1000)
        turn = {
            "request_id": request_id, "user_message": message, "choice_option_id": choice_option_id,
            "reply_kind": reply["kind"], "reply_text": reply["text"], "quick_replies": quick_replies,
            "state": state.state, "missing": state.missing, "extraction": extraction.as_dict(),
            "case_run_id": case_run_id if case_changed else None, "assistant_run_id": assistant_run_id,
            "llm_calls": llm_calls, "models": models, "fallback": fallback, "latency_ms": latency_ms,
        }
        persistence = "stored"
        turn_id: uuid.UUID | None = None
        try:
            turn_id = await self.conversations.save_turn(
                conversation_id=conversation_id, slots=slots, pending=pending,
                current_case_run_id=case_run_id, turn=turn, linked_run_ids=linked_runs,
            )
        except Exception:  # noqa: BLE001 - la respuesta no se pierde si falla la auditoría
            logger.exception("chat_turn_persist_failed request_id=%s", request_id)
            persistence = "unavailable"

        timings["save"] = int((time.monotonic() - mark) * 1000)
        logger.info("chat turn state=%s kind=%s missing=%s llm_calls=%d fallback=%s latency_ms=%d stages_ms=%s",
                    state.state, reply["kind"], state.missing, llm_calls, fallback, latency_ms, timings)
        return {
            "contract_version": CONTRACT_VERSION,
            "conversation_id": str(conversation_id),
            "turn_id": str(turn_id) if turn_id else None,
            "request_id": str(request_id),
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "state": state.state,
            "reply": reply,
            "quick_replies": quick_replies,
            "missing": state.missing,
            "pending_checks": state.pending_checks,
            "address_not_found": state.address_not_found,
            "case_fields": case_fields(slots),
            "changes": field_changes,
            "case_changed": case_changed,
            "case": case if case_changed else None,
            "warnings": list(dict.fromkeys(warnings)),
            "execution": {"ai_used": bool(used_models), "models": used_models, "fallback": fallback},
            "trace": {"query_run_id": str(assistant_run_id or case_run_id) if (assistant_run_id or case_run_id) else None,
                      "persistence_status": persistence, "latency_ms": latency_ms,
                      "stages_ms": timings},
        }

    async def history(self, conversation_id: uuid.UUID) -> dict[str, Any]:
        conversation = await self.conversations.get(conversation_id)
        if conversation is None:
            raise ConversationNotFoundError(str(conversation_id))
        case_run_id = conversation.get("current_case_run_id")
        case = await self.conversations.get_case(case_run_id) if case_run_id else None
        turns = await self.conversations.list_turns(conversation_id)
        return {
            "contract_version": CONTRACT_VERSION,
            "conversation_id": str(conversation_id),
            "state": turns[-1]["state"] if turns else "collecting",
            "turns": turns,
            "case": case,
            "case_fields": case_fields({**empty_slots(), **(conversation.get("slots") or {})}),
        }

    async def apply_form_update(
        self, conversation_id: uuid.UUID, updates: dict[str, Any], request_id: uuid.UUID,
    ) -> dict[str, Any]:
        """Datos del caso cargados en el formulario del expediente (mismo modelo que el chat).

        Escribe los slots, reevalúa el caso con el mismo flujo determinista si cambió algo, y deja un
        turno de sistema en la conversación ("dato actualizado desde el formulario") para que el chat
        lo sepa. Entre chat y formulario gana el último valor declarado.
        """
        conversation = await self.conversations.get(conversation_id)
        if conversation is None:
            raise ConversationNotFoundError(str(conversation_id))
        slots = {**empty_slots(), **(conversation.get("slots") or {})}
        before = {name: slots.get(name) for name in PANEL_FIELDS}
        for name, value in updates.items():
            if name in PANEL_FIELDS:
                slots[name] = value
        changes = record_changes(slots, before, origin="form")
        case_run_id = conversation.get("current_case_run_id")
        case = await self.conversations.get_case(case_run_id) if case_run_id else None
        if not changes:
            return {"changes": [], "case": case, "case_changed": False}

        linked: list[uuid.UUID] = []
        case_changed = False
        if slots.get("address") or slots.get("activity_code") or slots.get("activity_text"):
            new_case = await self._evaluate(slots, request_id)
            if new_case is not None:
                case, case_changed = new_case, True
                run_id = (new_case.get("trace") or {}).get("query_run_id")
                if run_id:
                    case_run_id = uuid.UUID(str(run_id))
                    linked.append(case_run_id)
        state = compute_state(slots, case)
        labels = ", ".join(
            f"{c['field']}: {c['before'] if c['before'] is not None else 'sin dato'} → {c['after']}" for c in changes
        )
        turn = {
            "request_id": request_id, "user_message": "(formulario del expediente)", "choice_option_id": None,
            "reply_kind": "message", "reply_text": f"Datos actualizados desde el formulario del expediente: {labels}.",
            "quick_replies": [], "state": state.state, "missing": state.missing,
            "extraction": {"accepted": {c["field"]: c["after"] for c in changes}, "sources": {c["field"]: "form" for c in changes},
                           "intent": "datos_del_caso"},
            "case_run_id": case_run_id if case_changed else None, "assistant_run_id": None,
            "llm_calls": 0, "models": [], "fallback": None, "latency_ms": None,
        }
        await self.conversations.save_turn(
            conversation_id=conversation_id, slots=slots, pending=conversation.get("pending") or {},
            current_case_run_id=case_run_id, turn=turn, linked_run_ids=linked,
        )
        return {"changes": changes, "case": case, "case_changed": case_changed}

    # ------------------------------------------------------------ extracción
    async def _extract_deterministic(
        self,
        message: str,
        choice_option_id: str | None,
        slots: dict[str, Any],
        pending: dict[str, Any],
        options: list[ChatOption],
    ) -> TurnExtraction:
        ex = TurnExtraction(message=message)
        option_ids = {o.option_id for o in options}
        alternative_ids = {o["option_id"] for o in pending.get("alternatives") or []}
        if choice_option_id and choice_option_id in (option_ids | alternative_ids):
            ex.activity_code, ex.sources["activity_code"] = choice_option_id, "choice"
            ex.intent = "datos_del_caso"
        if not message:
            return ex

        address = extract_address(message)
        if address:
            ex.address, ex.sources["address"] = address, "deterministic"
        surface = extract_surface_m2(message)
        if surface is not None:
            ex.surface_m2, ex.sources["surface_m2"] = surface, "deterministic"
        for name, value in extract_premises(message).items():
            if value != slots.get(name):
                ex.premises[name], ex.sources[name] = value, "deterministic"

        if ex.activity_code is None:
            found = await self.activities.resolve_from_text(message)
            alias = pending.get("activity_alias")
            if found["status"] != "resolved" and alias:
                # "para llevar" no es un alias, pero "cafetería para llevar" sí: se prueba el alias del
                # rubro ambiguo con el mensaje y con cada fragmento ("En Corrientes 2500, para llevar").
                # Solo vale si resuelve a una opción vigente.
                for fragment in [message, *_FRAGMENT_SPLIT.split(message)]:
                    fragment = fragment.strip()
                    if not fragment:
                        continue
                    combined = await self.activities.resolve_from_text(f"{alias} {fragment}")
                    code = (combined.get("activity") or {}).get("code") if combined["status"] == "resolved" else None
                    if code and code in (option_ids | alternative_ids):
                        found = combined
                        break
            if found["status"] == "resolved":
                code = found["activity"]["code"]
                if code != slots.get("activity_code"):
                    ex.activity_code, ex.sources["activity_code"] = code, "deterministic"
            elif found["status"] == "ambiguous":
                codes = {c["code"] for c in found["candidates"]}
                # Mencionar de nuevo "cafetería" en una pregunta no reabre un rubro ya elegido.
                if slots.get("activity_code") not in codes:
                    ex.activity_text = found["candidates"][0].get("matched_alias") or message
                    ex.sources["activity_text"] = "deterministic"
        return ex

    @staticmethod
    def _needs_ai_extraction(ex: TurnExtraction, slots: dict[str, Any], options: list[ChatOption]) -> bool:
        """La IA se llama solo si la extracción determinista pudo haber dejado algo afuera:
        no encontró nada, hay que elegir rubro y no se resolvió, o falta la dirección y el
        mensaje trae números ("en Corrientes 2500 ya está…" no lo toma el patrón)."""
        if not ex.has_case_data():
            return True
        if options and ex.activity_code is None:
            return True
        address_known = bool(slots.get("address")) and not slots.get("address_error")
        return not address_known and ex.address is None and bool(re.search(r"\d", ex.message or ""))

    @staticmethod
    def _merge_ai(ex: TurnExtraction, ai: dict[str, Any], slots: dict[str, Any]) -> None:
        ex.intent = ai.get("intent") or ex.intent
        if ex.activity_code is None and ai.get("chosen_option_id"):
            ex.activity_code, ex.sources["activity_code"] = ai["chosen_option_id"], "ai"
        if ex.activity_code is None and ex.activity_text is None and ai.get("activity_candidates"):
            ex.activity_text, ex.sources["activity_text"] = ai["activity_candidates"][0]["text"], "ai"
        if ex.address is None and ai.get("address_candidate"):
            ex.address, ex.sources["address"] = ai["address_candidate"]["value"], "ai"
        for name in ("surface_m2", "street_width_m", "frontage_m"):
            if getattr(ex, name) is None and ai.get(name) is not None:
                setattr(ex, name, ai[name])
                ex.sources[name] = "ai"
        if ex.has_case_data() and ex.intent in ("charla", "fuera_de_alcance"):
            ex.intent = "datos_del_caso"

    @staticmethod
    def _apply(ex: TurnExtraction, slots: dict[str, Any]) -> bool:
        changed = False
        if ex.address is not None and ex.address != slots.get("address"):
            slots["address"], slots["address_error"] = ex.address, None
            changed = True
        if ex.activity_code is not None and ex.activity_code != slots.get("activity_code"):
            slots["activity_code"], slots["activity_text"] = ex.activity_code, None
            changed = True
        elif ex.activity_text is not None and ex.activity_text != slots.get("activity_text"):
            slots["activity_text"], slots["activity_code"] = ex.activity_text, None
            changed = True
        for name in ("surface_m2", "street_width_m", "frontage_m"):
            value = getattr(ex, name)
            if value is not None and value != slots.get(name):
                slots[name] = value
                changed = True
        for name, value in ex.premises.items():
            if value is not None and value != slots.get(name):
                slots[name] = value
                changed = True
        return changed

    # ------------------------------------------------------------- evaluación
    async def _evaluate(self, slots: dict[str, Any], request_id: uuid.UUID) -> dict[str, Any] | None:
        address = slots["address"] if not slots.get("address_error") else None
        try:
            return await self.territory_flow.resolve(
                query=None,
                activity_input=slots.get("activity_text") if not slots.get("activity_code") else None,
                activity_code=slots.get("activity_code"),
                address_input=address,
                confirm_activity=False,
                request_id=request_id,
                include_geometry=True,
                surface_m2=slots.get("surface_m2"),
                street_width_m=slots.get("street_width_m"),
                frontage_m=slots.get("frontage_m"),
                premises=premises_from_slots(slots),
            )
        except (AddressNotFoundError, ValueError):
            # La dirección no existe o no se puede interpretar: se le pide revisarla.
            slots["address_error"] = slots.get("address")
            return None
        except USIGClientError:
            logger.warning("chat_geocoding_unavailable request_id=%s", request_id)
            slots["address_error"] = slots.get("address")
            return None

    async def _options(self, case: dict[str, Any] | None) -> list[ChatOption]:
        """Candidatos de rubro con la vía de trámite de cada uno (lo que los distingue)."""
        return await self._options_for(activity_candidates(case))

    async def _options_for(self, candidates: list[dict[str, Any]]) -> list[ChatOption]:
        options: list[ChatOption] = []
        for candidate in candidates:
            procedure = None
            activity_id = int(candidate["id"])
            cached = self._procedure_cache.get(activity_id)
            if cached and time.monotonic() - cached[0] < 300:
                procedure = cached[1]
            else:
                try:
                    mapping = await self.mappings.for_activity(activity_id)
                    procedure = mapping.get("procedure_type_label")
                    self._procedure_cache[activity_id] = (time.monotonic(), procedure)
                except Exception:  # noqa: BLE001 - la vía es contexto, no bloquea la pregunta
                    logger.warning("chat_option_mapping_unavailable code=%s", candidate.get("code"))
            options.append(ChatOption(option_id=str(candidate["code"]), code=str(candidate["code"]),
                                      name=str(candidate.get("name")), procedure=procedure))
        return options

    @staticmethod
    def _common_alias(case: dict[str, Any] | None) -> str | None:
        aliases = {c.get("matched_alias") for c in activity_candidates(case) if c.get("matched_alias")}
        return aliases.pop() if len(aliases) == 1 else None

    @staticmethod
    def _reply_kind(state: ChatState, case_changed: bool, intent: str | None) -> str:
        if intent == "fuera_de_alcance" and not case_changed:
            return "out_of_scope"
        if case_changed and state.state == CASE_READY:
            return "case_result"
        if state.missing:
            return "clarification"
        return "message"
