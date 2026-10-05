"""Prueba que el chunker conserve jerarquía de encabezados y páginas de origen."""

from app.rag.chunker import structure_aware_chunks


def test_structure_heading_and_pages():
    chunks = structure_aware_chunks(
        [
            "TÍTULO 1\nArtículo 1\nTexto normativo",
            "Continuación del texto",
        ]
    )
    assert chunks
    assert "TÍTULO 1" in chunks[0].heading_path
    assert "Artículo 1" in chunks[0].heading_path
    assert chunks[0].page_from == 1
    assert chunks[0].page_to == 2
