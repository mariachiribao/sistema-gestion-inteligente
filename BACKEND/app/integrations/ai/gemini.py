"""Proveedor Google Gemini (SDK `google-genai`) para chat, salida JSON y embeddings.

Verificado contra la documentación oficial (nov. 2026):
- Modelos estables: gemini-3.8-flash, gemini-3.5-flash-lite, gemini-embedding-2.
- gemini-embedding-2 no admite `task_type`: la tarea va como prefijo del texto.
  Consulta: "task: search result | query: {q}" · Documento: "title: {t} | text: {x}"
  (con "title: none" si no hay título).
- Varias entradas en un mismo `contents` se agregan en UN embedding, salvo que cada
  una vaya en su propio `types.Content`: así se obtiene un vector por entrada.
- `output_dimensionality` admite 128–3072; los vectores truncados se normalizan.

Privacidad: nunca se loguea el contenido enviado ni recibido; solo modelo,
código de estado, intento y duración. No se envían request_id ni datos personales.
"""

from __future__ import annotations

import asyncio
import logging
import math
import random
import re
import time
from typing import Any

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import ValidationError

from app.integrations.ai.base import (
    AIOutputError,
    AIProviderError,
    AIQuotaError,
    Attachment,
    ChatMessage,
    EmbeddingInput,
    LLMResult,
    ModelAttempt,
    ModelT,
    TokenUsage,
)

logger = logging.getLogger(__name__)

# 429 se trata aparte (AIQuotaError): no se reintenta en chat, sí en embeddings.
_RETRYABLE_STATUS = {408, 500, 502, 503, 504}
_BACKOFF_BASE_SECONDS = 1.0
_BACKOFF_MAX_SECONDS = 8.0
# Tope de espera ante un 429 por ritmo (el plan gratuito sugiere ~20-60 s por minuto excedido).
_QUOTA_WAIT_MAX_SECONDS = 65.0
# Pausa de un modelo de chat/JSON después de un 429: las llamadas siguientes fallan al instante
# (y pasan al modelo de respaldo) en vez de volver a gastar un pedido contra una cuota agotada.
_QUOTA_COOLDOWN_DEFAULT_SECONDS = 60.0
_QUOTA_COOLDOWN_MAX_SECONDS = 600.0
_RETRY_DELAY = re.compile(r"retryDelay['\"]?\s*:\s*['\"]?(\d+(?:\.\d+)?)s|retry in (\d+(?:\.\d+)?)s", re.IGNORECASE)


def _retry_after(exc: BaseException) -> float | None:
    """Extrae el retryDelay que Gemini incluye en el cuerpo del 429 (sin loguear el cuerpo)."""
    match = _RETRY_DELAY.search(str(exc))
    if not match:
        return None
    return float(match.group(1) or match.group(2))


def _classify(exc: BaseException) -> AIProviderError:
    """Traduce errores del SDK/red a AIProviderError sin incluir contenido."""
    if isinstance(exc, AIProviderError):
        return exc
    if isinstance(exc, genai_errors.APIError):
        code = getattr(exc, "code", None)
        if code == 429:
            return AIQuotaError(
                "Gemini: cuota o límite de solicitudes agotado (429).", retry_after_seconds=_retry_after(exc)
            )
        return AIProviderError(
            f"Gemini respondió {code} ({getattr(exc, 'status', '') or type(exc).__name__}).",
            retryable=code in _RETRYABLE_STATUS,
            status_code=code,
        )
    if isinstance(exc, (asyncio.TimeoutError, httpx.TimeoutException)):
        return AIProviderError("Tiempo de espera agotado al llamar a Gemini.", retryable=True)
    if isinstance(exc, httpx.TransportError):
        return AIProviderError("Error de red al llamar a Gemini.", retryable=True)
    return AIProviderError(f"Fallo inesperado del cliente Gemini ({type(exc).__name__}).")


def _l2_normalize(values: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in values))
    return [v / norm for v in values] if norm > 0 else values


