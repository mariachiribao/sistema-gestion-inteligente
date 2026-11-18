"""Ingiere el corpus normativo (Markdown) en sources/documents/document_chunks y calcula embeddings.

Pasos (idempotentes):
  1. Fuentes de la tabla 0 → sources (corpus_fXX, display_code "F-XX", relación con fuentes
     ya integradas), source_versions (versión de la tabla 0) y source_resources (URL oficial,
     fecha de captura). La guía del equipo → corpus_guia_sgi (contextual, no oficial).
  2. Un documento por fuente y sus fragmentos (app/rag/markdown_chunker.py). Por content_hash:
     los fragmentos sin cambios conservan su embedding; los nuevos quedan pendientes; los que
     ya no existen se borran.
  3. Embeddings de los fragmentos pendientes (EMBEDDING_PROVIDER) y registro en ai_models.

Seguridad: --database-url es obligatorio; si el host no es local exige --confirm-production.
No toca las fuentes ni versiones activas que usa el flujo determinista.

Uso:
  python scripts/ingest_corpus.py --database-url postgresql://postgres:postgres@127.0.0.1:54322/postgres --dry-run
  python scripts/ingest_corpus.py --database-url <local> --sources-only     # revisar filas antes de embeber
  python scripts/ingest_corpus.py --database-url <local>                    # todo
  python scripts/ingest_corpus.py --use-env-database-url --confirm-production   # producción (URL desde .env)
"""

from __future__ import annotations

import argparse
import asyncio
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import psycopg  # noqa: E402
from pgvector import HalfVector  # noqa: E402
from pgvector.psycopg import register_vector  # noqa: E402
from psycopg.types.json import Jsonb  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.integrations.ai.base import EmbeddingInput  # noqa: E402
from app.integrations.ai.factory import build_providers  # noqa: E402
from app.rag.markdown_chunker import GUIDE_CODE, CorpusChunk, CorpusSource, parse_corpus  # noqa: E402

DEFAULT_CORPUS = Path(__file__).resolve().parents[2] / "DATA" / "corpus" / "corpus_unificado_cafeteria_para_llevar.md"
DOCUMENT_KEY = "corpus-cafeteria-para-llevar"
DEFAULT_CAPTURE = date(2026, 11, 5)
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}

# Fuentes del corpus que representan la misma norma/trámite que una fuente ya integrada.
RELATED_SOURCES = {
    "F-01": "codigo_urbanistico",
    "F-03": "gcba_resolucion_96_agc_25",
    "F-05": "gcba_habilitacion_expres",
}
GUIDE_SOURCE = CorpusSource(
    code="GUÍA-SGI",
    name="Guía SGI: paso a paso para habilitar una cafetería para llevar (síntesis del equipo, no oficial)",
    publisher="Equipo SGI (InnovaLab / TECBA)",
    version="Corpus unificado, noviembre 2026",
    status="Vigente",
    url=None,
    kind="guia_equipo",
)
_DATE = re.compile(r"(\d{2})/(\d{2})/(\d{4})")
_BO_DATE = re.compile(r"Bolet[ií]n Oficial N° ?\d+,\s*(\d{2}/\d{2}/\d{4})")


def source_code_db(display_code: str) -> str:
    return "corpus_guia_sgi" if display_code == "GUÍA-SGI" else "corpus_" + display_code.lower().replace("-", "")


def parse_date(text: str | None) -> date | None:
    match = _DATE.search(text or "")
    return date(int(match.group(3)), int(match.group(2)), int(match.group(1))) if match else None


def document_kind(source: CorpusSource) -> tuple[str, str]:
    kind = (source.kind or "").lower()
    if kind == "guia_equipo":
        return "guide", "contextual"
    if kind.startswith("normativo"):
        return "normative", "primary_normative"
    return "procedure", "official_procedure"


