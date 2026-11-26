"""Configuración central del backend mediante variables de entorno."""

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app import __version__

_BACKEND_DIR = Path(__file__).resolve().parents[2]


def _env_files() -> tuple[Path, ...]:
    files = [_BACKEND_DIR / ".env"]
    overlay = os.getenv("SGI_ENV_FILE")
    if overlay:
        overlay_path = Path(overlay)
        files.append(overlay_path if overlay_path.is_absolute() else _BACKEND_DIR / overlay_path)
    return tuple(files)


class Settings(BaseSettings):
    project_name: str = "Sistema de Gestión Inteligente"
    app_env: str = "local"
    log_level: str = "INFO"

    # Database
    database_url: str | None = None
    db_min_size: int = 1
    db_max_size: int = 5
    db_timeout_seconds: float = 5.0

    # USIG
    usig_rest_url: str = "https://ws.usig.buenosaires.gob.ar/rest"
    usig_root_url: str = "https://ws.usig.buenosaires.gob.ar"
    usig_geocoder_url: str = "https://ws.usig.buenosaires.gob.ar/geocoder/2.2"
    usig_timeout_seconds: float = 10.0
    usig_max_retries: int = 2
    usig_max_concurrency: int = 8
    usig_cache_ttl_hours: int = 24
    usig_partial_cache_ttl_hours: int = 1

    # --- IA -------------------------------------------------------------------
    # La IA nunca es fuente de verdad: interpreta la entrada y redacta respuestas
    # sobre datos deterministas y fragmentos recuperados. Sin proveedor
    # configurado, el flujo determinista sigue funcionando.
    ai_provider: Literal["gemini", "none"] = "none"
    gemini_api_key: SecretStr | None = None
    # Por defecto flash-lite: en el plan gratuito, 3.8-flash tardó ~26 s por respuesta
    # (y devolvió 504) en las pruebas del 17/11/2026. Ver docs/OPERACION.md §5.1.
    gemini_chat_model: str = "gemini-3.5-flash-lite"     # respuestas del asistente (RAG)
    gemini_extract_model: str = "gemini-3.5-flash-lite"  # extracción actividad/dirección/m²
    # Cadena de alternativos (separados por coma) si el de chat falla, excede
    # AI_CHAT_TIMEOUT_SECONDS o agota su cuota. Vacío = sin alternativos.
    gemini_chat_fallback_models: str = ""
    # gemini-3.8-flash no admite "minimal"; flash-lite sí (ver docs de thinking).
    gemini_chat_thinking_level: Literal["minimal", "low", "medium", "high"] = "low"
    gemini_extract_thinking_level: Literal["minimal", "low", "medium", "high"] = "minimal"
    ai_timeout_seconds: float = 30.0
    ai_chat_timeout_seconds: float = 15.0
    ai_max_retries: int = 2
    ai_chat_max_concurrency: int = 2
    ai_embed_max_concurrency: int = 2
    ai_chat_max_output_tokens: int = 2048

    # Extracción inicial con IA (opcional): debe fallar rápido y caer al modo determinista.
    ai_input_interpreter_enabled: bool = False
    ai_input_interpreter_timeout_seconds: float = 12.0

    # --- Embeddings -------------------------------------------------------------
    embedding_provider: Literal["gemini", "none"] = "none"
    embedding_model: str = "gemini-embedding-2"
    # Debe coincidir con la columna document_chunks.embedding halfvec(N).
    embedding_dimension: int = 1024
    # gemini-embedding-2 no usa task_type: la tarea va en el texto
    # ("task: <tarea> | query: ..."). Valores documentados para recuperación:
    # "search result" o "question answering".
    embedding_query_task: Literal["search result", "question answering"] = "search result"
    embedding_batch_size: int = 16
    # Pausa mínima entre llamadas de embeddings (control de ritmo en la ingesta).
    embedding_min_interval_seconds: float = 0.0

    # --- RAG / asistente ----------------------------------------------------------
    rag_enabled: bool = False
    rag_top_k: int = 8
    rag_rrf_k: int = 50
    # Similitud coseno mínima del mejor fragmento; por debajo → no_evidence (sin LLM).
    # No se usa el puntaje RRF: depende solo del ranking (siempre hay un "primero").
    # Calibrado con tests/rag_eval.jsonl (ver docs/ESTADO.md).
    rag_min_similarity: float = 0.68
    rag_max_chunk_chars: int = 2500
    rag_max_context_chars: int = 12000
    assistant_max_question_chars: int = 1000
    assistant_max_history: int = 10
    # Tope de respuestas del LLM por día (reinicio a la medianoche del Pacífico, como la cuota de
    # Gemini). 0 = sin tope. Ajustar a los límites reales del proyecto en AI Studio.
    assistant_daily_llm_limit: int = 200
    # Modelo de respaldo (otra cuota de Gemini): se usa si el principal falla o llega a su tope diario,
    # con un tope propio. Vacío = sin respaldo. Aplica al chat y al asistente.
    gemini_backup_model: str = "gemini-3.1-flash-lite"
    ai_backup_daily_limit: int = 100
    # Chat conversacional (POST /api/v1/chat). Los topes diarios cuentan también sus llamadas al LLM.
    chat_enabled: bool = True
    # Expediente simulado (tramitación asistida exprés 1.5.3). Ver docs/api/EXPEDIENTE.md.
    case_files_enabled: bool = True
    case_file_ttl_hours: int = 72          # vencimiento deslizante desde la última actividad
    case_file_max_upload_bytes: int = 4 * 1024 * 1024
    # Solo archivos del kit de muestra (lista blanca por sha256). Desactivarlo enviaría documentos
    # arbitrarios a Gemini (plan gratuito): solo para pruebas locales del equipo.
    case_files_kit_only: bool = True
    ai_extraction_timeout_seconds: float = 30.0

    # Rate limiting (en memoria, por proceso; ver app/core/rate_limit.py)
    rate_limit_enabled: bool = True
    rate_limit_default_per_minute: int = 120
    rate_limit_territory_per_minute: int = 30
    rate_limit_assistant_per_minute: int = 10
    rate_limit_chat_per_minute: int = 20
    rate_limit_case_files_per_minute: int = 30
    # Cantidad de proxies confiables delante de la API (0 = usar la IP de la conexión).
    trusted_proxy_hops: int = 0
    # Secreto compartido con el servidor del frontend (server actions en Cloudflare). Con él,
    # el frontend informa la IP real del usuario en X-SGI-Client-IP y el límite se aplica por
    # usuario y no a la IP de Cloudflare, compartida por todos. Vacío = desactivado.
    frontend_proxy_secret: SecretStr | None = None

    # Territory
    territory_land_use_limit: int = 20
    # Fuente oficial de polígonos catastrales local/montada. USIG geocodifica y
    # devuelve SMP; no se asume que exponga polígonos con el endpoint /smp.
    parcel_geometry_source_path: str | None = None
    parcel_geometry_source_layer: str | None = None
    # Debe apuntar a source_versions.id de sources.code='parcelas' correspondiente
    # al mismo fichero montado. El servicio no cachea geometría sin esa procedencia explícita.
    parcel_geometry_source_version_id: int | None = None
    parcel_geometry_cache_on_resolve: bool = True

    # HTTP / security
    cors_origins: str = (
        "http://localhost:5173,http://localhost:3000"
    )
    allowed_hosts: str = ""

    # Documentation
    # Fail closed: la documentación interactiva solo se habilita explícitamente.
    docs_enabled: bool = False

    model_config = SettingsConfigDict(
        # `.env` siempre; `SGI_ENV_FILE` (opcional, explícito) lo sobrescribe,
        # p. ej. SGI_ENV_FILE=.env.local para apuntar a Supabase local.
        env_file=_env_files(),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @field_validator(
        "db_min_size",
        "db_max_size",
        "usig_max_concurrency",
        "ai_chat_max_concurrency",
        "ai_embed_max_concurrency",
        "ai_chat_max_output_tokens",
        "embedding_dimension",
        "embedding_batch_size",
        "rag_rrf_k",
        "assistant_max_question_chars",
        "assistant_max_history",
        "rag_top_k",
        "rag_max_chunk_chars",
        "rag_max_context_chars",
        "territory_land_use_limit",
        "rate_limit_default_per_minute",
        "rate_limit_territory_per_minute",
        "rate_limit_assistant_per_minute",
        "rate_limit_chat_per_minute",
        "rate_limit_case_files_per_minute",
        "case_file_ttl_hours",
        "case_file_max_upload_bytes",
    )
    @classmethod
    def validate_positive_ints(cls, value: int) -> int:
        if value < 1:
            raise ValueError("debe ser mayor que 0")
        return value

    @field_validator(
        "db_timeout_seconds",
        "usig_timeout_seconds",
        "ai_timeout_seconds",
        "ai_chat_timeout_seconds",
        "ai_input_interpreter_timeout_seconds",
        "ai_extraction_timeout_seconds",
    )
    @classmethod
    def validate_positive_floats(cls, value: float) -> float:
        if value <= 0:
            raise ValueError("debe ser mayor que 0")
        return value

    @model_validator(mode="after")
    def validate_cross_field_constraints(self) -> "Settings":
        if self.trusted_proxy_hops < 0:
            raise ValueError("trusted_proxy_hops no puede ser negativo")

        proxy_secret = self.frontend_proxy_key()
        if proxy_secret is not None and len(proxy_secret) < 32:
            raise ValueError("frontend_proxy_secret debe tener al menos 32 caracteres")

        if self.db_max_size < self.db_min_size:
            raise ValueError(
                "db_max_size debe ser >= db_min_size"
            )

        if self.ai_max_retries < 0:
            raise ValueError("ai_max_retries no puede ser negativo")

        if not 128 <= self.embedding_dimension <= 3072:
            raise ValueError("embedding_dimension debe estar entre 128 y 3072")

        if self.rag_top_k > 10:
            # La búsqueda pide rag_top_k × 4 candidatos al índice HNSW, que devuelve hasta
            # hnsw.ef_search (40 por defecto) resultados.
            raise ValueError("rag_top_k no puede superar 10 (límite de hnsw.ef_search)")

        if self.ai_backup_daily_limit < 0:
            raise ValueError("ai_backup_daily_limit no puede ser negativo (0 = sin tope)")
        if self.assistant_daily_llm_limit < 0:
            raise ValueError("assistant_daily_llm_limit no puede ser negativo (0 = sin tope)")

        if not 0 <= self.rag_min_similarity <= 1:
            raise ValueError("rag_min_similarity debe estar entre 0 y 1")

        return self

    def gemini_chat_fallback_list(self) -> list[str]:
        return [m.strip() for m in self.gemini_chat_fallback_models.split(",") if m.strip()]

    def frontend_proxy_key(self) -> str | None:
        """Secreto del frontend (o None si no está configurado). No loguear."""
        if self.frontend_proxy_secret is None:
            return None
        value = self.frontend_proxy_secret.get_secret_value().strip()
        return value or None

    def gemini_key(self) -> str | None:
        """Valor de la API key (o None). No loguear ni serializar el resultado."""
        if self.gemini_api_key is None:
            return None
        value = self.gemini_api_key.get_secret_value().strip()
        return value or None

    @property
    def app_version(self) -> str:
        """Versión de la aplicación (app/__init__.py); APP_VERSION en el entorno se ignora."""
        return __version__

    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]

    def allowed_host_list(self) -> list[str]:
        return [
            host.strip()
            for host in self.allowed_hosts.split(",")
            if host.strip()
        ]

    def require_database_url(self) -> str:
        if not self.database_url:
            raise RuntimeError(
                "DATABASE_URL no está configurada."
            )

        return self.database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()