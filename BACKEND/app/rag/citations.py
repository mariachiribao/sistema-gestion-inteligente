"""Validación de citas en el backend y armado de citas/fuentes para la respuesta.

El modelo cita con [n] (fragmento n) o [caso] (contexto determinista). Toda cita que no
corresponda a un fragmento entregado se elimina del texto: el frontend nunca recibe una
referencia que no se pueda verificar.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.repositories.rag import RetrievedChunk

CASE_MARKER = "caso"
# Un fragmento de la guía que cita más fuentes que esto no las vuelca a `sources`.
MAX_GUIDE_SOURCES_EXPANDED = 3
_MARKER = re.compile(r"\[\s*(caso|\d+(?:\s*[,;]\s*\d+)*)\s*\]", re.IGNORECASE)
_TRIM = " \n\t.,;:-*"
_NO_EVIDENCE = re.compile(r"no encuentro esa información en las fuentes integradas", re.IGNORECASE)


@dataclass(slots=True)
class CitationCheck:
    text: str
    cited_fragments: list[int] = field(default_factory=list)  # 1-based, en orden de aparición
    cites_case: bool = False
    invalid_markers: int = 0

    @property
    def has_valid_citations(self) -> bool:
        return bool(self.cited_fragments) or self.cites_case

    @property
    def has_content(self) -> bool:
        """Hay texto real además de los marcadores de cita (evita respuestas vacías o solo "[1]")."""
        return len(_MARKER.sub("", self.text).strip(_TRIM)) >= 15


def validate_citations(answer: str, fragment_count: int) -> CitationCheck:
    cited: list[int] = []
    cites_case = False
    invalid = 0

    def replace(match: re.Match) -> str:
        nonlocal cites_case, invalid
        value = match.group(1).lower()
        if value == CASE_MARKER:
            cites_case = True
            return "[caso]"
        kept = []
        for token in re.split(r"[,;]", value):
            number = int(token.strip())
            if 1 <= number <= fragment_count:
                kept.append(number)
                if number not in cited:
                    cited.append(number)
            else:
                invalid += 1
        return "".join(f"[{n}]" for n in kept)

    text = _MARKER.sub(replace, answer)
    text = re.sub(r"[ \t]+([.,;:])", r"\1", text)
    text = re.sub(r"[ \t]{2,}", " ", text).strip()
    return CitationCheck(text=text, cited_fragments=cited, cites_case=cites_case, invalid_markers=invalid)


def strip_markers(text: str) -> str:
    """Quita las marcas [n] / [caso] de una respuesta previa antes de reenviarla como historial.

    Los números remiten a los fragmentos de ESA pregunta: en la siguiente, [2] sería otro
    fragmento y el modelo podría copiar una cita que la validación aceptaría por error.
    """
    text = _MARKER.sub("", text)
    text = re.sub(r"[ \t]+([.,;:])", r"\1", text)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def declares_no_evidence(answer: str) -> bool:
    return bool(_NO_EVIDENCE.search(answer))


def build_citations(
    check: CitationCheck,
    chunks: list[RetrievedChunk],
    official_by_code: dict[str, dict[str, Any]],
    case_sources: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    citations: list[dict[str, Any]] = []
    for number in check.cited_fragments:
        chunk = chunks[number - 1]
        section = chunk.heading_path.split(" › ")[-1] if chunk.heading_path else None
        citation = {
            "n": number,
            "chunk_id": chunk.chunk_id,
            "source_code": chunk.display_code or chunk.source_code,
            "title": chunk.source_name,
            "section": section,
            "fragment": chunk.content[:500] + ("…" if len(chunk.content) > 500 else ""),
            "url": chunk.source_url if chunk.is_official else None,
            "official": chunk.is_official,
        }
        if not chunk.is_official:
            # Fragmento de la guía del equipo: apunta a las fuentes oficiales que cita.
            refs = [official_by_code[c] for c in chunk.metadata.get("cited_sources", []) if c in official_by_code]
            citation["official_sources"] = [
                {"source_code": r["display_code"], "title": r["name"], "url": r["url"]} for r in refs
            ]
            citation["label"] = (
                "Síntesis del equipo basada en " + ", ".join(r["display_code"] for r in refs)
                if refs else "Síntesis del equipo, no oficial"
            )
        citations.append(citation)
    if check.cites_case:
        citations.append({
            "n": CASE_MARKER,
            "source_code": "CASO",
            "title": "Resultado de la consulta territorial (flujo determinista)",
            "official": True,
            "sources": [s.get("code") for s in case_sources if s.get("code")],
        })
    return citations


def build_sources(
    check: CitationCheck,
    chunks: list[RetrievedChunk],
    official_by_code: dict[str, dict[str, Any]],
    related: dict[str, str],
    case_sources: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Fuentes que respaldan la respuesta, sin repetir la misma norma dos veces.

    Una fuente del corpus relacionada con una fuente ya integrada (p. ej. corpus_f03 ↔
    gcba_resolucion_96_agc_25) se informa una sola vez, con ambos códigos.
    """
    merged: dict[str, dict[str, Any]] = {}

    def add(key: str, entry: dict[str, Any]) -> None:
        if key in merged:
            for field_name, value in entry.items():
                merged[key].setdefault(field_name, value)
                if field_name == "codes":
                    merged[key]["codes"] = sorted(set(merged[key]["codes"]) | set(value))
        else:
            merged[key] = entry

    if check.cites_case:
        for source in case_sources:
            if source.get("code"):
                add(source["code"], {"origin": "consulta_territorial", "codes": [source["code"]], "name": source.get("name"),
                                     "url": source.get("url"), "version": source.get("version"),
                                     "source_version_id": source.get("source_version_id")})
    for number in check.cited_fragments:
        chunk = chunks[number - 1]
        if chunk.is_official:
            key = related.get(chunk.source_code, chunk.source_code)
            add(key, {"origin": "corpus_normativo", "codes": [chunk.source_code], "display_code": chunk.display_code,
                      "name": chunk.source_name,
                      "url": chunk.source_url, "source_version_id": chunk.source_version_id})
        else:
            refs = chunk.metadata.get("cited_sources", [])
            if len(refs) > MAX_GUIDE_SOURCES_EXPANDED:
                continue  # p. ej. la tabla resumen de la guía: sus fuentes quedan en la cita, no en `sources`
            for code in refs:
                ref = official_by_code.get(code)
                if ref:
                    key = ref.get("related_source_code") or ref["code"]
                    add(key, {"origin": "corpus_normativo", "codes": [ref["code"]], "display_code": ref["display_code"],
                              "name": ref["name"],
                              "url": ref["url"], "source_version_id": ref["source_version_id"]})
    return list(merged.values())