def check_target(database_url: str, confirm_production: bool) -> None:
    host = urlparse(database_url).hostname
    if host not in LOCAL_HOSTS and not confirm_production:
        raise SystemExit(f"ABORTADO: {host} no es local. Para producción agregar --confirm-production.")


def upsert_source(cur, source: CorpusSource) -> tuple[int, int, int]:
    """Devuelve (source_id, source_version_id, source_resource_id)."""
    code = source_code_db(source.code)
    related = RELATED_SOURCES.get(source.code)
    cur.execute(
        """
        INSERT INTO sources (code, name, publisher, canonical_url, display_code, related_source_id)
        VALUES (%s, %s, %s, %s, %s, (SELECT id FROM sources WHERE code = %s))
        ON CONFLICT (code) DO UPDATE SET name = EXCLUDED.name, publisher = EXCLUDED.publisher,
            canonical_url = EXCLUDED.canonical_url, display_code = EXCLUDED.display_code,
            related_source_id = EXCLUDED.related_source_id
        RETURNING id
        """,
        (code, source.name, source.publisher, source.url, source.code, related),
    )
    source_id = cur.fetchone()[0]
    bo = _BO_DATE.search(source.version)
    published = parse_date(bo.group(1)) if bo else None
    cur.execute(
        """
        INSERT INTO source_versions (source_id, version_label, status, published_at)
        VALUES (%s, %s, 'active', %s)
        ON CONFLICT (source_id, version_label) DO UPDATE SET published_at = EXCLUDED.published_at
        RETURNING id
        """,
        (source_id, source.version, published),
    )
    version_id = cur.fetchone()[0]
    # Una sola versión activa por fuente: versiones anteriores del corpus pasan a superseded.
    cur.execute(
        "UPDATE source_versions SET status = 'superseded' WHERE source_id = %s AND id <> %s AND status = 'active'",
        (source_id, version_id),
    )
    # Los fragmentos de versiones reemplazadas no se recuperan (la búsqueda filtra por versión
    # vigente) y solo ocupan espacio e índice: se borran. Documentos y versiones quedan como historial.
    cur.execute(
        """
        DELETE FROM document_chunks dc
        USING documents d, source_resources sr, source_versions sv
        WHERE dc.document_id = d.id AND d.source_resource_id = sr.id AND sr.source_version_id = sv.id
          AND sv.source_id = %s AND sv.status = 'superseded'
        """,
        (source_id,),
    )
    uri = source.url or "repo:DATA/corpus/corpus_unificado_cafeteria_para_llevar.md#1-guia"
    captured = parse_date(source.consulted) or parse_date(source.version) or DEFAULT_CAPTURE
    cur.execute("SELECT id FROM source_resources WHERE source_version_id = %s AND uri = %s", (version_id, uri))
    row = cur.fetchone()
    if row:
        resource_id = row[0]
        cur.execute("UPDATE source_resources SET retrieved_at = %s WHERE id = %s", (captured, resource_id))
    else:
        cur.execute(
            """
            INSERT INTO source_resources (source_version_id, resource_type, uri, mime_type, retrieved_at)
            VALUES (%s, %s, %s, 'text/markdown', %s) RETURNING id
            """,
            (version_id, "team_synthesis" if source.code == "GUÍA-SGI" else "official_source_transcription", uri, captured),
        )
        resource_id = cur.fetchone()[0]
    return source_id, version_id, resource_id


def upsert_document(cur, resource_id: int, source: CorpusSource) -> int:
    document_type, authority = document_kind(source)
    cur.execute(
        """
        INSERT INTO documents (source_resource_id, document_key, title, mime_type, document_type, authority_level)
        VALUES (%s, %s, %s, 'text/markdown', %s, %s)
        ON CONFLICT (source_resource_id, document_key) DO UPDATE SET title = EXCLUDED.title,
            document_type = EXCLUDED.document_type, authority_level = EXCLUDED.authority_level
        RETURNING id
        """,
        (resource_id, DOCUMENT_KEY, source.name, document_type, authority),
    )
    return cur.fetchone()[0]


