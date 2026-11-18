"""Divide el corpus Markdown en fragmentos citables y extrae sus fuentes.

Formato esperado (DATA/corpus/corpus_unificado_*.md):
- `## 0. Fuentes oficiales del corpus`: tabla con código, nombre, organismo,
  versión/fecha, estado y URL de cada fuente (va a `sources`, no a fragmentos).
- `## 1. Guía…`: síntesis del equipo (capa `guia`, no oficial); cita fuentes F-xx.
- `## [F-xx] …`: una sección por fuente oficial (capa `fuente`), con un bloque de
  metadatos (`> - url: …`, `> - tipo: …`) y fragmentos `###`/`####` con el texto.

Cada encabezado con cuerpo propio produce un fragmento con su ruta H2 › H3 › H4.
Los fragmentos largos se parten por párrafos con un párrafo de solapamiento.
Sin dependencias de base de datos ni de IA: se prueba de forma aislada.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

_HEADING = re.compile(r"^(#{1,4})\s+(.*\S)\s*$")
_ESCAPE = re.compile(r"\\([\\`*_{}\[\]()#+\-.!:&|<>=~])")
_SOURCE_TAG = re.compile(r"^\[(F-\d{2}|GUÍA)\]\s*")
_CITED = re.compile(r"\bF-\d{2}\b")
_STEP = re.compile(r"\bPaso\s+(\d+)\b", re.IGNORECASE)
_ARTICLE = re.compile(r"\b(Arts?\.\s*[\d.]+(?:\s*(?:a|y)\s*[\d.]+)?(?:\s*inc\.\s*\w\))?)", re.IGNORECASE)
_MD_LINK = re.compile(r"\[[^\]]*\]\((https?://[^)\s]+)\)")
_META_LINE = re.compile(r"^>\s*-\s*([a-z_]+):\s*(.*?)\s*$")

SKIPPED_H2_PREFIXES = ("Cómo está organizado", "0. Fuentes oficiales", "2. Contenido de las fuentes")
GUIDE_CODE = "GUIA"


def unescape(text: str) -> str:
    return _ESCAPE.sub(r"\1", text)


@dataclass(frozen=True, slots=True)
class CorpusSource:
    """Fila de la tabla 0 + metadatos de la sección de la fuente."""

    code: str  # "F-03"
    name: str
    publisher: str
    version: str
    status: str
    url: str | None
    kind: str | None = None  # normativo | informativo_oficial | …
    consulted: str | None = None  # fecha de consulta (dd/mm/yyyy)


@dataclass(frozen=True, slots=True)
class CorpusChunk:
    source_code: str  # "F-03" o "GUIA"
    layer: str  # "fuente" | "guia"
    heading_path: str
    content: str
    part: int = 1
    parts: int = 1
    metadata: dict = field(default_factory=dict)

    @property
    def content_hash(self) -> str:
        return hashlib.sha256(f"{self.heading_path}\n{self.content}".encode()).hexdigest()


@dataclass(slots=True)
class ParsedCorpus:
    sources: dict[str, CorpusSource]
    chunks: list[CorpusChunk]


def _first_url(cell: str) -> str | None:
    match = _MD_LINK.search(cell)
    return match.group(1) if match else None


def _parse_sources_table(lines: list[str]) -> dict[str, dict]:
    rows: dict[str, dict] = {}
    for line in lines:
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 6 or not re.fullmatch(r"F-\d{2}", unescape(cells[0])):
            continue
        rows[unescape(cells[0])] = {
            "name": unescape(cells[1]),
            "publisher": unescape(cells[2]),
            "version": unescape(cells[3]),
            "status": unescape(cells[4]),
            "url": _first_url(cells[5]),
        }
    return rows


def _split_paragraphs(text: str, max_chars: int) -> list[str]:
    """Agrupa párrafos hasta `max_chars`, repitiendo el último párrafo como solapamiento."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    parts: list[list[str]] = [[]]
    size = 0
    for paragraph in paragraphs:
        if parts[-1] and size + len(paragraph) > max_chars:
            overlap = parts[-1][-1]
            parts.append([overlap] if len(overlap) < max_chars // 2 else [])
            size = sum(len(p) for p in parts[-1])
        parts[-1].append(paragraph)
        size += len(paragraph)
    return ["\n\n".join(p) for p in parts if p]


def _clean_heading(raw: str) -> str:
    return " ".join(unescape(raw).split())


def parse_corpus(markdown: str, *, max_chars: int = 2500, min_chars: int = 60) -> ParsedCorpus:
    lines = markdown.splitlines()
    table_rows: dict[str, dict] = {}
    source_meta: dict[str, dict] = {}
    chunks: list[CorpusChunk] = []

    path: dict[int, str] = {}
    h2_kind: str | None = None  # "skip" | "guia" | "fuente"
    h2_code: str | None = None
    h2_lines: list[str] = []
    body: list[str] = []

    def flush() -> None:
        if h2_kind not in ("guia", "fuente"):
            return
        text = "\n".join(body).strip()
        if len(text) < min_chars or max(path) < 3:
            return
        heading_path = " › ".join(_SOURCE_TAG.sub("", path[level]) for level in sorted(path) if level >= 2)
        own_title = path[max(path)]
        tag = _SOURCE_TAG.match(own_title)
        code = (tag.group(1) if tag else h2_code) or GUIDE_CODE
        code = GUIDE_CODE if code == "GUÍA" else code
        layer = "guia" if h2_kind == "guia" else "fuente"
        meta: dict = {"source_code": code, "display_code": "GUÍA-SGI" if layer == "guia" else code, "layer": layer}
        step = _STEP.search(own_title)
        article = _ARTICLE.search(own_title)
        if step:
            meta["step"] = int(step.group(1))
        if article:
            meta["article"] = article.group(1)
        if layer == "guia":
            meta["cited_sources"] = sorted(set(_CITED.findall(text)))
        pieces = _split_paragraphs(text, max_chars) if len(text) > max_chars else [text]
        for index, piece in enumerate(pieces, start=1):
            chunks.append(CorpusChunk(code, layer, heading_path, unescape(piece), index, len(pieces), dict(meta)))

    for line in lines:
        heading = _HEADING.match(line)
        if heading:
            flush()
            body = []
            level, title = len(heading.group(1)), _clean_heading(heading.group(2))
            if level == 1:
                continue
            if level == 2:
                if h2_kind == "skip" and h2_lines:
                    table_rows.update(_parse_sources_table(h2_lines))
                h2_lines = []
                tag = _SOURCE_TAG.match(title)
                if title.startswith(SKIPPED_H2_PREFIXES):
                    h2_kind, h2_code = "skip", None
                elif title.startswith("1. Guía"):
                    h2_kind, h2_code = "guia", GUIDE_CODE
                elif tag:
                    h2_kind, h2_code = "fuente", tag.group(1)
                    source_meta.setdefault(h2_code, {})
                else:
                    h2_kind, h2_code = "skip", None
            path = {lvl: txt for lvl, txt in path.items() if lvl < level}
            path[level] = title
            continue
        if h2_kind == "skip":
            h2_lines.append(line)
            continue
        if path and max(path) == 2:
            # Bloque de metadatos / nota de la sección H2: no es un fragmento.
            meta_line = _META_LINE.match(unescape(line))
            if meta_line and h2_kind == "fuente":
                key, value = meta_line.group(1), unescape(meta_line.group(2))
                source_meta[h2_code].setdefault(key.replace("\\", ""), value)
            continue
        body.append(line)
    flush()
    if h2_kind == "skip" and h2_lines:
        table_rows.update(_parse_sources_table(h2_lines))

    sources: dict[str, CorpusSource] = {}
    for code, row in table_rows.items():
        meta = source_meta.get(code, {})
        sources[code] = CorpusSource(
            code=code,
            name=row["name"],
            publisher=row["publisher"],
            version=row["version"],
            status=row["status"],
            url=row["url"] or _first_url(meta.get("url", "")),
            kind=meta.get("tipo"),
            consulted=meta.get("fecha_consulta"),
        )
    # URL oficial en cada fragmento de fuente (para la cita).
    with_urls = []
    for chunk in chunks:
        if chunk.layer == "fuente" and chunk.source_code in sources and sources[chunk.source_code].url:
            chunk.metadata["url"] = sources[chunk.source_code].url
        with_urls.append(chunk)
    return ParsedCorpus(sources=sources, chunks=with_urls)
