"""Recuperación híbrida con pgvector + full-text y filtros de vigencia/contexto."""

from typing import Any

from pgvector.psycopg import vector as PgVector

from app.core.config import settings
from app.core.database import connection


class RagRepository:
    async def search(
        self,
        query_embedding: list[float],
        query_text: str,
        embedding_model_id: int | None,
        top_k: int | None = None,
        activity_code: str | None = None,
    ) -> list[dict[str, Any]]:
        if embedding_model_id is None:
            return []

        top_k = top_k or settings.rag_top_k
        candidate_limit = max(
            top_k * settings.rag_candidate_multiplier,
            top_k,
        )

        query_vector = PgVector(query_embedding)

        activity_clause = ""
        activity_params: tuple[Any, ...] = ()

        if activity_code:
            activity_clause = (
                "AND (dc.metadata->>'activity_code' IS NULL "
                "OR dc.metadata->>'activity_code' = %s)"
            )
            activity_params = (activity_code,)

        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                f"""
                WITH vector_candidates AS (
                    SELECT
                        dc.id,
                        dc.content,
                        dc.heading_path,
                        dc.page_from,
                        dc.page_to,
                        dc.document_id,
                        1.0 - LEAST(
                            dc.embedding <=> %s,
                            1.0
                        ) AS vector_score
                    FROM public.document_chunks dc
                    JOIN public.documents d
                        ON d.id = dc.document_id
                    JOIN public.source_versions sv
                        ON sv.id = d.source_version_id
                    WHERE dc.embedding IS NOT NULL
                      AND dc.embedding_model_id = %s
                      AND sv.status IN ('active', 'ingested')
                      {activity_clause}
                    ORDER BY dc.embedding <=> %s
                    LIMIT %s
                ),

                lexical_candidates AS (
                    SELECT
                        dc.id,
                        dc.content,
                        dc.heading_path,
                        dc.page_from,
                        dc.page_to,
                        dc.document_id,
                        ts_rank_cd(
                            dc.content_tsv,
                            plainto_tsquery('spanish', %s)
                        ) AS lexical_rank
                    FROM public.document_chunks dc
                    JOIN public.documents d
                        ON d.id = dc.document_id
                    JOIN public.source_versions sv
                        ON sv.id = d.source_version_id
                    WHERE dc.content_tsv @@ plainto_tsquery(
                        'spanish',
                        %s
                    )
                      AND sv.status IN ('active', 'ingested')
                      {activity_clause}
                    ORDER BY lexical_rank DESC
                    LIMIT %s
                ),

                candidate_ids AS (
                    SELECT id
                    FROM vector_candidates

                    UNION

                    SELECT id
                    FROM lexical_candidates
                )

                SELECT
                    dc.id,
                    dc.chunk_index,
                    d.document_key,
                    d.title,
                    d.source_version_id,
                    dc.content,
                    dc.heading_path,
                    dc.page_from,
                    dc.page_to,

                    COALESCE(
                        vc.vector_score,
                        0.0
                    ) AS vector_score,

                    COALESCE(
                        lc.lexical_rank /
                        (1.0 + lc.lexical_rank),
                        0.0
                    ) AS lexical_score,

                    (
                        %s * COALESCE(vc.vector_score, 0.0)
                        +
                        %s * COALESCE(
                            lc.lexical_rank /
                            (1.0 + lc.lexical_rank),
                            0.0
                        )
                    ) AS score

                FROM candidate_ids ids

                JOIN public.document_chunks dc
                    ON dc.id = ids.id

                JOIN public.documents d
                    ON d.id = dc.document_id

                LEFT JOIN vector_candidates vc
                    ON vc.id = dc.id

                LEFT JOIN lexical_candidates lc
                    ON lc.id = dc.id

                ORDER BY score DESC, dc.id

                LIMIT %s
                """,
                (
                    query_vector,
                    embedding_model_id,
                    *activity_params,
                    query_vector,
                    candidate_limit,
                    query_text,
                    query_text,
                    *activity_params,
                    candidate_limit,
                    settings.rag_vector_weight,
                    settings.rag_lexical_weight,
                    top_k,
                ),
            )

            rows = await cur.fetchall()

        return [
            {
                "document_chunk_id": row[0],
                "reference_key": f"{row[2]}#chunk-{row[1]}",
                "chunk_index": row[1],
                "document_key": row[2],
                "title": row[3],
                "source_version_id": row[4],
                "content": row[5],
                "heading_path": row[6],
                "page_from": row[7],
                "page_to": row[8],
                "vector_score": float(row[9]),
                "lexical_score": float(row[10]),
                "score": float(row[11]),
            }
            for row in rows
        ]