def sync_chunks(cur, document_id: int, chunks: list[CorpusChunk]) -> dict[str, int]:
    cur.execute("SELECT id, content_hash FROM document_chunks WHERE document_id = %s", (document_id,))
    existing = {row[1]: row[0] for row in cur.fetchall()}
    wanted = {chunk.content_hash for chunk in chunks}
    removed = [cid for h, cid in existing.items() if h not in wanted]
    if removed:
        cur.execute("DELETE FROM document_chunks WHERE id = ANY(%s)", (removed,))
    # Índices temporales negativos para reordenar sin violar UNIQUE(document_id, chunk_index).
    cur.execute("UPDATE document_chunks SET chunk_index = -id WHERE document_id = %s", (document_id,))
    inserted = kept = 0
    for index, chunk in enumerate(chunks):
        metadata = {**chunk.metadata, "part": chunk.part, "parts": chunk.parts}
        if chunk.content_hash in existing:
            cur.execute(
                "UPDATE document_chunks SET chunk_index = %s, heading_path = %s, metadata = %s WHERE id = %s",
                (index, chunk.heading_path, Jsonb(metadata), existing[chunk.content_hash]),
            )
            kept += 1
        else:
            cur.execute(
                """
                INSERT INTO document_chunks (document_id, chunk_index, content, heading_path, metadata,
                                             content_hash, embedding_status)
                VALUES (%s, %s, %s, %s, %s, %s, 'pending')
                """,
                (document_id, index, chunk.content, chunk.heading_path, Jsonb(metadata), chunk.content_hash),
            )
            inserted += 1
    return {"insertados": inserted, "sin_cambios": kept, "borrados": len(removed)}


def register_embedding_model(cur) -> int:
    cur.execute(
        """
        INSERT INTO ai_models (provider, model_name, model_type, dimension, is_active)
        VALUES (%s, %s, 'embedding', %s, TRUE)
        ON CONFLICT (provider, model_name, model_type) DO UPDATE SET dimension = EXCLUDED.dimension, is_active = TRUE
        RETURNING id
        """,
        (settings.embedding_provider, settings.embedding_model, settings.embedding_dimension),
    )
    return cur.fetchone()[0]


