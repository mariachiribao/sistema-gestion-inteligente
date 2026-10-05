"""
Genera embeddings en lotes para chunks pendientes utilizando leases persistentes.

Uso habitual: `python -m ingestion.embed_pending --limit N --batch-size N`.
Trabaja con el pool síncrono de `app.core.database`, consulta el modelo de embeddings configurado
en Ollama y registra el estado de cada lote para permitir concurrencia segura y reintentos.
"""

import argparse
import asyncio
import logging
import uuid
from dataclasses import dataclass

from pgvector.psycopg import Vector

from app.core.config import settings
from app.core.database import close_sync_pool, open_sync_pool, sync_connection
from app.integrations.ollama import OllamaClient

logger = logging.getLogger(__name__)
LEASE_MINUTES = 30


@dataclass(frozen=True, slots=True)
class ClaimedChunk:
    id: int
    content: str


def get_embedding_model_id() -> int:
    with sync_connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT id
            FROM public.ai_models
            WHERE provider = 'ollama'
              AND model_name = %s
              AND model_type = 'embedding'
              AND is_active = TRUE
            LIMIT 1
            """,
            (settings.ollama_embed_model,),
        )
        row = cur.fetchone()
    if not row:
        raise ValueError(f"No existe un modelo de embedding activo: {settings.ollama_embed_model}")
    return row[0]


def claim_batch(batch_size: int, token: uuid.UUID) -> list[ClaimedChunk]:
    with sync_connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            WITH candidates AS (
                SELECT id
                FROM public.document_chunks
                WHERE embedding IS NULL
                  AND (
                      embedding_status IN ('pending', 'failed')
                      OR (
                          embedding_status = 'processing'
                          AND embedding_claimed_at < NOW() - (%s * INTERVAL '1 minute')
                      )
                  )
                ORDER BY id
                FOR UPDATE SKIP LOCKED
                LIMIT %s
            )
            UPDATE public.document_chunks dc
            SET embedding_status = 'processing',
                embedding_claimed_at = NOW(),
                embedding_claim_token = %s,
                embedding_attempts = embedding_attempts + 1,
                embedding_error = NULL
            FROM candidates c
            WHERE dc.id = c.id
            RETURNING dc.id, dc.content
            """,
            (LEASE_MINUTES, batch_size, token),
        )
        return [ClaimedChunk(row[0], row[1]) for row in cur.fetchall()]


def save_batch(
    model_id: int,
    token: uuid.UUID,
    chunks: list[ClaimedChunk],
    vectors: list[list[float]],
) -> int:
    with sync_connection() as conn, conn.cursor() as cur:
        cur.executemany(
            """
            UPDATE public.document_chunks
            SET embedding = %s,
                embedding_model_id = %s,
                embedded_at = NOW(),
                embedding_status = 'completed',
                embedding_claimed_at = NULL,
                embedding_claim_token = NULL,
                embedding_error = NULL
            WHERE id = %s
              AND embedding IS NULL
              AND embedding_claim_token = %s
            """,
            [
                (Vector(vector), model_id, chunk.id, token)
                for chunk, vector in zip(chunks, vectors, strict=True)
            ],
        )
        return cur.rowcount


def mark_failed(token: uuid.UUID, message: str) -> None:
    with sync_connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            UPDATE public.document_chunks
            SET embedding_status = 'failed',
                embedding_error = LEFT(%s, 1000),
                embedding_claimed_at = NULL,
                embedding_claim_token = NULL
            WHERE embedding_claim_token = %s
              AND embedding IS NULL
            """,
            (message, token),
        )


async def process(client: OllamaClient, model_id: int, total_limit: int, batch_size: int) -> int:
    processed = 0
    while processed < total_limit:
        current_limit = min(batch_size, total_limit - processed)
        token = uuid.uuid4()
        chunks = claim_batch(current_limit, token)
        if not chunks:
            break

        logger.info("Claimed %d chunks (%d/%d)", len(chunks), processed + len(chunks), total_limit)
        try:
            vectors = await client.embed_batch([chunk.content for chunk in chunks])
            for chunk, vector in zip(chunks, vectors, strict=True):
                if len(vector) != settings.embedding_dimension:
                    raise RuntimeError(
                        f"Dimensión inesperada para chunk_id={chunk.id}: "
                        f"esperado={settings.embedding_dimension}, recibido={len(vector)}"
                    )
            saved = save_batch(model_id, token, chunks, vectors)
            processed += saved
        except Exception as exc:
            mark_failed(token, str(exc))
            raise
    return processed


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Genera embeddings para document_chunks pendientes."
    )
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--batch-size", type=int, default=25)
    args = parser.parse_args()
    if args.limit <= 0:
        parser.error("--limit debe ser mayor que 0")
    if args.batch_size <= 0:
        parser.error("--batch-size debe ser mayor que 0")
    return args


async def async_main(args: argparse.Namespace, model_id: int) -> None:
    client = OllamaClient(
        settings.ollama_base_url,
        settings.ollama_chat_model,
        settings.ollama_embed_model,
        embed_timeout=settings.ollama_embed_timeout_seconds,
        max_retries=settings.ollama_max_retries,
        embed_max_concurrency=settings.ollama_embed_max_concurrency,
    )
    try:
        processed = await process(client, model_id, args.limit, args.batch_size)
        logger.info("Embeddings guardados: %d", processed)
    finally:
        await client.close()


def main() -> None:
    args = parse_args()
    logging.basicConfig(level=settings.log_level)
    open_sync_pool()
    try:
        model_id = get_embedding_model_id()
        asyncio.run(async_main(args, model_id))
    finally:
        close_sync_pool()


if __name__ == "__main__":
    main()
