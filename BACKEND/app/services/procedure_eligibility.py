"""Verificación determinista de las condiciones de cada variante de trámite.

Las variantes (`procedure_variants.conditions`) traen condiciones estructuradas, por ejemplo la
Declaración Responsable Exprés: superficie ≤ 200 m², edificio no catalogado, sin área especial
o protegida, sin entrepiso, accesibilidad. Antes nadie las evaluaba: una consulta de 250 m²
recibía "exprés" sin advertencia.

Se verifica lo que el sistema conoce con datos oficiales o declarados por la persona:
  - superficie declarada (surface_m2) contra `surface_max_m2`;
  - superficie contra el máximo efectivo: el menor entre el tope de la vía y el del Cuadro de
    Usos 3.3 para la mixtura de la parcela (`surface_max_effective_m2`, solo si el Cuadro 3.3
    es más estricto que la vía);
  - indicador `catalogado` del Código Urbanístico contra `catalogued_building_not_allowed`;
  - distritos especiales de la parcela contra `special_or_protected_area_not_allowed`
    (queda "a revisar": no todo distrito especial excluye la vía);
  - datos del local declarados por la persona (`premises`): entrepiso, tipo de ubicación,
    accesibilidad, productos excluidos y régimen específico. Sin declaración quedan como
    "a verificar por la persona" (`self_check`). Un dato declarado lleva `origin: "declared"`:
    es lo que dijo la persona, no una verificación del sistema.
Nunca se presenta una variante como habilitada: el resultado es `not_eligible`, `needs_review`
o `no_blocking_condition_found`.
"""

from __future__ import annotations

from typing import Any

# Condiciones que el sistema no puede conocer por sí mismo: sin declaración, se listan para que
# la persona las verifique.
_SELF_CHECK = {
    "mezzanines_not_allowed": "El local no puede tener entrepisos.",
    "accessibility_compliance_required": "El local debe cumplir las condiciones de accesibilidad.",
    "excluded_locations": "El local no puede estar en una ubicación excluida (galería, centro comercial, mercado, estación, etc.).",
    "excluded_products": "No se pueden comercializar los productos excluidos (explosivos, inflamables, medicamentos sin envasar).",
    "activity_specific_regulation_may_exclude": "La actividad no debe tener un régimen específico que la excluya.",
}

# Tipos de ubicación excluidos de la vía exprés (Res. 96/AGC/25, Anexo I, art. 23 a).
# Mismos valores que el requisito UBICACION_NO_EXCLUIDA (`conditions.values`).
EXCLUDED_LOCATION_TYPES = (
    "galeria", "centro_comercial", "paseo_compras", "mercado", "patio_gastronomico",
    "estacion_subte", "estacion_tren", "aeropuerto", "complejo_comercial",
)
LOCATION_TYPE_NONE = "ninguna"

# Datos del local que la persona puede declarar (`premises`), con el nombre de campo que usan
# las condiciones de los requisitos (`procedure_requirements.conditions.field`).
PREMISES_FIELDS = (
    "has_mezzanine", "location_type", "accessibility_compliant",
    "sells_excluded_products", "requires_specific_regime", "is_ph",
)

# condición de la variante → campo declarado que la resuelve.
SELF_CHECK_FIELD = {
    "mezzanines_not_allowed": "has_mezzanine",
    "accessibility_compliance_required": "accessibility_compliant",
    "excluded_locations": "location_type",
    "excluded_products": "sells_excluded_products",
    "activity_specific_regulation_may_exclude": "requires_specific_regime",
}


def _check(condition: str, status: str, detail: str, **extra: Any) -> dict[str, Any]:
    return {"condition": condition, "status": status, "detail": detail, **extra}


def zoning_max_surface(compatibility: dict[str, Any] | None) -> tuple[float | None, int | None]:
    """Tope de superficie del Cuadro 3.3 para la parcela: (m², mixtura).

    Con varias mixturas vale la más favorable, igual que la compatibilidad. `None` si alguna
    mixtura no tiene tope o si no hay evaluación (sin dato no se inventa un límite).
    """
    evaluations = (compatibility or {}).get("evaluations") or []
    if not evaluations:
        return None, None
    caps: list[tuple[float, int | None]] = []
    for item in evaluations:
        cap = item.get("max_surface_m2")
        if cap is None:
            if item.get("status") == "not_compatible":
                continue  # mixtura donde el rubro no se admite: no aporta un tope
            return None, None  # hay una mixtura sin tope
        caps.append((float(cap), item.get("mixtura")))
    if not caps:
        return None, None
    return max(caps, key=lambda c: c[0])