async def embed_pending(conn, document_ids: list[int], model_id: int) -> int:
    _, embeddings = build_providers(settings)
    if embeddings is None:
        raise SystemExit("EMBEDDING_PROVIDER/GEMINI_API_KEY no configurados: no se pueden calcular embeddings.")
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, heading_path, content FROM document_chunks
                WHERE document_id = ANY(%s) AND (embedding IS NULL OR embedding_model_id IS DISTINCT FROM %s)
                ORDER BY document_id, chunk_index
                """,
                (document_ids, model_id),
            )
            pending = cur.fetchall()
        done = 0
        batch = settings.embedding_batch_size
        for start in range(0, len(pending), batch):
            rows = pending[start:start + batch]
            vectors = await embeddings.embed_documents([EmbeddingInput(text=r[2], title=r[1]) for r in rows])
            with conn.cursor() as cur:
                for (chunk_id, _, _), vector in zip(rows, vectors, strict=True):
                    cur.execute(
                        """
                        UPDATE document_chunks SET embedding = %s, embedding_model_id = %s, embedded_at = now(),
                               embedding_status = 'completed', embedding_attempts = embedding_attempts + 1,
                               embedding_error = NULL
                        WHERE id = %s
                        """,
                        (HalfVector(vector), model_id, chunk_id),
                    )
            conn.commit()  # avance persistente por lote (reanudable si se corta)
            done += len(rows)
            print(f"  embeddings: {done}/{len(pending)}")
        return done
    finally:
        await embeddings.close()


def show_rows(cur) -> None:
    cur.execute(
        """
        SELECT s.code, s.display_code, rel.code, sv.version_label, sv.status, sv.published_at,
               sr.retrieved_at::date, d.document_type, d.authority_level,
               count(dc.id), count(dc.embedding)
        FROM sources s
        JOIN source_versions sv ON sv.source_id = s.id AND sv.status = 'active'
        JOIN source_resources sr ON sr.source_version_id = sv.id
        JOIN documents d ON d.source_resource_id = sr.id AND d.document_key = %s
        LEFT JOIN sources rel ON rel.id = s.related_source_id
        LEFT JOIN document_chunks dc ON dc.document_id = d.id
        WHERE s.code LIKE 'corpus\\_%%'
        GROUP BY 1, 2, 3, 4, 5, 6, 7, 8, 9 ORDER BY 1
        """,
        (DOCUMENT_KEY,),
    )
    print(f"{'code':17} {'visible':9} {'relacionada':27} {'pub.':10} {'captura':10} {'tipo':10} {'autoridad':18} chunks emb  versión")
    for row in cur.fetchall():
        code, display, rel, version, _status, pub, cap, dtype, auth, n, emb = row
        print(f"{code:17} {display:9} {rel or '-':27} {str(pub or '-'):10} {str(cap):10} {dtype:10} {auth:18} {n:6} {emb:3}  {version[:60]}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--database-url", help="URL explícita (para la base local)")
    target.add_argument("--use-env-database-url", action="store_true",
                        help="Usar DATABASE_URL de .env/SGI_ENV_FILE sin escribirla en la línea de comandos")
    parser.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)
    parser.add_argument("--dry-run", action="store_true", help="Solo parsea y muestra el plan; no escribe.")
    parser.add_argument("--sources-only", action="store_true", help="Carga fuentes/documentos/fragmentos sin embeddings.")
    parser.add_argument("--confirm-production", action="store_true")
    args = parser.parse_args()
    if args.use_env_database_url:
        args.database_url = settings.require_database_url()
    print(f"Destino: {urlparse(args.database_url).hostname}")  # nunca la URL completa (contiene la clave)
    check_target(args.database_url, args.confirm_production)

    parsed = parse_corpus(args.corpus.read_text(encoding="utf-8"), max_chars=settings.rag_max_chunk_chars)
    sources = {**parsed.sources, GUIDE_CODE: GUIDE_SOURCE}
    by_source: dict[str, list[CorpusChunk]] = {}
    for chunk in parsed.chunks:
        by_source.setdefault(chunk.source_code, []).append(chunk)
    missing = sorted(set(by_source) - set(sources))
    if missing:
        raise SystemExit(f"Fragmentos sin fuente en la tabla 0: {missing}")
    print(f"Corpus: {len(parsed.sources)} fuentes oficiales + guía, {len(parsed.chunks)} fragmentos.")
    if args.dry_run:
        for code in sorted(by_source):
            print(f"  {source_code_db(sources[code].code):17} {len(by_source[code]):3} fragmentos  {sources[code].name[:70]}")
        print("DRY RUN: no se escribió nada.")
        return 0

    with psycopg.connect(args.database_url) as conn:
        register_vector(conn)
        document_ids: list[int] = []
        with conn.cursor() as cur:
            for code in sorted(by_source):
                source = sources[code]
                _, _, resource_id = upsert_source(cur, source)
                document_id = upsert_document(cur, resource_id, source)
                document_ids.append(document_id)
                stats = sync_chunks(cur, document_id, by_source[code])
                print(f"  {source_code_db(source.code):17} {stats}")
            model_id = register_embedding_model(cur)
        conn.commit()
        if not args.sources_only:
            print(f"Embeddings con {settings.embedding_model} (dim {settings.embedding_dimension}):")
            asyncio.run(embed_pending(conn, document_ids, model_id))
        with conn.cursor() as cur:
            show_rows(cur)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
