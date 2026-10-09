"""Extrae un PDF y lo publica como documento + chunks en el modelo RAG del MVP."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

import fitz

from app.core.database import close_sync_pool, open_sync_pool, sync_connection
from app.rag.chunker import structure_aware_chunks


def compute_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--source-resource-id", type=int, required=True)
    parser.add_argument("--document-key", required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument(
        "--document-type",
        choices=("normative", "procedure", "guide", "form", "annex", "other"),
        default="other",
    )
    parser.add_argument(
        "--authority-level",
        choices=("primary_normative", "official_procedure", "official_guidance", "contextual", "unknown"),
        default="unknown",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if not args.pdf.is_file():
        raise FileNotFoundError(args.pdf)

    with fitz.open(args.pdf) as pdf:
        pages = [page.get_text("text") for page in pdf]
        page_count = len(pages)
    chunks = structure_aware_chunks(pages)
    checksum = compute_sha256(args.pdf)
    size_bytes = args.pdf.stat().st_size

    open_sync_pool()
    try:
        with sync_connection() as conn, conn.cursor() as cur:
            cur.execute(
                """
                UPDATE source_resources
                SET size_bytes = %s,
                    checksum_sha256 = %s,
                    retrieved_at = COALESCE(retrieved_at, NOW())
                WHERE id = %s
                """,
                (size_bytes, checksum, args.source_resource_id),
            )
            if cur.rowcount != 1:
                raise ValueError(f"No existe source_resource_id={args.source_resource_id}.")

            cur.execute(
                """
                INSERT INTO documents(
                    source_resource_id,
                    document_key,
                    title,
                    mime_type,
                    page_count,
                    document_type,
                    authority_level
                ) VALUES (%s, %s, %s, 'application/pdf', %s, %s, %s)
                ON CONFLICT(source_resource_id, document_key) DO UPDATE SET
                    title = EXCLUDED.title,
                    mime_type = EXCLUDED.mime_type,
                    page_count = EXCLUDED.page_count,
                    document_type = EXCLUDED.document_type,
                    authority_level = EXCLUDED.authority_level
                RETURNING id
                """,
                (
                    args.source_resource_id,
                    args.document_key,
                    args.title,
                    page_count,
                    args.document_type,
                    args.authority_level,
                ),
            )
            document_id = cur.fetchone()[0]

            cur.execute("DELETE FROM document_chunks WHERE document_id = %s", (document_id,))
            if chunks:
                cur.executemany(
                    """
                    INSERT INTO document_chunks(
                        document_id,
                        chunk_index,
                        content,
                        heading_path,
                        page_from,
                        page_to
                    ) VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    [
                        (
                            document_id,
                            index,
                            chunk.content,
                            chunk.heading_path,
                            chunk.page_from,
                            chunk.page_to,
                        )
                        for index, chunk in enumerate(chunks)
                    ],
                )
            conn.commit()
    finally:
        close_sync_pool()

    print(f"Documento '{args.title}' ingerido: {len(chunks)} chunks.")
    print(f"SHA256: {checksum}")


if __name__ == "__main__":
    main()
