"""Persistencia de las conversaciones del chat (`conversations`, `conversation_turns`)."""

from __future__ import annotations

import uuid
from typing import Any

from psycopg.types.json import Jsonb

from app.core.database import connection


class ConversationRepository:
    async def create(self) -> dict[str, Any]:
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                "INSERT INTO public.conversations DEFAULT VALUES RETURNING id, slots, pending, current_case_run_id"
            )
            row = await cur.fetchone()
        return {"id": row[0], "slots": row[1] or {}, "pending": row[2] or {}, "current_case_run_id": row[3]}

    async def get(self, conversation_id: uuid.UUID) -> dict[str, Any] | None:
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                "SELECT id, slots, pending, current_case_run_id FROM public.conversations WHERE id = %s",
                (conversation_id,),
            )
            row = await cur.fetchone()
        if row is None:
            return None
        return {"id": row[0], "slots": row[1] or {}, "pending": row[2] or {}, "current_case_run_id": row[3]}

    async def get_case(self, query_run_id: uuid.UUID) -> dict[str, Any] | None:
        """Respuesta de /territory guardada para la conversación."""
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute("SELECT response_json FROM public.query_runs WHERE id = %s", (query_run_id,))
            row = await cur.fetchone()
        return row[0] if row else None

    async def save_turn(
        self,
        *,
        conversation_id: uuid.UUID,
        slots: dict[str, Any],
        pending: dict[str, Any],
        current_case_run_id: uuid.UUID | None,
        turn: dict[str, Any],
        linked_run_ids: list[uuid.UUID],
    ) -> uuid.UUID:
        """Guarda el turno y el estado nuevo de la conversación en una sola transacción."""
        async with connection() as conn:
            async with conn.transaction(), conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE public.conversations
                    SET slots = %s, pending = %s, current_case_run_id = %s, updated_at = now(),
                        turn_count = turn_count + 1
                    WHERE id = %s
                    RETURNING turn_count
                    """,
                    (Jsonb(slots), Jsonb(pending), current_case_run_id, conversation_id),
                )
                turn_index = (await cur.fetchone())[0]
                await cur.execute(
                    """
                    INSERT INTO public.conversation_turns (
                        conversation_id, turn_index, request_id, user_message, choice_option_id,
                        reply_kind, reply_text, quick_replies, state, missing, extraction,
                        case_run_id, assistant_run_id, llm_calls, models, fallback, latency_ms
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING id
                    """,
                    (
                        conversation_id, turn_index, turn["request_id"], turn["user_message"],
                        turn.get("choice_option_id"), turn["reply_kind"], turn["reply_text"],
                        Jsonb(turn.get("quick_replies") or []), turn["state"], turn.get("missing") or [],
                        Jsonb(turn.get("extraction") or {}), turn.get("case_run_id"), turn.get("assistant_run_id"),
                        turn.get("llm_calls", 0), turn.get("models") or [], turn.get("fallback"),
                        turn.get("latency_ms"),
                    ),
                )
                turn_id = (await cur.fetchone())[0]
                if linked_run_ids:
                    await cur.execute(
                        "UPDATE public.query_runs SET conversation_id = %s WHERE id = ANY(%s) AND conversation_id IS NULL",
                        (conversation_id, list(linked_run_ids)),
                    )
        return turn_id

    async def recent_messages(self, conversation_id: uuid.UUID, max_turns: int) -> list[tuple[str, str]]:
        """Últimos intercambios (mensaje, respuesta) en orden cronológico. Se leen de la base:
        el cliente no puede inyectar turnos falsos."""
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                SELECT user_message, reply_text FROM (
                    SELECT user_message, reply_text, turn_index FROM public.conversation_turns
                    WHERE conversation_id = %s ORDER BY turn_index DESC LIMIT %s
                ) t ORDER BY turn_index
                """,
                (conversation_id, max(1, max_turns)),
            )
            return [(row[0] or "", row[1] or "") for row in await cur.fetchall()]

    async def list_turns(self, conversation_id: uuid.UUID) -> list[dict[str, Any]]:
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                SELECT id, turn_index, user_message, choice_option_id, reply_kind, reply_text, quick_replies,
                       state, missing, created_at
                FROM public.conversation_turns WHERE conversation_id = %s ORDER BY turn_index
                """,
                (conversation_id,),
            )
            rows = await cur.fetchall()
        return [
            {
                "turn_id": str(r[0]), "turn_index": r[1], "message": r[2], "choice_option_id": r[3],
                "reply": {"kind": r[4], "text": r[5]}, "quick_replies": r[6] or [], "state": r[7],
                "missing": list(r[8] or []), "created_at": r[9].isoformat() if r[9] else None,
            }
            for r in rows
        ]

    async def count_calls_today_by_model(self, models: list[str]) -> dict[str, int]:
        """Llamadas al LLM de hoy por modelo, chat + asistente, en una sola consulta.

        Desde la medianoche del Pacífico (reinicio de la cuota de Gemini). El chat guarda una entrada
        por llamada en `conversation_turns.models`; el asistente, una fila en `query_runs` con su modelo.
        """
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                WITH since AS (
                    SELECT date_trunc('day', now() AT TIME ZONE 'America/Los_Angeles')
                           AT TIME ZONE 'America/Los_Angeles' AS t
                )
                SELECT name, sum(n)::int FROM (
                    SELECT m.name, count(*) AS n
                    FROM public.conversation_turns ct, unnest(ct.models) AS m(name), since
                    WHERE ct.created_at >= since.t AND m.name = ANY(%(models)s)
                    GROUP BY m.name
                    UNION ALL
                    SELECT am.model_name, count(*)
                    FROM public.query_runs q
                    JOIN public.ai_models am ON am.id = q.chat_model_id, since
                    WHERE q.execution_mode = 'ai_assisted' AND q.started_at >= since.t
                      AND am.model_name = ANY(%(models)s)
                    GROUP BY am.model_name
                ) usage GROUP BY name
                """,
                {"models": list(models)},
            )
            counts = {row[0]: int(row[1]) for row in await cur.fetchall()}
        return {model: counts.get(model, 0) for model in models}
