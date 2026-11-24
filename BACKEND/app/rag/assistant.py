"""Asistente con RAG: responde preguntas de seguimiento sobre una consulta territorial.

Flujo:
  1. Carga la consulta territorial (query_run) → contexto determinista mínimo del caso.
  2. Recupera fragmentos del corpus (búsqueda híbrida) con la pregunta reescrita.
  3. Si el mejor fragmento no supera RAG_MIN_SIMILARITY → `no_evidence` sin llamar al LLM.
  4. Genera con reglas anti-alucinación; valida en el backend cada cita [n] / [caso].
  5. Registra la corrida (query_runs, execution_mode=ai_assisted) y la evidencia.

Estados: ok · no_evidence · unsupported (sin citas verificables) · unavailable (IA o RAG
no disponibles, cuota agotada).
"""

from __future__ import annotations

import logging
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

from app.core.config import Settings
from app.integrations.ai.base import AIProviderError, AIQuotaError, ChatMessage, EmbeddingProvider, LLMProvider
from app.rag import citations as cites
from app.rag.privacy import redact_personal_data
from app.rag.prompting import (
    NO_EVIDENCE_ANSWER,
    SYSTEM_PROMPT,
    build_case_context,
    build_messages,
    case_notice,
    fragments_sent,
    retrieval_query,
)
from app.repositories.ai_model import AIModelRepository
from app.repositories.assistant import AssistantRepository
from app.repositories.conversations import ConversationRepository
from app.repositories.rag import RagRepository, RetrievedChunk
from app.services.llm_budget import LLMBudget

logger = logging.getLogger(__name__)

UNAVAILABLE_MESSAGE = "El asistente no está disponible en este momento. Reintentá en unos minutos."
QUOTA_MESSAGE = "El asistente alcanzó su límite de uso por ahora. Reintentá en unos minutos."
BUDGET_MESSAGE = "El asistente alcanzó el límite de consultas de hoy. Volvé a intentarlo mañana."
UNSUPPORTED_MESSAGE = (
    "No pude respaldar una respuesta con las fuentes integradas. Reformulá la pregunta o consultá la fuente oficial."
)


class QueryRunNotFoundError(LookupError):
    """El query_run_id no corresponde a una consulta territorial existente."""


@dataclass(slots=True)
class AssistantResult:
    status: str
    answer: str
    citations: list[dict[str, Any]] = field(default_factory=list)
    sources: list[dict[str, Any]] = field(default_factory=list)
    model: str | None = None
    warnings: list[str] = field(default_factory=list)
    retry_after_seconds: float | None = None
    query_run_id: uuid.UUID | None = None
    persistence_status: str = "not_attempted"
    # Métricas internas (auditoría/evaluación; no se exponen en la API).
    retrieved: list[RetrievedChunk] = field(default_factory=list)  # fragmentos enviados al modelo
    candidates: list[RetrievedChunk] = field(default_factory=list)  # top-k completo de la búsqueda
    top_similarity: float | None = None
    latency_ms: int | None = None
    invalid_citations: int = 0


