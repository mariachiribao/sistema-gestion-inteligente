"""Contratos de proveedores de IA, independientes del vendor.

El RAG y el intérprete de entrada dependen solo de estos protocolos. Para sumar
otro proveedor (p. ej. Claude) basta con implementarlos y registrarlo en
`factory.py`; no hay que tocar el RAG.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol, TypeVar, runtime_checkable

from pydantic import BaseModel

Role = Literal["user", "assistant"]
ModelT = TypeVar("ModelT", bound=BaseModel)


class AIProviderError(RuntimeError):
    """Fallo del proveedor. `retryable` indica si tiene sentido reintentar más tarde.

    El mensaje nunca incluye el contenido enviado al modelo.
    """

    def __init__(self, message: str, *, retryable: bool = False, status_code: int | None = None) -> None:
        super().__init__(message)
        self.retryable = retryable
        self.status_code = status_code
        # Intentos de la cadena de modelos (auditoría); lo completa el proveedor.
        self.attempts: tuple = ()


class AIQuotaError(AIProviderError):
    """429: cuota o límite de ritmo agotado (en el plan gratuito, por proyecto y por modelo).

    No conviene reintentar el mismo modelo con esperas largas: se pasa al siguiente
    modelo de la cadena o se informa "no disponible, reintentar más tarde".
    """

    def __init__(
        self, message: str, *, status_code: int | None = 429, retry_after_seconds: float | None = None
    ) -> None:
        super().__init__(message, retryable=False, status_code=status_code)
        # Espera sugerida por el proveedor (p. ej. retryDelay de Gemini) para límites por minuto.
        self.retry_after_seconds = retry_after_seconds


class AIOutputError(AIProviderError):
    """La respuesta llegó pero no cumple el contrato (vacía, bloqueada o JSON inválido)."""


@dataclass(frozen=True, slots=True)
class ChatMessage:
    role: Role
    content: str


@dataclass(frozen=True, slots=True)
class TokenUsage:
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(frozen=True, slots=True)
class ModelAttempt:
    """Un intento dentro de la cadena de modelos (para auditoría, sin contenido)."""

    model: str
    outcome: str  # ok | timeout | quota | error | output_error
    status_code: int | None = None
    latency_ms: int | None = None


@dataclass(frozen=True, slots=True)
class LLMResult:
    text: str
    model: str  # modelo que efectivamente respondió
    usage: TokenUsage = field(default_factory=TokenUsage)
    finish_reason: str | None = None
    latency_ms: int | None = None  # total, incluidos intentos fallidos
    attempts: tuple[ModelAttempt, ...] = ()


@dataclass(frozen=True, slots=True)
class Attachment:
    """Archivo para un modelo multimodal (p. ej. un PDF o una imagen del kit de muestra).

    Los logs y los errores nunca incluyen `data`: solo el tipo y el tamaño."""

    mime_type: str
    data: bytes

    def __repr__(self) -> str:  # sin contenido en trazas ni logs
        return f"Attachment(mime_type={self.mime_type!r}, size={len(self.data)})"


@dataclass(frozen=True, slots=True)
class EmbeddingInput:
    """Documento a embeber. `title` ayuda a ubicar el fragmento (ruta de encabezados)."""

    text: str
    title: str | None = None


@runtime_checkable
class LLMProvider(Protocol):
    provider_name: str

    async def generate_text(
        self,
        *,
        system: str,
        messages: list[ChatMessage],
        model: str | None = None,
        max_output_tokens: int | None = None,
        timeout_seconds: float | None = None,
    ) -> LLMResult: ...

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
        """Salida estructurada validada contra `schema` (pydantic). Lanza AIOutputError si no cumple.

        `max_retries=0` para fallar rápido y pasar a otro modelo (chat interactivo).
        `attachments`: archivos para modelos multimodales (extracción de documentos)."""
        ...

    async def close(self) -> None: ...


@runtime_checkable
class EmbeddingProvider(Protocol):
    provider_name: str
    model: str
    dimension: int

    async def embed_query(self, text: str) -> list[float]: ...

    async def embed_documents(self, items: list[EmbeddingInput]) -> list[list[float]]:
        """Un vector por documento, en el mismo orden."""
        ...

    async def close(self) -> None: ...
