"""Verificación determinista de las condiciones de cada variante de trámite.

Las variantes (`procedure_variants.conditions`) traen condiciones estructuradas, por ejemplo la
Declaración Responsable Exprés: superficie ≤ 200 m², edificio no catalogado, sin área especial
o protegida, sin entrepiso, accesibilidad. Antes nadie las evaluaba: una consulta de 250 m²
recibía "exprés" sin advertencia.

Solo se verifica lo que el sistema conoce con datos oficiales o declarados:
  - superficie declarada (surface_m2) contra `surface_max_m2`;
  - indicador `catalogado` del Código Urbanístico contra `catalogued_building_not_allowed`;
  - distritos especiales de la parcela contra `special_or_protected_area_not_allowed`
    (queda "a revisar": no todo distrito especial excluye la vía).
El resto (entrepiso, accesibilidad, tipo de ubicación, mercadería) se informa como
"a verificar por la persona". Nunca se presenta una variante como habilitada: el resultado
es `not_eligible`, `needs_review` o `no_blocking_condition_found`.
"""

from __future__ import annotations

from typing import Any

# Condiciones que el sistema no puede conocer: se listan para que la persona las verifique.
_SELF_CHECK = {
    "mezzanines_not_allowed": "El local no puede tener entrepisos.",
    "accessibility_compliance_required": "El local debe cumplir las condiciones de accesibilidad.",
    "excluded_locations": "El local no puede estar en una ubicación excluida (galería, centro comercial, mercado, estación, etc.).",
    "excluded_products": "No se pueden comercializar los productos excluidos (explosivos, inflamables, medicamentos sin envasar).",
    "activity_specific_regulation_may_exclude": "La actividad no debe tener un régimen específico que la excluya.",
}


def _check(condition: str, status: str, detail: str) -> dict[str, str]:
    return {"condition": condition, "status": status, "detail": detail}


def evaluate_variant(
    conditions: dict[str, Any] | None,
    *,
    surface_m2: float | None,
    catalogado: int | None,
    special_districts: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    conditions = conditions or {}
    checks: list[dict[str, str]] = []

    max_surface = conditions.get("surface_max_m2")
    if max_surface is not None:
        limit = float(max_surface)
        if surface_m2 is None:
            checks.append(_check("surface_max_m2", "unknown",
                                 f"La vía exige una superficie de hasta {limit:g} m²; no se informó la superficie del local."))
        elif surface_m2 > limit:
            checks.append(_check("surface_max_m2", "not_met",
                                 f"La superficie declarada ({surface_m2:g} m²) supera el máximo de {limit:g} m² de esta vía."))
        else:
            checks.append(_check("surface_max_m2", "met",
                                 f"La superficie declarada ({surface_m2:g} m²) está dentro del máximo de {limit:g} m²."))

    if conditions.get("catalogued_building_not_allowed"):
        if catalogado is None:
            checks.append(_check("catalogued_building_not_allowed", "unknown",
                                 "No hay dato de catalogación del edificio para esta parcela."))
        elif int(catalogado) > 0:
            checks.append(_check("catalogued_building_not_allowed", "not_met",
                                 "La parcela figura como catalogada en el Código Urbanístico; esta vía no admite edificios catalogados."))
        else:
            checks.append(_check("catalogued_building_not_allowed", "met",
                                 "La parcela no figura como catalogada en el Código Urbanístico."))

    if conditions.get("special_or_protected_area_not_allowed"):
        districts = special_districts or []
        if districts:
            codes = ", ".join(sorted({str(d.get("special_code") or d.get("group_code")) for d in districts}))
            checks.append(_check("special_or_protected_area_not_allowed", "needs_review",
                                 f"La parcela está en un distrito especial ({codes}); revisar si excluye esta vía."))
        else:
            checks.append(_check("special_or_protected_area_not_allowed", "met",
                                 "La parcela no tiene distritos especiales cargados."))

    for key, detail in _SELF_CHECK.items():
        if conditions.get(key):
            checks.append(_check(key, "self_check", detail))

    statuses = {c["status"] for c in checks}
    if "not_met" in statuses:
        status = "not_eligible"
    elif "needs_review" in statuses or "unknown" in statuses:
        status = "needs_review"
    else:
        status = "no_blocking_condition_found"
    return {"status": status, "checks": checks}


def annotate_procedures(
    procedures: list[dict[str, Any]],
    *,
    surface_m2: float | None,
    urban_rule: dict[str, Any] | None,
) -> list[str]:
    """Agrega `eligibility` a cada variante y devuelve las advertencias resultantes."""
    catalogado = (urban_rule or {}).get("catalogado") if urban_rule else None
    special_districts = (urban_rule or {}).get("special_districts") or []
    warnings: list[str] = []
    for procedure in procedures:
        for variant in procedure.get("variantes") or []:
            if not variant.get("conditions"):
                continue
            result = evaluate_variant(
                variant.get("conditions"), surface_m2=surface_m2,
                catalogado=catalogado if urban_rule else None, special_districts=special_districts,
            )
            variant["eligibility"] = result
            if result["status"] == "not_eligible":
                warnings.append("PROCEDURE_VARIANT_CONDITIONS_NOT_MET")
            elif any(c["condition"] == "surface_max_m2" and c["status"] == "unknown" for c in result["checks"]):
                warnings.append("SURFACE_REQUIRED_FOR_PROCEDURE_VARIANT")
    return list(dict.fromkeys(warnings))
