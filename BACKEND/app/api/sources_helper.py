"""Recolección de `source_version_id` de las respuestas, para adjuntar `sources`.

Reemplaza la lógica que estaba duplicada en varias rutas: un único lugar define
de qué bloques del contexto territorial sale la procedencia.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any


def _add(ids: set[int], value: Any) -> None:
    if value is not None:
        ids.add(int(value))


def _add_from_items(ids: set[int], items: Iterable[Mapping[str, Any]] | None, key: str = "source_version_id") -> None:
    for item in items or []:
        _add(ids, item.get(key))


def territory_source_ids(data: Mapping[str, Any]) -> set[int]:
    """Parcela (atributos y geometría), reglas urbanísticas, distritos especiales y usos del suelo."""
    ids: set[int] = set()
    parcel = data.get("parcel") or {}
    _add(ids, parcel.get("source_version_id"))
    _add(ids, parcel.get("geometry_source_version_id"))
    for rule in data.get("urban_rules") or []:
        _add(ids, rule.get("source_version_id"))
        _add_from_items(ids, rule.get("special_districts"))
    _add_from_items(ids, data.get("land_use"))
    return ids


def procedure_source_ids(mapping: Mapping[str, Any], procedures: Iterable[Mapping[str, Any]]) -> set[int]:
    """Mapeo Anexo II y cada trámite con sus requisitos, documentos, pasos, reglas y variantes."""
    ids: set[int] = set()
    _add(ids, mapping.get("source_version_id"))
    for procedure in procedures:
        _add(ids, procedure.get("source_version_id"))
        _add(ids, procedure.get("procedure_source_version_id"))
        for collection in ("requisitos", "documentos", "pasos", "reglas", "variantes"):
            _add_from_items(ids, procedure.get(collection))
    return ids
