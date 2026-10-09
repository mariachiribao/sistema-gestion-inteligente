"""Persistencia mínima de consultas y su evidencia estructurada."""

from __future__ import annotations

import uuid
from typing import Any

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
                INSERT INTO query_runs (
                    id,
                    request_id,
                    question,
                    activity_input,
                    address_input,
                    chat_model_id,
                    embedding_model_id,
                    status
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, 'started')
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
        activity_id: int | None,
        normalized_address: str | None,
        street_code: int | None,
        latitude: float | None,
        longitude: float | None,
        surface_m2: float | None,
        street_width_m: float | None,
        frontage_m: float | None,
        parcel_id: int | None,
    ) -> None:
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                UPDATE query_runs
                SET activity_id = %s,
                    normalized_address = %s,
                    street_code = %s,
                    latitude = %s,
                    longitude = %s,
                    surface_m2 = %s,
                    street_width_m = %s,
                    frontage_m = %s,
                    parcel_id = %s
                WHERE id = %s
                """,
                (
                    activity_id,
                    normalized_address,
                    street_code,
                    latitude,
                    longitude,
                    surface_m2,
                    street_width_m,
                    frontage_m,
                    parcel_id,
                    query_id,
                ),
            )

    async def add_evidence(self, query_id: uuid.UUID, evidence: list[dict[str, Any]]) -> None:
        rag_items = [item for item in evidence if item.get("document_chunk_id") is not None]
        if not rag_items:
            return
        async with connection() as conn, conn.cursor() as cur:
            await cur.executemany(
                """
                INSERT INTO query_evidence (
                    query_run_id,
                    evidence_type,
                    document_chunk_id,
                    source_version_id,
                    score
                ) VALUES (%s, 'rag', %s, %s, %s)
                """,
                [
                    (
                        query_id,
                        item.get("document_chunk_id"),
                        item.get("source_version_id"),
                        item.get("score"),
                    )
                    for item in rag_items
                ],
            )

    async def add_activity_rule_evidence(
        self,
        query_id: uuid.UUID,
        activity_rule_ids: list[int],
    ) -> None:
        ids = sorted({int(value) for value in activity_rule_ids})
        if not ids:
            return
        async with connection() as conn, conn.cursor() as cur:
            await cur.executemany(
                """
                INSERT INTO query_evidence (
                    query_run_id,
                    evidence_type,
                    activity_use_rule_id
                ) VALUES (%s, 'activity_rule', %s)
                """,
                [(query_id, rule_id) for rule_id in ids],
            )

    async def add_urban_rule_evidence(
        self,
        query_id: uuid.UUID,
        urban_rule_id: int | None,
    ) -> None:
        if urban_rule_id is None:
            return
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO query_evidence (
                    query_run_id,
                    evidence_type,
                    urban_parcel_rule_id
                ) VALUES (%s, 'urban_parcel_rule', %s)
                """,
                (query_id, urban_rule_id),
            )

    async def add_source_evidence(
        self,
        query_id: uuid.UUID,
        source_version_ids: set[int],
    ) -> None:
        ids = sorted(value for value in source_version_ids if value is not None)
        if not ids:
            return
        async with connection() as conn, conn.cursor() as cur:
            await cur.executemany(
                """
                INSERT INTO query_evidence (
                    query_run_id,
                    evidence_type,
                    source_version_id
                ) VALUES (%s, 'structured_source', %s)
                """,
                [(query_id, source_version_id) for source_version_id in ids],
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
                UPDATE query_runs
                SET status = %s,
                    response_text = %s,
                    completed_at = NOW()
                WHERE id = %s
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
                UPDATE query_runs
                SET status = 'failed',
                    error_code = %s,
                    error_message = %s,
                    completed_at = NOW()
                WHERE id = %s
                """,
                (error_code, message or error_code, query_id),
            )
