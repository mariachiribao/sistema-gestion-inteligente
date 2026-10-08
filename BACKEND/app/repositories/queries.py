"""
Registra el ciclo de vida de una consulta en `query_runs` y su evidencia en `query_evidence`.

Cada operación abre su propia conexión mediante `app.core.database.connection()` para no mantener
una conexión ocupada mientras otros servicios realizan I/O externo.
"""

from __future__ import annotations

import uuid
from typing import Any

from psycopg.types.json import Jsonb

from app.core.database import connection


class QueryRepository:
    async def start(
        self,
        request_id: uuid.UUID,
        question: str,
        activity_input: str,
        address: str | None,
        chat_model_id: int | None,
        embedding_model_id: int | None,
    ) -> uuid.UUID:
        query_id = uuid.uuid4()
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO public.query_runs (
                    id,
                    request_id,
                    question,
                    activity_input,
                    address_input,
                    chat_model_id,
                    embedding_model_id,
                    status
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, 'started')
                """,
                (
                    query_id,
                    request_id,
                    question,
                    activity_input,
                    address,
                    chat_model_id,
                    embedding_model_id,
                ),
            )
        return query_id

    async def update_context(
        self,
        query_id: uuid.UUID,
        normalized_activity: str | None,
        normalized_address: str | None,
        street_code: int | None,
        latitude: float | None,
        longitude: float | None,
        smp: str | None,
    ) -> None:
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                UPDATE public.query_runs
                SET normalized_activity=%s,
                    normalized_address=%s,
                    street_code=%s,
                    latitude=%s,
                    longitude=%s,
                    smp=%s
                WHERE id=%s
                """,
                (
                    normalized_activity,
                    normalized_address,
                    street_code,
                    latitude,
                    longitude,
                    smp,
                    query_id,
                ),
            )

    async def add_evidence(
        self,
        query_id: uuid.UUID,
        evidence: list[dict[str, Any]],
    ) -> None:
        if not evidence:
            return

        async with connection() as conn, conn.cursor() as cur:
            await cur.executemany(
                """
                INSERT INTO public.query_evidence (
                    query_run_id,
                    evidence_type,
                    reference_key,
                    document_chunk_id,
                    score,
                    source_version_id,
                    metadata
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                [
                    (
                        query_id,
                        "rag",
                        item["reference_key"],
                        item.get("document_chunk_id"),
                        item.get("score"),
                        item.get("source_version_id"),
                        Jsonb(item.get("metadata") or {}),
                    )
                    for item in evidence
                ],
            )

    async def add_source_evidence(
        self,
        query_id: uuid.UUID,
        source_version_ids: set[int],
    ) -> None:
        if not source_version_ids:
            return

        async with connection() as conn, conn.cursor() as cur:
            await cur.executemany(
                """
                INSERT INTO public.query_evidence (
                    query_run_id,
                    evidence_type,
                    reference_key,
                    source_version_id,
                    metadata
                )
                VALUES (%s, 'structured_source', %s, %s, %s)
                """,
                [
                    (
                        query_id,
                        f"source-version:{source_version_id}",
                        source_version_id,
                        Jsonb({"kind": "structured"}),
                    )
                    for source_version_id in sorted(source_version_ids)
                ],
            )

    async def complete(
        self,
        query_id: uuid.UUID,
        answer: str | None,
        partial: bool = False,
    ) -> None:
        status = "partial" if partial else "completed"
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                UPDATE public.query_runs
                SET status=%s,
                    response_text=%s,
                    completed_at=NOW()
                WHERE id=%s
                """,
                (status, answer, query_id),
            )

    async def fail(
        self,
        query_id: uuid.UUID,
        error_code: str,
        message: str | None = None,
    ) -> None:
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                UPDATE public.query_runs
                SET status='failed',
                    error_code=%s,
                    error_message=%s,
                    completed_at=NOW()
                WHERE id=%s
                """,
                (error_code, message or error_code, query_id),
            )
