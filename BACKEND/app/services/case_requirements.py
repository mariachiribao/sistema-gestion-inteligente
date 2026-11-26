"""Requisitos y documentación del caso, agrupados para el panel.

Ordena lo que ya devuelve `/territory` (`procedures.items[].requisitos/documentos` y
`variantes[].eligibility.checks`) en tres grupos:

  - `required`     lo que se necesita sí o sí (requisitos no condicionales y condiciones de la vía,
                   con su estado: cumple / no cumple / falta un dato / a revisar);
  - `conditional`  lo que depende del caso (requisitos y documentos `conditional`): se muestran
                   siempre como condicionales, nunca como obligatorios;
  - `self_check`   condiciones que el sistema no puede verificar y la persona todavía no declaró
                   ("verificá vos").

`pending` lista qué dato falta y qué ítems desbloquea. No inventa nada: si un requisito no tiene
estado conocido, queda `unknown`; si la vía no tiene costo cargado, `cost` es None.
"""

from __future__ import annotations

from typing import Any

from app.services.procedure_eligibility import SELF_CHECK_FIELD

# Campo de las condiciones de un requisito (`conditions.field`) → condición de la variante que lo evalúa.
FIELD_TO_CHECK = {
    "surface_m2": "surface_max_m2",
    "merchandise": "excluded_products",
    "location_type": "excluded_locations",
    "special_area_excluded": "special_or_protected_area_not_allowed",
    "catalogued_or_restricted_building": "catalogued_building_not_allowed",
    "accessibility_compliant": "accessibility_compliance_required",
    "has_mezzanine": "mezzanines_not_allowed",
    "requires_specific_regime": "activity_specific_regulation_may_exclude",
}

# Estado del check de elegibilidad → estado del ítem en el panel.
_CHECK_STATUS = {
    "met": "met",
    "not_met": "not_met",
    "unknown": "missing_data",
    "needs_review": "needs_review",
    "self_check": "self_check",
}

# Dato que desbloquea cada condición (para "qué dato falta").
_UNLOCKED_BY = {
    "surface_max_m2": "surface_m2",
    "surface_max_effective_m2": "surface_m2",
    **SELF_CHECK_FIELD,
}


def _selected_variant(procedure: dict[str, Any], procedure_type_code: str | None) -> dict[str, Any] | None:
    variants = procedure.get("variantes") or []
    if procedure_type_code:
        for variant in variants:
            if variant.get("code") == procedure_type_code:
                return variant
    return variants[0] if len(variants) == 1 else None


def _item(kind: str, source: dict[str, Any], status: str, **extra: Any) -> dict[str, Any]:
    return {
        "kind": kind,
        "code": source.get("code"),
        "title": source.get("title"),
        "description": source.get("description"),
        "status": status,
        "source_version_id": source.get("source_version_id"),
        **extra,
    }


def build_case_requirements(case: dict[str, Any]) -> dict[str, Any] | None:
    """Agrupa requisitos y documentación del trámite del caso. None si no hay trámite cargado."""
    items = ((case.get("procedures") or {}).get("items")) or []
    if not items:
        return None
    procedure_type_code = (case.get("procedure_type_mapping") or {}).get("procedure_type_code")

    required: list[dict[str, Any]] = []
    conditional: list[dict[str, Any]] = []
    self_check: list[dict[str, Any]] = []
    pending: dict[str, list[str]] = {}
    seen: set[str] = set()
    procedure_summary: list[dict[str, Any]] = []
    cost: dict[str, Any] | None = None

    for procedure in items:
        variant = _selected_variant(procedure, procedure_type_code)
        checks = {c.get("condition"): c for c in ((variant or {}).get("eligibility") or {}).get("checks") or []}
        used_checks: set[str] = set()
        if variant and cost is None and variant.get("cost"):
            cost = dict(variant["cost"])
        procedure_summary.append({
            "code": procedure.get("code"), "name": procedure.get("name"),
            "variant_code": (variant or {}).get("code"), "variant_name": (variant or {}).get("name"),
            "eligibility_status": ((variant or {}).get("eligibility") or {}).get("status"),
        })

        documents = {d.get("code"): d for d in procedure.get("documentos") or []}
        for kind, rows in (("requisito", procedure.get("requisitos") or []), ("documento", procedure.get("documentos") or [])):
            for row in rows:
                code = str(row.get("code") or "")
                if not code or code in seen:
                    continue
                seen.add(code)
                is_document = kind == "documento" or code in documents
                conditions = row.get("conditions") or {}
                field = conditions.get("field")
                check_name = FIELD_TO_CHECK.get(field) if field else None
                check = checks.get(check_name) if check_name else None

                if row.get("conditional"):
                    conditional.append(_item(kind, row, "conditional", is_document=is_document,
                                             condition=conditions.get("trigger")))
                    continue
                if check is None:
                    # Requisito sin condición evaluable (p. ej. miBA nivel 3): se necesita, sin estado propio.
                    required.append(_item(kind, row, "required", is_document=is_document))
                    continue

                used_checks.add(check_name)
                status = _CHECK_STATUS.get(str(check.get("status")), "unknown")
                extra = {"is_document": is_document, "detail": check.get("detail"), "check": check_name}
                if check.get("origin"):
                    extra["origin"] = check["origin"]
                unlocked_by = _UNLOCKED_BY.get(check_name)
                if status in ("missing_data", "self_check") and unlocked_by:
                    extra["unlocked_by"] = unlocked_by
                    pending.setdefault(unlocked_by, []).append(code)
                (self_check if status == "self_check" else required).append(_item(kind, row, status, **extra))

        # Condiciones de la vía sin requisito propio (p. ej. el tope del Cuadro 3.3 para la mixtura).
        for name, check in checks.items():
            if name in used_checks:
                continue
            status = _CHECK_STATUS.get(str(check.get("status")), "unknown")
            unlocked_by = _UNLOCKED_BY.get(name)
            extra: dict[str, Any] = {"is_document": False, "detail": check.get("detail"), "check": name}
            if check.get("origin"):
                extra["origin"] = check["origin"]
            if status in ("missing_data", "self_check") and unlocked_by:
                extra["unlocked_by"] = unlocked_by
                pending.setdefault(unlocked_by, []).append(name)
            source = {"code": name, "title": check.get("detail"), "description": None,
                      "source_version_id": (variant or {}).get("source_version_id")}
            (self_check if status == "self_check" else required).append(_item("condicion", source, status, **extra))

    return {
        "procedures": procedure_summary,
        "required": required,
        "conditional": conditional,
        "self_check": self_check,
        "pending": [{"field": field, "unlocks": codes} for field, codes in pending.items()],
        "cost": cost,
    }