class AssistantService:
    def __init__(
        self,
        settings: Settings,
        llm: LLMProvider | None,
        embeddings: EmbeddingProvider | None,
        *,
        rag: RagRepository | None = None,
        runs: AssistantRepository | None = None,
        models: AIModelRepository | None = None,
        budget: LLMBudget | None = None,
    ) -> None:
        self.settings = settings
        self.llm = llm
        self.embeddings = embeddings
        self.rag = rag or RagRepository()
        self.runs = runs or AssistantRepository()
        self.models = models or AIModelRepository()
        self.budget = budget or LLMBudget(settings, conversations=ConversationRepository(), assistant_runs=self.runs)

    async def answer(
        self,
        *,
        query_run_id: uuid.UUID,
        question: str,
        request_id: uuid.UUID,
        history: list[ChatMessage] | None = None,
        persist: bool = True,
    ) -> AssistantResult:
        """`history=None` (uso normal): la conversación se lee de la base por parent_query_run_id.

        Pasar `history` explícito solo tiene sentido para la evaluación (sin persistencia).
        """
        started = time.monotonic()
        started_at = datetime.now(timezone.utc)
        parent = await self.runs.get_parent_run(query_run_id)
        if parent is None:
            raise QueryRunNotFoundError(str(query_run_id))
        parent_response = parent["response_json"] or {}
        case = build_case_context(parent_response)
        # Datos personales fuera antes de embeber, enviar a la IA o guardar (plan gratuito).
        question, redacted = redact_personal_data(question)
        if history is None:
            history = []
            for previous_question, previous_answer in await self.runs.get_conversation(
                parent["id"], self.settings.assistant_max_history
            ):
                history += [ChatMessage("user", previous_question), ChatMessage("assistant", previous_answer)]
        # Las citas de respuestas previas remiten a otros fragmentos: no se reenvían al modelo.
        history = [
            ChatMessage(m.role, cites.strip_markers(m.content)) if m.role == "assistant" else m
            for m in history[-self.settings.assistant_max_history:]
        ]

        case_sources = [s for s in parent_response.get("sources") or [] if isinstance(s, dict)]
        result, chat_model_id, embedding_model_id, usage = await self._run(question, history, case, case_sources)
        result.latency_ms = int((time.monotonic() - started) * 1000)
        if redacted:
            result.warnings.append("PERSONAL_DATA_REDACTED")

        if persist:
            result.query_run_id, result.persistence_status = await self._persist(
                request_id, parent, question, history, result, chat_model_id, embedding_model_id, usage, started_at
            )
        logger.info(
            "assistant status=%s model=%s fragments=%d cited=%d top_similarity=%s latency_ms=%d",
            result.status, result.model, len(result.retrieved), len(result.citations),
            f"{result.top_similarity:.3f}" if result.top_similarity is not None else None, result.latency_ms,
        )
        return result

    async def _run(self, question, history, case, case_sources):
        if not self.settings.rag_enabled or self.embeddings is None or self.llm is None:
            return AssistantResult("unavailable", UNAVAILABLE_MESSAGE, warnings=["ASSISTANT_DISABLED"]), None, None, None
        embedding_model_id = await self.models.id_for(
            self.embeddings.provider_name, self.embeddings.model, "embedding"
        )
        if embedding_model_id is None:
            return (AssistantResult("unavailable", UNAVAILABLE_MESSAGE, warnings=["CORPUS_NOT_INGESTED"]),
                    None, None, None)

        # 1. Recuperación
        try:
            vector = await self.embeddings.embed_query(retrieval_query(question, history, case))
        except AIQuotaError as error:
            return (AssistantResult("unavailable", QUOTA_MESSAGE, warnings=["AI_QUOTA_EXHAUSTED"],
                                    retry_after_seconds=error.retry_after_seconds), None, embedding_model_id, None)
        except AIProviderError:
            return (AssistantResult("unavailable", UNAVAILABLE_MESSAGE, warnings=["AI_PROVIDER_UNAVAILABLE"]),
                    None, embedding_model_id, None)
        chunks = await self.rag.search(
            query_embedding=vector, query_text=question, model_id=embedding_model_id,
            top_k=self.settings.rag_top_k, rrf_k=self.settings.rag_rrf_k,
        )
        top_similarity = max((c.similarity for c in chunks if c.similarity is not None), default=None)

        # 2. Umbral de evidencia: sin fragmentos relevantes no se llama al LLM.
        if top_similarity is None or top_similarity < self.settings.rag_min_similarity:
            return (AssistantResult("no_evidence", NO_EVIDENCE_ANSWER, retrieved=chunks, candidates=chunks,
                                    top_similarity=top_similarity),
                    None, embedding_model_id, None)
        relevant = [c for c in chunks if c.similarity is None or c.similarity >= self.settings.rag_min_similarity * 0.9]
        relevant = relevant[:fragments_sent(relevant, self.settings.rag_max_context_chars)]

        # 3. Topes diarios por modelo (la cuota del plan gratuito es por modelo y del proyecto: se
        #    protege a todos los usuarios de que unos pocos la agoten). Principal → respaldo.
        allowed = await self.budget.allowed_models(self.settings.gemini_chat_model)
        if not allowed:
            return (AssistantResult("unavailable", BUDGET_MESSAGE, warnings=["ASSISTANT_DAILY_LIMIT_REACHED"],
                                    retrieved=relevant, candidates=chunks, top_similarity=top_similarity),
                    None, embedding_model_id, None)

        # 4. Generación: si un modelo falla por cuota, caída o timeout, se prueba el siguiente.
        messages = build_messages(question, history, case, relevant, self.settings.rag_max_context_chars)
        reply = None
        last_error: AIProviderError | None = None
        for model in allowed:
            try:
                reply = await self.llm.generate_text(system=SYSTEM_PROMPT, messages=messages, model=model)
                break
            except AIProviderError as error:
                last_error = error
                logger.warning("assistant_model_failed model=%s error=%s", model, type(error).__name__)
        if reply is None:
            if isinstance(last_error, AIQuotaError):
                return (AssistantResult("unavailable", QUOTA_MESSAGE, warnings=["AI_QUOTA_EXHAUSTED"],
                                        retry_after_seconds=last_error.retry_after_seconds, retrieved=relevant,
                                        top_similarity=top_similarity), None, embedding_model_id, None)
            return (AssistantResult("unavailable", UNAVAILABLE_MESSAGE, warnings=["AI_PROVIDER_UNAVAILABLE"],
                                    retrieved=relevant, top_similarity=top_similarity), None, embedding_model_id, None)
        chat_model_id = await self.models.ensure(getattr(self.llm, "provider_name", "unknown"), reply.model, "chat")

        # 5. Validación de citas
        check = cites.validate_citations(reply.text, len(relevant))
        usage = {"input_tokens": reply.usage.input_tokens, "output_tokens": reply.usage.output_tokens,
                 "model_latency_ms": reply.latency_ms,
                 "attempts": [asdict(a) for a in reply.attempts]}
        warnings = ["ASSISTANT_INVALID_CITATIONS_REMOVED"] if check.invalid_markers else []
        if self.budget.backup_model and reply.model == self.budget.backup_model:
            warnings.append("AI_BACKUP_MODEL_USED")
        if check.has_valid_citations and check.has_content:
            official = await self.rag.sources_by_display_code(
                {code for n in check.cited_fragments for code in relevant[n - 1].metadata.get("cited_sources", [])}
            )
            related = await self.rag.related_codes({relevant[n - 1].source_code for n in check.cited_fragments})
            result = AssistantResult(
                "ok", check.text,
                citations=cites.build_citations(check, relevant, official, case_sources),
                sources=cites.build_sources(check, relevant, official, related, case_sources),
                model=reply.model, warnings=warnings,
            )
        elif cites.declares_no_evidence(check.text):
            result = AssistantResult("no_evidence", NO_EVIDENCE_ANSWER, model=reply.model, warnings=warnings)
        else:
            result = AssistantResult("unsupported", UNSUPPORTED_MESSAGE, model=reply.model,
                                     warnings=[*warnings, "ASSISTANT_ANSWER_WITHOUT_CITATIONS"])
            usage["unsupported_answer"] = check.text  # auditoría interna; no se devuelve al usuario
        notice = case_notice(case) if result.status == "ok" else None
        if notice:
            warning, text = notice
            result.answer = f"{text}\n\n{result.answer}"
            result.warnings.append(warning)
        result.retrieved = relevant
        result.candidates = chunks
        result.top_similarity = top_similarity
        result.invalid_citations = check.invalid_markers
        return result, chat_model_id, embedding_model_id, usage

    async def _persist(self, request_id, parent, question, history, result, chat_model_id, embedding_model_id,
                       usage, started_at) -> tuple[uuid.UUID | None, str]:
        cited_ids = {c.get("chunk_id") for c in result.citations if c.get("chunk_id")}
        evidence = [
            {"evidence_type": "document_chunk_cited" if c.chunk_id in cited_ids else "document_chunk_retrieved",
             "document_chunk_id": c.chunk_id, "source_version_id": c.source_version_id, "score": c.similarity}
            for c in result.retrieved
        ]
        try:
            run_id = await self.runs.record_run(
                request_id=request_id,
                parent_query_run_id=parent["id"],
                activity_id=parent.get("activity_id"),
                question=question,
                status="completed" if result.status == "ok" else "partial" if result.status != "unavailable" else "failed",
                answer=result.answer,
                chat_model_id=chat_model_id,
                embedding_model_id=embedding_model_id,
                request_payload={"question_chars": len(question), "history_turns": len(history)},
                response_payload={
                    "status": result.status, "model": result.model, "citations": result.citations,
                    "sources": result.sources, "warnings": result.warnings, "latency_ms": result.latency_ms,
                    "top_similarity": result.top_similarity, "invalid_citations": result.invalid_citations,
                    "usage": usage,
                },
                evidence=evidence,
                started_at=started_at,
            )
            return run_id, "stored"
        except Exception:  # noqa: BLE001 - la respuesta no se pierde si falla la auditoría
            logger.exception("assistant_audit_failed request_id=%s", request_id)
            return None, "unavailable"
