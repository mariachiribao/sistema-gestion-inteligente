"""Extracciones de documentos del kit de muestra (`document_extractions`): caché por hash."""

from __future__ import annotations

import uuid
from typing import Any

from psycopg.types.json import Jsonb

from app.core.database import connection

_COLUMNS = "id, sha256, schema_version, kit_item_id, doc_type, model, fields, latency_ms, created_at"


def _row(row: tuple) -> dict[str, Any]:
    return {
        "id": row[0], "sha256": row[1], "schema_version": row[2], "kit_item_id": row[3], "doc_type": row[4],
        "model": row[5], "fields": row[6] or {}, "latency_ms": row[7],
        "created_at": row[8].isoformat() if row[8] else None,
    }


class DocumentExtractionRepository:
    async def get_by_hash(self, sha256: str, schema_version: str) -> dict[str, Any] | None:
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                f"SELECT {_COLUMNS} FROM public.document_extractions WHERE sha256 = %s AND schema_version = %s",
                (sha256, schema_version),
            )
            row = await cur.fetchone()
        return _row(row) if row else None

    async def get_many(self, ids: list[uuid.UUID]) -> dict[str, dict[str, Any]]:
        if not ids:
            return {}
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(f"SELECT {_COLUMNS} FROM public.document_extractions WHERE id = ANY(%s)", (list(ids),))
            rows = await cur.fetchall()
        return {str(r[0]): _row(r) for r in rows}

    async def insert(
        self, *, sha256: str, schema_version: str, kit_item_id: str, doc_type: str, model: str,
        fields: dict[str, Any], latency_ms: int | None,
    ) -> dict[str, Any]:
        """Inserta la extracción. Si otra solicitud ya la guardó (carrera), devuelve la existente."""
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                f"""
                INSERT INTO public.document_extractions
                    (sha256, schema_version, kit_item_id, doc_type, model, fields, latency_ms)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (sha256, schema_version) DO UPDATE SET sha256 = EXCLUDED.sha256
                RETURNING {_COLUMNS}
                """,
                (sha256, schema_version, kit_item_id, doc_type, model, Jsonb(fields), latency_ms),
            )
            row = await cur.fetchone()
            await conn.commit()
        return _row(row)