class GeminiProvider:
    """Implementa LLMProvider y EmbeddingProvider sobre un único cliente."""

    provider_name = "gemini"

    def __init__(
        self,
        *,
        api_key: str,
        chat_model: str,
        extract_model: str,
        chat_fallback_models: list[str] | tuple[str, ...] = (),
        chat_timeout_seconds: float | None = None,
        embedding_model: str,
        embedding_dimension: int,
        chat_thinking_level: str = "low",
        extract_thinking_level: str = "minimal",
        timeout_seconds: float = 30.0,
        max_retries: int = 2,
        chat_max_concurrency: int = 2,
        embed_max_concurrency: int = 2,
        chat_max_output_tokens: int = 2048,
        embedding_query_task: str = "search result",
        embedding_batch_size: int = 16,
        embedding_min_interval_seconds: float = 0.0,
        client: Any | None = None,
    ) -> None:
        if not api_key and client is None:
            raise ValueError("Falta GEMINI_API_KEY.")
        self.chat_model = chat_model
        self.extract_model = extract_model
        # Cadena de modelos de chat: si uno falla (timeout/429/5xx) se pasa al siguiente.
        self.chat_fallback_models = tuple(
            dict.fromkeys(m.strip() for m in chat_fallback_models if m and m.strip() and m.strip() != chat_model)
        )
        self.chat_timeout_seconds = chat_timeout_seconds or timeout_seconds
        self._cooldown_until: dict[str, float] = {}
        self.model = embedding_model  # EmbeddingProvider.model
        self.dimension = embedding_dimension
        self.chat_thinking_level = chat_thinking_level
        self.extract_thinking_level = extract_thinking_level
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.chat_max_output_tokens = chat_max_output_tokens
        self.embedding_query_task = embedding_query_task
        self.embedding_batch_size = embedding_batch_size
        self.embedding_min_interval_seconds = embedding_min_interval_seconds
        self._chat_semaphore = asyncio.Semaphore(chat_max_concurrency)
        self._embed_semaphore = asyncio.Semaphore(embed_max_concurrency)
        self._pace_lock = asyncio.Lock()
        self._last_embed_call = 0.0
        # Reintentos propios (con logs controlados): se desactivan los del SDK.
        self._client = client or genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=int(timeout_seconds * 1000),
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )

    # ------------------------------------------------------------------ helpers
    async def _call(
        self, operation: str, model: str, semaphore: asyncio.Semaphore, factory, timeout: float,
        max_retries: int | None = None,
        retry_on_quota: bool = False,
        retry_on_timeout: bool = True,
    ):
        """Ejecuta `factory()` con semáforo, timeout por intento, deadline total y backoff."""
        max_retries = self.max_retries if max_retries is None else max_retries
        # Embeddings esperan la cuota por minuto (retry_on_quota); chat y JSON no esperan.
        uses_cooldown = not retry_on_quota
        paused_for = self._cooldown_until.get(model, 0.0) - time.monotonic()
        if uses_cooldown and paused_for > 0:
            logger.warning("gemini_call op=%s model=%s status=cooldown remaining_s=%.0f", operation, model, paused_for)
            raise AIQuotaError(f"{model} en pausa por cuota", retry_after_seconds=paused_for)
        deadline = time.monotonic() + timeout * (max_retries + 1)
        attempt = 0
        while True:
            attempt += 1
            started = time.monotonic()
            try:
                async with semaphore:
                    result = await asyncio.wait_for(factory(), timeout=timeout)
                logger.info(
                    "gemini_call op=%s model=%s attempt=%d status=ok duration_ms=%.0f",
                    operation, model, attempt, (time.monotonic() - started) * 1000,
                )
                return result
            except Exception as exc:  # noqa: BLE001 - se clasifica y se decide reintento
                error = _classify(exc)
                logger.warning(
                    "gemini_call op=%s model=%s attempt=%d status=error code=%s retryable=%s duration_ms=%.0f",
                    operation, model, attempt, error.status_code, error.retryable,
                    (time.monotonic() - started) * 1000,
                )
                quota_wait = retry_on_quota and isinstance(error, AIQuotaError)
                if uses_cooldown and isinstance(error, AIQuotaError):
                    pause = getattr(error, "retry_after_seconds", None) or _QUOTA_COOLDOWN_DEFAULT_SECONDS
                    self._cooldown_until[model] = time.monotonic() + min(pause, _QUOTA_COOLDOWN_MAX_SECONDS)
                # 408/504 son el timeout del lado del servidor: mismo trato que un timeout local.
                timed_out = error.retryable and error.status_code in (None, 408, 504)
                if timed_out and not retry_on_timeout:
                    raise error from exc  # p. ej. chat: no hacer esperar otro timeout completo al usuario
                if not (error.retryable or quota_wait) or attempt > max_retries:
                    raise error from exc
                if quota_wait:
                    # Límite por minuto: esperar lo que indica el proveedor (no el backoff corto).
                    suggested = getattr(error, "retry_after_seconds", None) or _BACKOFF_MAX_SECONDS
                    delay = min(_QUOTA_WAIT_MAX_SECONDS, suggested + random.uniform(0.5, 2.0))
                    deadline = max(deadline, time.monotonic() + delay + timeout)
                    logger.warning("gemini_quota_wait op=%s model=%s wait_s=%.0f", operation, model, delay)
                else:
                    delay = min(_BACKOFF_MAX_SECONDS, _BACKOFF_BASE_SECONDS * 2 ** (attempt - 1))
                    delay += random.uniform(0, delay / 2)  # jitter
                if time.monotonic() + delay >= deadline:
                    raise error from exc
                await asyncio.sleep(delay)

    @staticmethod
    def _usage(response: Any) -> TokenUsage:
        meta = getattr(response, "usage_metadata", None)
        if meta is None:
            return TokenUsage()
        return TokenUsage(
            input_tokens=getattr(meta, "prompt_token_count", None),
            output_tokens=getattr(meta, "candidates_token_count", None),
        )

    @staticmethod
    def _text_or_raise(response: Any) -> tuple[str, str | None]:
        candidates = getattr(response, "candidates", None) or []
        finish = getattr(candidates[0], "finish_reason", None) if candidates else None
        finish_name = getattr(finish, "name", None) or (str(finish) if finish else None)
        text = getattr(response, "text", None)
        if not text or not text.strip():
            feedback = getattr(response, "prompt_feedback", None)
            block = getattr(feedback, "block_reason", None) if feedback else None
            raise AIOutputError(
                f"Gemini no devolvió texto (finish_reason={finish_name}, block_reason={block})."
            )
        return text, finish_name

    # ------------------------------------------------------------------ LLMProvider
    async def generate_text(
        self,
        *,
        system: str,
        messages: list[ChatMessage],
        model: str | None = None,
        max_output_tokens: int | None = None,
        timeout_seconds: float | None = None,
    ) -> LLMResult:
        model = model or self.chat_model
        contents = [
            types.Content(role="model" if m.role == "assistant" else "user", parts=[types.Part.from_text(text=m.content)])
            for m in messages
        ]
        config = types.GenerateContentConfig(
            system_instruction=system,
            max_output_tokens=max_output_tokens or self.chat_max_output_tokens,
            thinking_config=types.ThinkingConfig(thinking_level=self.chat_thinking_level),
        )
        timeout = timeout_seconds or self.chat_timeout_seconds
        # La cadena se aplica al modelo de chat por defecto; un modelo explícito va solo.
        chain = [model, *self.chat_fallback_models] if model == self.chat_model else [model]
        attempts: list[ModelAttempt] = []
        started_total = time.monotonic()
        last_error: AIProviderError | None = None

        for index, target in enumerate(chain):
            is_last = index == len(chain) - 1
            started = time.monotonic()
            try:
                response = await self._call(
                    "generate_text", target, self._chat_semaphore,
                    lambda target=target: self._client.aio.models.generate_content(
                        model=target, contents=contents, config=config
                    ),
                    timeout,
                    # Modelos intermedios: ningún reintento (un fallo pasa al siguiente modelo).
                    # Último modelo: un solo reintento ante 5xx o timeout (los timeouts observados son
                    # pedidos colgados que suelen resolverse al reintentar). El 429 nunca se reintenta.
                    # Peor caso para el usuario: 2 × AI_CHAT_TIMEOUT_SECONDS.
                    max_retries=min(self.max_retries, 1) if is_last else 0,
                    retry_on_timeout=is_last,
                )
                text, finish = self._text_or_raise(response)
            except AIProviderError as error:
                latency = int((time.monotonic() - started) * 1000)
                if isinstance(error, AIQuotaError):
                    outcome = "quota"
                elif isinstance(error, AIOutputError):
                    outcome = "output_error"
                elif error.status_code is None and error.retryable:
                    outcome = "timeout"
                else:
                    outcome = "error"
                attempts.append(ModelAttempt(target, outcome, error.status_code, latency))
                last_error = error
                can_continue = error.retryable or isinstance(error, AIQuotaError)
                if is_last or not can_continue:
                    break
                logger.warning("gemini_fallback from=%s to=%s outcome=%s", target, chain[index + 1], outcome)
                continue
            attempts.append(ModelAttempt(target, "ok", None, int((time.monotonic() - started) * 1000)))
            return LLMResult(
                text=text, model=target, usage=self._usage(response), finish_reason=finish,
                latency_ms=int((time.monotonic() - started_total) * 1000), attempts=tuple(attempts),
            )

        assert last_error is not None
        last_error.attempts = tuple(attempts)
        raise last_error

    async def generate_json(
        self,
        *,
        system: str,
        user: str,
        schema: type[ModelT],
        model: str | None = None,
        timeout_seconds: float | None = None,
        max_retries: int | None = None,
        attachments: list[Attachment] | None = None,
    ) -> ModelT:
        model = model or self.extract_model
        contents: Any = user
        if attachments:
            # Archivo(s) + instrucción. El contenido no se loguea (solo tipo y tamaño).
            contents = [
                *(types.Part.from_bytes(data=a.data, mime_type=a.mime_type) for a in attachments),
                types.Part.from_text(text=user),
            ]
            logger.info("gemini generate_json attachments=%s",
                        [(a.mime_type, len(a.data)) for a in attachments])
        config = types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_json_schema=schema.model_json_schema(),
            thinking_config=types.ThinkingConfig(thinking_level=self.extract_thinking_level),
            temperature=0,
        )
        response = await self._call(
            "generate_json", model, self._chat_semaphore,
            lambda: self._client.aio.models.generate_content(model=model, contents=contents, config=config),
            timeout_seconds or self.timeout_seconds,
            max_retries=max_retries,
            # Sin reintentos pedidos (chat con modelo de respaldo): un timeout pasa al siguiente modelo.
            retry_on_timeout=max_retries != 0,
        )
        text, _ = self._text_or_raise(response)
        try:
            return schema.model_validate_json(text)
        except ValidationError as exc:
            raise AIOutputError("La salida JSON de Gemini no cumple el esquema.") from exc

    # ------------------------------------------------------------------ EmbeddingProvider
    def format_query(self, text: str) -> str:
        return f"task: {self.embedding_query_task} | query: {text}"

    @staticmethod
    def format_document(item: EmbeddingInput) -> str:
        title = " ".join((item.title or "").split()) or "none"
        return f"title: {title} | text: {item.text}"

    async def _pace(self) -> None:
        if self.embedding_min_interval_seconds <= 0:
            return
        async with self._pace_lock:
            wait = self._last_embed_call + self.embedding_min_interval_seconds - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_embed_call = time.monotonic()

    def _vector(self, embedding: Any) -> list[float]:
        values = list(getattr(embedding, "values", None) or [])
        if len(values) != self.dimension:
            raise AIOutputError(
                f"Dimensión de embedding inesperada: {len(values)} (se esperaba {self.dimension})."
            )
        return _l2_normalize([float(v) for v in values])

    async def _embed(self, contents: Any, expected: int) -> list[list[float]]:
        await self._pace()
        config = types.EmbedContentConfig(output_dimensionality=self.dimension)
        response = await self._call(
            "embed", self.model, self._embed_semaphore,
            lambda: self._client.aio.models.embed_content(model=self.model, contents=contents, config=config),
            self.timeout_seconds,
            # En la ingesta un 429 por ritmo (por minuto) se resuelve esperando.
            retry_on_quota=True,
        )
        embeddings = list(getattr(response, "embeddings", None) or [])
        if len(embeddings) != expected:
            raise AIOutputError(f"Se esperaban {expected} embeddings y llegaron {len(embeddings)}.")
        return [self._vector(e) for e in embeddings]

    async def embed_query(self, text: str) -> list[float]:
        [vector] = await self._embed(self.format_query(text), expected=1)
        return vector

    async def embed_documents(self, items: list[EmbeddingInput]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(items), self.embedding_batch_size):
            batch = items[start:start + self.embedding_batch_size]
            # Un Content por documento → un vector por documento (si no, se agregan en uno).
            contents = [
                types.Content(parts=[types.Part.from_text(text=self.format_document(item))])
                for item in batch
            ]
            vectors.extend(await self._embed(contents, expected=len(batch)))
        return vectors

    async def close(self) -> None:
        aio = getattr(self._client, "aio", None)
        closer = getattr(aio, "aclose", None)
        if closer is not None:
            try:
                await closer()
            except Exception:  # noqa: BLE001 - el cierre no debe romper el shutdown
                logger.debug("No se pudo cerrar el cliente Gemini limpiamente.")
