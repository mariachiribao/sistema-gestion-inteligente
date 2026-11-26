"""Topes diarios de llamadas al LLM, por modelo (la cuota del plan gratuito de Gemini es por modelo).

- Modelo principal: `ASSISTANT_DAILY_LLM_LIMIT`.
- Modelo de respaldo (`GEMINI_BACKUP_MODEL`): `AI_BACKUP_DAILY_LIMIT`, propio.

Se cuentan las llamadas del chat (`conversation_turns.models`) y las respuestas del asistente
(`query_runs` con su modelo de chat), desde la medianoche del Pacífico (reinicio de la cuota), con
una sola consulta (`usage`). `allowed` devuelve en orden los modelos que todavía tienen tope: el
principal primero y el respaldo después. Vacío = sin IA por hoy.
"""

from __future__ import annotations

import logging

from app.core.config import Settings

logger = logging.getLogger(__name__)


class LLMBudget:
    def __init__(self, settings: Settings, *, conversations) -> None:
        self.settings = settings
        self.conversations = conversations

    @property
    def backup_model(self) -> str | None:
        return (self.settings.gemini_backup_model or "").strip() or None

    def _candidates(self, primary: str) -> list[tuple[str, int]]:
        candidates = [(primary, self.settings.assistant_daily_llm_limit)]
        if self.backup_model and self.backup_model != primary:
            candidates.append((self.backup_model, self.settings.ai_backup_daily_limit))
        return candidates

    async def usage(self, primaries: list[str]) -> dict[str, int] | None:
        """Llamadas de hoy de los modelos involucrados (una consulta). None si no se pudo contar."""
        models = list(dict.fromkeys(m for p in primaries for m, _ in self._candidates(p)))
        if not any(limit for p in primaries for _, limit in self._candidates(p)):
            return {}  # sin topes configurados: no hace falta contar
        try:
            return await self.conversations.count_calls_today_by_model(models)
        except Exception:  # noqa: BLE001 - sin conteo se deja pasar: el proveedor tiene su propio límite
            logger.warning("llm_budget_count_unavailable")
            return None

    def allowed(self, primary: str, usage: dict[str, int] | None) -> list[str]:
        return [
            model for model, limit in self._candidates(primary)
            if not limit or usage is None or usage.get(model, 0) < limit
        ]

    async def allowed_models(self, primary: str) -> list[str]:
        return self.allowed(primary, await self.usage([primary]))
