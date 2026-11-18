"""Recuperación híbrida sobre el corpus normativo (función SQL match_document_chunks)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from pgvector import HalfVector

from app.core.database import connection


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    chunk_id: int
    heading_path: str
    content: str
    metadata: dict[str, Any]
    source_version_id: int
    source_code: str  # sources.code (p. ej. corpus_f03)
    display_code: str | None  # "F-03" / "GUÍA-SGI"
    source_name: str
    source_url: str | None
    authority_level: str
    vector_rank: int | None
    text_rank: int | None
    similarity: float | None
    score: float
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def is_official(self) -> bool:
        return self.authority_level != "contextual"


class RagRepository:
    async def search(
        self,
        *,
        query_embedding: list[float],
        query_text: str,
        model_id: int,
        top_k: int,
        rrf_k: int,
        metadata_filter: dict[str, Any] | None = None,
    ) -> list[RetrievedChunk]:
        from psycopg.types.json import Jsonb

        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                SELECT chunk_id, heading_path, content, metadata, source_version_id, source_code,
                       display_code, source_name, source_url, authority_level,
                       vector_rank, text_rank, similarity, score
                FROM public.match_document_chunks(%s, %s, %s, %s, %s, %s)
                """,
                (HalfVector(query_embedding), query_text, model_id, top_k, Jsonb(metadata_filter or {}), rrf_k),
            )
            rows = await cur.fetchall()
        return [
            RetrievedChunk(
                chunk_id=row[0], heading_path=row[1] or "", content=row[2], metadata=row[3] or {},
                source_version_id=row[4], source_code=row[5], display_code=row[6], source_name=row[7],
                source_url=row[8], authority_level=row[9], vector_rank=row[10], text_rank=row[11],
                similarity=float(row[12]) if row[12] is not None else None, score=float(row[13]),
            )
            for row in rows
        ]

    async def sources_by_display_code(self, codes: set[str]) -> dict[str, dict[str, Any]]:
        """Fuentes oficiales del corpus por etiqueta visible (para citas que llegan vía la guía)."""
        if not codes:
            return {}
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                SELECT s.display_code, s.code, s.name, s.canonical_url, sv.id, rel.code
                FROM public.sources s
                JOIN public.source_versions sv ON sv.source_id = s.id AND sv.status = 'active'
                LEFT JOIN public.sources rel ON rel.id = s.related_source_id
                WHERE s.display_code = ANY(%s)
                """,
                (sorted(codes),),
            )
            rows = await cur.fetchall()
        return {
            row[0]: {"display_code": row[0], "code": row[1], "name": row[2], "url": row[3],
                     "source_version_id": row[4], "related_source_code": row[5]}
            for row in rows
        }

    async def related_codes(self, source_codes: set[str]) -> dict[str, str]:
        """code de fuente del corpus → code de la fuente ya integrada que representa la misma norma."""
        if not source_codes:
            return {}
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                SELECT s.code, rel.code FROM public.sources s
                JOIN public.sources rel ON rel.id = s.related_source_id
                WHERE s.code = ANY(%s)
                """,
                (sorted(source_codes),),
            )
            return {row[0]: row[1] for row in await cur.fetchall()}

    async def corpus_status(self, provider: str, model_name: str) -> dict[str, Any]:
        """Fragmentos del corpus y cuántos tienen embedding del modelo vigente (para /ready)."""
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                SELECT count(dc.id),
                       count(dc.id) FILTER (WHERE dc.embedding IS NOT NULL AND m.id IS NOT NULL)
                FROM public.document_chunks dc
                JOIN public.documents d ON d.id = dc.document_id
                JOIN public.source_resources sr ON sr.id = d.source_resource_id
                JOIN public.source_versions sv ON sv.id = sr.source_version_id AND sv.status IN ('active', 'ingested')
                LEFT JOIN public.ai_models m ON m.id = dc.embedding_model_id
                     AND m.provider = %s AND m.model_name = %s AND m.model_type = 'embedding'
                """,
                (provider, model_name),
            )
            total, embedded = await cur.fetchone()
        return {"chunks": total, "embedded": embedded, "ready": total > 0 and total == embedded}
