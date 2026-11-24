"""Persistencia del asistente: lee la consulta territorial y registra cada pregunta/respuesta."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi.encoders import jsonable_encoder
from psycopg.types.json import Jsonb

from app.core.database import connection


class AssistantRepository:
    async def get_parent_run(self, query_run_id: uuid.UUID) -> dict[str, Any] | None:
        """Consulta territorial (determinista) sobre la que se pregunta. None si no existe."""
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                SELECT id, execution_mode, status, response_json, activity_id
                FROM public.query_runs
                WHERE id = %s AND parent_query_run_id IS NULL
                """,
                (query_run_id,),
            )
            row = await cur.fetchone()
        if row is None:
            return None
        return {"id": row[0], "execution_mode": row[1], "status": row[2],
                "response_json": row[3] or {}, "activity_id": row[4]}

    async def get_conversation(self, parent_query_run_id: uuid.UUID, max_turns: int) -> list[tuple[str, str]]:
        """Últimos intercambios (pregunta, respuesta) guardados para esta consulta, en orden cronológico.

        La conversación se lee de la base y no del request: el cliente no puede inyectar turnos
        falsos ("assistant") en el historial que ve el modelo.
        """
        exchanges = max(1, max_turns // 2)
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                SELECT question, response_text FROM (
                    SELECT question, response_text, started_at
                    FROM public.query_runs
                    WHERE parent_query_run_id = %s
                      AND execution_mode = 'ai_assisted'
                      AND response_json ->> 'status' IN ('ok', 'no_evidence')
                      AND response_text IS NOT NULL
                    ORDER BY started_at DESC
                    LIMIT %s
                ) last ORDER BY started_at
                """,
                (parent_query_run_id, exchanges),
            )
            return [(row[0], row[1]) for row in await cur.fetchall()]

    async def count_llm_answers_today(self, model: str | None = None) -> int:
        """Respuestas generadas por el LLM desde la medianoche del Pacífico (reinicio de cuota de Gemini).

        Con `model`, solo las de ese modelo (la cuota del plan gratuito es por modelo).
        """
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                SELECT count(*) FROM public.query_runs q
                LEFT JOIN public.ai_models am ON am.id = q.chat_model_id
                WHERE q.execution_mode = 'ai_assisted'
                  AND q.chat_model_id IS NOT NULL
                  AND (%(model)s::text IS NULL OR am.model_name = %(model)s::text)
                  AND q.started_at >= (date_trunc('day', now() AT TIME ZONE 'America/Los_Angeles')
                                       AT TIME ZONE 'America/Los_Angeles')
                """,
                {"model": model},
            )
            return (await cur.fetchone())[0]

    async def record_run(
        self,
        *,
        request_id: uuid.UUID,
        parent_query_run_id: uuid.UUID,
        activity_id: int | None,
        question: str,
        status: str,
        answer: str | None,
        chat_model_id: int | None,
        embedding_model_id: int | None,
        request_payload: dict[str, Any],
        response_payload: dict[str, Any],
        evidence: list[dict[str, Any]],
        started_at: datetime,
    ) -> uuid.UUID:
        """Inserta la corrida hija (execution_mode=ai_assisted) y su evidencia en una transacción."""
        run_id = uuid.uuid4()
        async with connection() as conn:
            async with conn.transaction(), conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.query_runs (
                        id, request_id, parent_query_run_id, question, activity_id, status, response_text,
                        chat_model_id, embedding_model_id, request_payload, response_json, execution_mode,
                        started_at, completed_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'ai_assisted', %s, %s)
                    """,
                    (
                        run_id, request_id, parent_query_run_id, question, activity_id, status, answer,
                        chat_model_id, embedding_model_id, Jsonb(jsonable_encoder(request_payload)),
                        Jsonb(jsonable_encoder(response_payload)), started_at, datetime.now(timezone.utc),
                    ),
                )
                for item in evidence:
                    await cur.execute(
                        """
                        INSERT INTO public.query_evidence (query_run_id, evidence_type, document_chunk_id,
                                                           source_version_id, score)
                        VALUES (%s, %s, %s, %s, %s)
                        """,
                        (run_id, item["evidence_type"], item.get("document_chunk_id"),
                         item.get("source_version_id"), item.get("score")),
                    )
        return run_id
