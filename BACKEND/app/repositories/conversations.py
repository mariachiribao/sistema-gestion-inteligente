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
                """
                SELECT id, slots, pending, current_case_run_id,
                       CASE WHEN expires_at > now() THEN case_file -> 'summary' END
                FROM public.conversations WHERE id = %s
                """,
                (conversation_id,),
            )
            row = await cur.fetchone()
        if row is None:
            return None
        return {"id": row[0], "slots": row[1] or {}, "pending": row[2] or {}, "current_case_run_id": row[3],
                # Resumen del expediente para el chat: solo etapas, estados y códigos (sin datos personales).
                "case_file_summary": row[4]}

    # ------------------------------------------------------------------ expediente simulado
    async def get_case_file(self, conversation_id: uuid.UUID) -> dict[str, Any] | None:
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                SELECT id, slots, pending, current_case_run_id, case_file, case_token_hash, flow_version,
                       expires_at, expires_at <= now()
                FROM public.conversations WHERE id = %s
                """,
                (conversation_id,),
            )
            row = await cur.fetchone()
        if row is None:
            return None
        return {
            "id": row[0], "slots": row[1] or {}, "pending": row[2] or {}, "current_case_run_id": row[3],
            "case_file": row[4], "case_token_hash": row[5], "flow_version": row[6], "expires_at": row[7],
            "expired": bool(row[8]),
        }

    async def save_case_file(
        self,
        conversation_id: uuid.UUID,
        *,
        case_file: dict[str, Any],
        ttl_hours: int,
        token_hash: str | None = None,
        flow_version: str | None = None,
    ) -> None:
        """Guarda el expediente y extiende su vencimiento (72 h deslizantes)."""
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                UPDATE public.conversations
                SET case_file = %(case_file)s,
                    case_token_hash = COALESCE(%(token_hash)s, case_token_hash),
                    flow_version = COALESCE(%(flow_version)s, flow_version),
                    expires_at = now() + make_interval(hours => %(ttl)s),
                    updated_at = now()
                WHERE id = %(cid)s
                """,
                {"case_file": Jsonb(case_file), "token_hash": token_hash, "flow_version": flow_version,
                 "ttl": int(ttl_hours), "cid": conversation_id},
            )
            await conn.commit()

    async def save_slots(self, conversation_id: uuid.UUID, slots: dict[str, Any]) -> None:
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                "UPDATE public.conversations SET slots = %s, updated_at = now() WHERE id = %s",
                (Jsonb(slots), conversation_id),
            )
            await conn.commit()

    async def clear_case_file(self, conversation_id: uuid.UUID) -> None:
        """Cierra el expediente: borra sus datos (titular, documentos, token)."""
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                UPDATE public.conversations
                SET case_file = NULL, case_token_hash = NULL, flow_version = NULL, expires_at = NULL,
                    updated_at = now()
                WHERE id = %s
                """,
                (conversation_id,),
            )
            await conn.commit()

    async def purge_expired_case_files(self, limit: int = 50) -> int:
        """Purga perezosa (Render Free no tiene cron): borra expedientes vencidos en lotes."""
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                WITH expired AS (
                    SELECT id FROM public.conversations
                    WHERE expires_at IS NOT NULL AND expires_at <= now()
                    ORDER BY expires_at LIMIT %s
                    FOR UPDATE SKIP LOCKED
                )
                UPDATE public.conversations c
                SET case_file = NULL, case_token_hash = NULL, flow_version = NULL, expires_at = NULL
                FROM expired WHERE c.id = expired.id
                """,
                (max(1, limit),),
            )
            count = cur.rowcount or 0
            await conn.commit()
        return count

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
        """Guarda el turno y el estado nuevo de la conversación con UNA sentencia atómica.

        Las CTE que modifican datos se ejecutan juntas o no se ejecuta ninguna, así que alcanza con
        autocommit: un solo viaje a la base (Render está lejos de Supabase y cada viaje cuesta
        ~200 ms; con BEGIN/3 sentencias/COMMIT eran ~0,9 s por turno).
        """
        params = {
            "cid": conversation_id, "slots": Jsonb(slots), "pending": Jsonb(pending),
            "case_run": current_case_run_id, "request_id": turn["request_id"],
            "user_message": turn["user_message"], "choice": turn.get("choice_option_id"),
            "kind": turn["reply_kind"], "text": turn["reply_text"],
            "quick": Jsonb(turn.get("quick_replies") or []), "state": turn["state"],
            "missing": turn.get("missing") or [], "extraction": Jsonb(turn.get("extraction") or {}),
            "turn_case_run": turn.get("case_run_id"), "assistant_run": turn.get("assistant_run_id"),
            "llm_calls": turn.get("llm_calls", 0), "models": turn.get("models") or [],
            "fallback": turn.get("fallback"), "latency": turn.get("latency_ms"),
            "linked": list(linked_run_ids),
        }
        async with connection() as conn:
            await conn.set_autocommit(True)
            try:
                async with conn.cursor() as cur:
                    await cur.execute(
                        """
                        WITH conv AS (
                            UPDATE public.conversations
                            SET slots = %(slots)s, pending = %(pending)s, current_case_run_id = %(case_run)s,
                                updated_at = now(), turn_count = turn_count + 1
                            WHERE id = %(cid)s
                            RETURNING id, turn_count
                        ), turn AS (
                            INSERT INTO public.conversation_turns (
                                conversation_id, turn_index, request_id, user_message, choice_option_id,
                                reply_kind, reply_text, quick_replies, state, missing, extraction,
                                case_run_id, assistant_run_id, llm_calls, models, fallback, latency_ms
                            )
                            SELECT conv.id, conv.turn_count, %(request_id)s, %(user_message)s, %(choice)s,
                                   %(kind)s, %(text)s, %(quick)s, %(state)s, %(missing)s, %(extraction)s,
                                   %(turn_case_run)s, %(assistant_run)s, %(llm_calls)s, %(models)s,
                                   %(fallback)s, %(latency)s
                            FROM conv
                            RETURNING id
                        ), linked AS (
                            UPDATE public.query_runs SET conversation_id = %(cid)s
                            WHERE id = ANY(%(linked)s::uuid[]) AND conversation_id IS NULL
                              AND EXISTS (SELECT 1 FROM conv)
                            RETURNING id
                        )
                        SELECT id FROM turn
                        """,
                        params,
                    )
                    row = await cur.fetchone()
            finally:
                await conn.set_autocommit(False)
        if row is None:
            raise LookupError(f"conversation {conversation_id} not found")
        return row[0]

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
        """Llamadas al LLM de hoy por modelo, chat + asistente + extracciones, en una sola consulta.

        Desde la medianoche del Pacífico (reinicio de la cuota de Gemini). El chat guarda una entrada
        por llamada en `conversation_turns.models`; el asistente, una fila en `query_runs` con su modelo;
        cada extracción de documento (no las del caché), una fila en `document_extractions`.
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
                    UNION ALL
                    SELECT de.model, count(*)
                    FROM public.document_extractions de, since
                    WHERE de.created_at >= since.t AND de.model = ANY(%(models)s)
                    GROUP BY de.model
                ) usage GROUP BY name
                """,
                {"models": list(models)},
            )
            counts = {row[0]: int(row[1]) for row in await cur.fetchall()}
        return {model: counts.get(model, 0) for model in models}