def _declared_check(condition: str, value: Any) -> dict[str, Any] | None:
    """Resultado de una condición `self_check` a partir de lo declarado; None si no hay dato."""
    if value is None:
        return None
    if condition == "mezzanines_not_allowed":
        return _check(condition, "not_met" if value else "met",
                      "Declaraste que el local tiene entrepiso; esta vía no lo admite." if value
                      else "Declaraste que el local no tiene entrepiso.", origin="declared")
    if condition == "accessibility_compliance_required":
        return _check(condition, "met" if value else "not_met",
                      "Declaraste que el local cumple las condiciones de accesibilidad." if value
                      else "Declaraste que el local no cumple las condiciones de accesibilidad; esta vía las exige.",
                      origin="declared")
    if condition == "excluded_locations":
        if value == LOCATION_TYPE_NONE:
            return _check(condition, "met", "Declaraste que el local no está en una ubicación excluida.", origin="declared")
        if value in EXCLUDED_LOCATION_TYPES:
            label = str(value).replace("_", " ")
            return _check(condition, "not_met",
                          f"Declaraste que el local está en {label}; esta vía no admite esa ubicación.", origin="declared")
        return None
    if condition == "excluded_products":
        return _check(condition, "not_met" if value else "met",
                      "Declaraste que vas a vender productos excluidos de esta vía." if value
                      else "Declaraste que no vas a vender productos excluidos.", origin="declared")
    if condition == "activity_specific_regulation_may_exclude":
        return _check(condition, "not_met" if value else "met",
                      "Declaraste que la actividad tiene un régimen específico que la excluye de esta vía." if value
                      else "Declaraste que la actividad no tiene un régimen específico que la excluya.",
                      origin="declared")
    return None


def evaluate_variant(
    conditions: dict[str, Any] | None,
    *,
    surface_m2: float | None,
    catalogado: int | None,
    special_districts: list[dict[str, Any]] | None,
    premises: dict[str, Any] | None = None,
    zoning_max_surface_m2: float | None = None,
    zoning_mixtura: int | None = None,
) -> dict[str, Any]:
    conditions = conditions or {}
    premises = premises or {}
    checks: list[dict[str, Any]] = []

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
        # Máximo efectivo: el Cuadro 3.3 puede ser más estricto que la vía (p. ej. 1.5.3 en
        # mixtura 1: 100 m²). Solo se agrega cuando cambia el límite.
        if zoning_max_surface_m2 is not None and zoning_max_surface_m2 < limit:
            effective = float(zoning_max_surface_m2)
            where = f"la mixtura {zoning_mixtura} de la parcela" if zoning_mixtura else "la mixtura de la parcela"
            extra = {"limit_m2": effective, "variant_limit_m2": limit}
            if surface_m2 is None:
                checks.append(_check("surface_max_effective_m2", "unknown",
                                     f"En {where} el Cuadro de Usos 3.3 limita el rubro a {effective:g} m², menos que los "
                                     f"{limit:g} m² de la vía; no se informó la superficie.", **extra))
            elif surface_m2 > effective:
                checks.append(_check("surface_max_effective_m2", "not_met",
                                     f"La superficie declarada ({surface_m2:g} m²) supera los {effective:g} m² que admite "
                                     f"el Cuadro de Usos 3.3 en {where}.", **extra))
            else:
                checks.append(_check("surface_max_effective_m2", "met",
                                     f"La superficie declarada ({surface_m2:g} m²) está dentro de los {effective:g} m² del "
                                     f"Cuadro de Usos 3.3 en {where}.", **extra))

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
            field = SELF_CHECK_FIELD[key]
            declared = _declared_check(key, premises.get(field))
            checks.append(declared or _check(key, "self_check", detail, field=field))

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
    premises: dict[str, Any] | None = None,
    compatibility: dict[str, Any] | None = None,
) -> list[str]:
    """Agrega `eligibility` a cada variante y devuelve las advertencias resultantes."""
    catalogado = (urban_rule or {}).get("catalogado") if urban_rule else None
    special_districts = (urban_rule or {}).get("special_districts") or []
    zoning_cap, zoning_mixtura = zoning_max_surface(compatibility)
    warnings: list[str] = []
    for procedure in procedures:
        for variant in procedure.get("variantes") or []:
            if not variant.get("conditions"):
                continue
            result = evaluate_variant(
                variant.get("conditions"), surface_m2=surface_m2,
                catalogado=catalogado if urban_rule else None, special_districts=special_districts,
                premises=premises, zoning_max_surface_m2=zoning_cap, zoning_mixtura=zoning_mixtura,
            )
            variant["eligibility"] = result
            if result["status"] == "not_eligible":
                warnings.append("PROCEDURE_VARIANT_CONDITIONS_NOT_MET")
            elif any(c["condition"] == "surface_max_m2" and c["status"] == "unknown" for c in result["checks"]):
                warnings.append("SURFACE_REQUIRED_FOR_PROCEDURE_VARIANT")
    return list(dict.fromkeys(warnings))


def normalize_premises(raw: dict[str, Any] | None) -> dict[str, Any]:
    """Datos del local declarados, solo los campos y valores conocidos (el resto se descarta)."""
    result: dict[str, Any] = {}
    for key, value in (raw or {}).items():
        if key not in PREMISES_FIELDS or value is None:
            continue
        if key == "location_type":
            text = str(value).strip().lower()
            if text in EXCLUDED_LOCATION_TYPES or text == LOCATION_TYPE_NONE:
                result[key] = text
        elif isinstance(value, bool):
            result[key] = value
    return result
