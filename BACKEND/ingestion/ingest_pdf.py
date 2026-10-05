"""
Ingesta un PDF en `documents` y `document_chunks`; la generación de embeddings se hace aparte.

Uso: `python -m ingestion.ingest_pdf ARCHIVO --source-version-id ID`.
El contenido se fragmenta con `app.rag.chunker` y se almacena junto con metadatos y hash SHA-256.
"""

import argparse
import hashlib
from pathlib import Path

import fitz
from psycopg.types.json import Jsonb

from app.core.database import close_sync_pool, open_sync_pool, sync_connection
from app.rag.chunker import structure_aware_chunks


def compute_sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingesta un PDF en PostgreSQL.")
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--source-version-id", type=int, required=True)
    parser.add_argument("--document-key", required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--activity-code")
    args = parser.parse_args()

    if not args.pdf.is_file():
        raise FileNotFoundError(f"El archivo {args.pdf} no existe.")

    with fitz.open(args.pdf) as pdf:
        pages = [page.get_text("text") for page in pdf]
        page_count = len(pages)
    chunks = structure_aware_chunks(pages)
    checksum = compute_sha256(args.pdf)

    open_sync_pool()
    try:
        with sync_connection() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.documents (
                    source_version_id, document_key, title, uri, mime_type,
                    page_count, checksum_sha256, metadata
                ) VALUES (%s, %s, %s, %s, 'application/pdf', %s, %s, %s)
                ON CONFLICT (source_version_id, document_key) DO UPDATE SET
                    title = EXCLUDED.title,
                    uri = EXCLUDED.uri,
                    page_count = EXCLUDED.page_count,
                    checksum_sha256 = EXCLUDED.checksum_sha256,
                    metadata = EXCLUDED.metadata
                RETURNING id
                """,
                (
                    args.source_version_id,
                    args.document_key,
                    args.title,
                    str(args.pdf.resolve()),
                    page_count,
                    checksum,
                    Jsonb({"ingestion": "structure-aware"}),
                ),
            )
            document_id = cur.fetchone()[0]
            cur.execute("DELETE FROM public.document_chunks WHERE document_id = %s", (document_id,))

            records = []
            for index, chunk in enumerate(chunks):
                metadata = {"document_key": args.document_key}
                if args.activity_code:
                    metadata["activity_code"] = args.activity_code
                records.append(
                    (
                        document_id,
                        index,
                        chunk.content,
                        chunk.heading_path,
                        chunk.page_from,
                        chunk.page_to,
                        Jsonb(metadata),
                    )
                )
            if records:
                cur.executemany(
                    """
                    INSERT INTO public.document_chunks (
                        document_id, chunk_index, content, heading_path,
                        page_from, page_to, metadata
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    records,
                )
            print(f"Documento '{args.title}' ingerido: {len(chunks)} chunks.")
    finally:
        close_sync_pool()


if __name__ == "__main__":
    main()
