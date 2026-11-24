"""Topes diarios de llamadas al LLM, por modelo (la cuota del plan gratuito de Gemini es por modelo).

- Modelo principal: `ASSISTANT_DAILY_LLM_LIMIT`.
- Modelo de respaldo (`GEMINI_BACKUP_MODEL`): `AI_BACKUP_DAILY_LIMIT`, propio.

Se cuentan las llamadas del chat (`conversation_turns.models`) y las respuestas del asistente
(`query_runs` con su modelo de chat), desde la medianoche del Pacífico (reinicio de la cuota).
`allowed_models` devuelve en orden los modelos que todavía tienen tope: el principal primero y el
respaldo después. Vacío = sin IA por hoy (el chat responde con el respaldo determinista).
"""

from __future__ import annotations

import logging

from app.core.config import Settings

logger = logging.getLogger(__name__)


class LLMBudget:
    def __init__(self, settings: Settings, *, conversations, assistant_runs) -> None:
        self.settings = settings
        self.conversations = conversations
        self.assistant_runs = assistant_runs

    @property
    def backup_model(self) -> str | None:
        return (self.settings.gemini_backup_model or "").strip() or None

    async def used_today(self, model: str) -> int:
        chat = await self.conversations.count_model_calls_today(model)
        assistant = await self.assistant_runs.count_llm_answers_today(model)
        return int(chat) + int(assistant)

    async def allowed_models(self, primary: str) -> list[str]:
        candidates = [(primary, self.settings.assistant_daily_llm_limit)]
        if self.backup_model and self.backup_model != primary:
            candidates.append((self.backup_model, self.settings.ai_backup_daily_limit))
        allowed: list[str] = []
        for model, limit in candidates:
            if not limit:
                allowed.append(model)
                continue
            try:
                if await self.used_today(model) < limit:
                    allowed.append(model)
            except Exception:  # noqa: BLE001 - sin conteo se deja pasar: el proveedor tiene su propio límite
                logger.warning("llm_budget_count_unavailable model=%s", model)
                allowed.append(model)
        return allowed
