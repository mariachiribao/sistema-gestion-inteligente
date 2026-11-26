"""Kit de documentos de muestra (ficticios): manifiesto y lista blanca por sha256.

Solo se aceptan en el expediente los archivos del kit (`sample_kit/manifest.json`, generado por
`scripts/build_sample_kit.py`). Así nunca llega un documento real a la IA ni a la base.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

KIT_DIR = Path(__file__).resolve().parents[2] / "sample_kit"


@lru_cache(maxsize=1)
def manifest() -> dict[str, Any]:
    path = KIT_DIR / "manifest.json"
    if not path.is_file():
        return {"version": 0, "items": [], "persona": {}, "local": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def by_sha256(sha256: str) -> dict[str, Any] | None:
    for item in manifest().get("items") or []:
        if item.get("sha256") == sha256:
            return item
    return None


def public_items() -> list[dict[str, Any]]:
    """Lista para descargar desde el frontend (`/kit/<file>`), sin hashes ni respuestas esperadas."""
    return [
        {"id": i["id"], "file": i["file"], "slot": i["slot"], "description": i["description"],
         "has_intentional_error": bool(i.get("expected_errors"))}
        for i in manifest().get("items") or []
    ]


def persona() -> dict[str, Any]:
    return dict(manifest().get("persona") or {})
