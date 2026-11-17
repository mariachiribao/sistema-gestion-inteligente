"""Construye los proveedores de IA según la configuración.

Devuelve `None` cuando la IA no está configurada: los consumidores deben degradar
al modo determinista (intérprete) o responder `unavailable` (asistente).
Para sumar un proveedor nuevo: implementar los protocolos de `base.py` y agregar
una rama aquí.
"""

from __future__ import annotations

import logging

from app.core.config import Settings
from app.integrations.ai.base import EmbeddingProvider, LLMProvider

logger = logging.getLogger(__name__)


def _gemini(settings: Settings):
    from app.integrations.ai.gemini import GeminiProvider

    key = settings.gemini_key()
    if not key:
        logger.warning("AI_PROVIDER/EMBEDDING_PROVIDER=gemini pero GEMINI_API_KEY no está definida: IA deshabilitada.")
        return None
    return GeminiProvider(
        api_key=key,
        chat_model=settings.gemini_chat_model,
        extract_model=settings.gemini_extract_model,
        chat_fallback_models=settings.gemini_chat_fallback_list(),
        chat_timeout_seconds=settings.ai_chat_timeout_seconds,
        embedding_model=settings.embedding_model,
        embedding_dimension=settings.embedding_dimension,
        chat_thinking_level=settings.gemini_chat_thinking_level,
        extract_thinking_level=settings.gemini_extract_thinking_level,
        timeout_seconds=settings.ai_timeout_seconds,
        max_retries=settings.ai_max_retries,
        chat_max_concurrency=settings.ai_chat_max_concurrency,
        embed_max_concurrency=settings.ai_embed_max_concurrency,
        chat_max_output_tokens=settings.ai_chat_max_output_tokens,
        embedding_query_task=settings.embedding_query_task,
        embedding_batch_size=settings.embedding_batch_size,
        embedding_min_interval_seconds=settings.embedding_min_interval_seconds,
    )


def build_providers(settings: Settings) -> tuple[LLMProvider | None, EmbeddingProvider | None]:
    """(llm, embeddings). Si ambos son Gemini se comparte una sola instancia/cliente."""
    gemini = None
    if "gemini" in (settings.ai_provider, settings.embedding_provider):
        gemini = _gemini(settings)
    llm = gemini if settings.ai_provider == "gemini" else None
    embeddings = gemini if settings.embedding_provider == "gemini" else None
    logger.info(
        "ai_providers llm=%s embeddings=%s",
        getattr(llm, "provider_name", "none"), getattr(embeddings, "provider_name", "none"),
    )
    return llm, embeddings
