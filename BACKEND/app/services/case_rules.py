"""Reglas deterministas del expediente simulado: deciden; la IA solo lee y explica.

Cada regla (id declarado en el flujo, con su fuente) devuelve un resultado:
  ok       se cumple
  review   a revisar por la persona (no bloquea, pero hay que mirarlo)
  block    impide presentar (la vía no aplica o hay una inconsistencia que corregir)
  missing  falta un dato o un documento para evaluarla
Las reglas no aplicables al caso no devuelven nada.

Los datos que comparan salen de: lo declarado (formulario/chat), lo leído por la IA y confirmado
o corregido por la persona, y el diagnóstico territorial vigente (parcela, compatibilidad, vía).
La dirección de un documento se compara por SMP (geocodificación USIG), no por texto.
La IA verifica legibilidad y consistencia, no autenticidad.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from dataclasses import field as dc_field
from datetime import date
from typing import Any, Callable

from app.services.case_flow import Flow

OK, REVIEW, BLOCK, MISSING = "ok", "review", "block", "missing"
_LEVEL_RANK = {OK: 0, REVIEW: 1, MISSING: 2, BLOCK: 3}

# Lista del EQUIPO (no oficial) para reconocer una actividad gastronómica en la constancia. No hay
# una tabla oficial de códigos integrada: sin coincidencia, la regla queda "a revisar".
GASTRONOMIC_KEYWORDS = (
    "cafe", "cafeteria", "bebida", "comida", "aliment", "gastronom", "restaurant", "bar ", "panader",
    "confiter", "heladeri", "rotiseri", "sandwich", "vianda", "expendio", "para llevar",
)


@dataclass
class RuleContext:
    flow: Flow
    case: dict[str, Any]
    slots: dict[str, Any]
    case_file: dict[str, Any]
    documents: dict[str, dict[str, Any]]  # slot → campos efectivos (lo leído + correcciones)
    today: date

    @property
    def holder(self) -> dict[str, Any]:
        return self.case_file.get("holder") or {}

    def doc_meta(self, slot: str) -> dict[str, Any]:
        return (self.case_file.get("documents") or {}).get(slot) or {}


@dataclass
class Observation:
    rule_id: str
    level: str
    reason: str
    action: str | None = None
    field: str | None = None
    document: str | None = None
    origin: str = "rule"
    extra: dict[str, Any] = dc_field(default_factory=dict)


# --------------------------------------------------------------------------- normalización
def norm_text(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or "").lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", text).split())


def name_tokens(value: Any) -> set[str]:
    return {t for t in norm_text(value).split() if len(t) > 1}


def names_match(a: Any, b: Any) -> bool:
    ta, tb = name_tokens(a), name_tokens(b)
    return bool(ta and tb) and (ta <= tb or tb <= ta)


def digits(value: Any) -> str:
    return re.sub(r"\D", "", str(value or ""))


def cuit_valid(value: Any) -> bool:
    cuit = digits(value)
    if len(cuit) != 11:
        return False
    weights = [5, 4, 3, 2, 7, 6, 5, 4, 3, 2]
    total = sum(int(d) * w for d, w in zip(cuit[:10], weights, strict=True))
    check = 11 - (total % 11)
    check = 0 if check == 11 else 9 if check == 10 else check
    return check == int(cuit[10])


def parse_date(value: Any) -> date | None:
    text = str(value or "").strip()
    match = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", text) or None
    if match:
        y, m, d = map(int, match.groups())
    else:
        match = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", text)
        if not match:
            return None
        d, m, y = map(int, match.groups())
    try:
        return date(y, m, d)
    except ValueError:
        return None


def holder_full_name(holder: dict[str, Any]) -> str:
    return f"{holder.get('nombre') or ''} {holder.get('apellido') or ''}".strip()


def selected_variant(case: dict[str, Any], code: str) -> dict[str, Any] | None:
    for item in ((case.get("procedures") or {}).get("items")) or []:
        for variant in item.get("variantes") or []:
            if variant.get("code") == code:
                return variant
    return None


def eligibility_checks(ctx: RuleContext) -> dict[str, dict[str, Any]]:
    variant = selected_variant(ctx.case, ctx.flow.procedure_type_code) or {}
    return {c["condition"]: c for c in ((variant.get("eligibility") or {}).get("checks") or [])}


# --------------------------------------------------------------------------- reglas
RuleFn = Callable[[RuleContext], "Observation | None"]
RULES: dict[str, RuleFn] = {}


def rule(rule_id: str) -> Callable[[RuleFn], RuleFn]:
    def register(fn: RuleFn) -> RuleFn:
        RULES[rule_id] = fn
        return fn
    return register


def _missing_doc(rule_id: str, slot: str, title: str) -> Observation:
    return Observation(rule_id, MISSING, f"Falta cargar: {title}.", "Cargá el documento del kit de muestra.", document=slot)


@rule("holder_kind_supported")
def _holder_kind(ctx: RuleContext) -> Observation | None:
    kind = ctx.holder.get("kind")
    if kind == "humana":
        return Observation("holder_kind_supported", OK, "Titular persona humana: el caso que cubre la simulación.", field="holder.kind")
    if kind == "juridica":
        return Observation("holder_kind_supported", BLOCK,
                           "La simulación cubre persona humana. Una sociedad necesita vincular miBA y apoderarse en TAD.",
                           "Seguí el trámite real (ver derivación).", field="holder.kind")
    return Observation("holder_kind_supported", MISSING, "Indicá si el titular es persona humana o jurídica.", field="holder.kind")


@rule("holder_complete")
def _holder_complete(ctx: RuleContext) -> Observation | None:
    h = ctx.holder
    faltan = [n for n in ("nombre", "apellido", "dni", "cuit") if not h.get(n)]
    if faltan:
        return Observation("holder_complete", MISSING, f"Faltan datos del titular: {', '.join(faltan)}.",
                           "Completalos en el paso Identidad.", field="holder")
    if len(digits(h.get("dni"))) not in (7, 8):
        return Observation("holder_complete", BLOCK, "El DNI declarado no tiene 7 u 8 dígitos.", "Revisalo.", field="holder.dni")
    if not cuit_valid(h.get("cuit")):
        return Observation("holder_complete", BLOCK, "El CUIT declarado no es válido (dígito verificador).",
                           "Revisalo.", field="holder.cuit")
    return Observation("holder_complete", OK, "Datos del titular completos.", field="holder")


@rule("dni_name_matches_holder")
def _dni_name(ctx: RuleContext) -> Observation | None:
    doc = ctx.documents.get("dni")
    if doc is None:
        return _missing_doc("dni_name_matches_holder", "dni", "DNI")
    leido = f"{doc.get('nombre') or ''} {doc.get('apellido') or ''}".strip()
    if not leido or not holder_full_name(ctx.holder):
        return Observation("dni_name_matches_holder", MISSING, "No hay nombre para comparar.", document="dni")
    if names_match(leido, holder_full_name(ctx.holder)):
        return Observation("dni_name_matches_holder", OK, "El nombre del DNI coincide con el del titular.", document="dni")
    return Observation("dni_name_matches_holder", REVIEW,
                       "El nombre del DNI no coincide con el titular declarado.",
                       "Revisá el nombre declarado o corregí lo que leyó la IA si se equivocó.", document="dni")


@rule("dni_number_matches_holder")
def _dni_number(ctx: RuleContext) -> Observation | None:
    doc = ctx.documents.get("dni")
    if doc is None:
        return _missing_doc("dni_number_matches_holder", "dni", "DNI")
    leido, declarado = digits(doc.get("numero")), digits(ctx.holder.get("dni"))
    if not leido or not declarado:
        return Observation("dni_number_matches_holder", MISSING, "No hay número de DNI para comparar.", document="dni")
    if leido.zfill(8) == declarado.zfill(8):
        return Observation("dni_number_matches_holder", OK, "El número del DNI coincide con el declarado.", document="dni")
    return Observation("dni_number_matches_holder", BLOCK, "El número del DNI no coincide con el declarado.",
                       "Corregí el DNI declarado o cargá el documento correcto.", document="dni")


def _constancia(ctx: RuleContext, rule_id: str) -> tuple[dict[str, Any] | None, Observation | None]:
    doc = ctx.documents.get("constancia")
    if doc is None:
        return None, _missing_doc(rule_id, "constancia", "constancia de inscripción")
    return doc, None


@rule("cuit_check_digit")
def _cuit_digit(ctx: RuleContext) -> Observation | None:
    doc, missing = _constancia(ctx, "cuit_check_digit")
    if missing:
        return missing
    if not digits(doc.get("cuit")):
        return Observation("cuit_check_digit", MISSING, "La constancia no tiene un CUIT legible.", document="constancia")
    if cuit_valid(doc.get("cuit")):
        return Observation("cuit_check_digit", OK, "El CUIT de la constancia es válido.", document="constancia")
    return Observation("cuit_check_digit", BLOCK, "El CUIT de la constancia no es válido (dígito verificador).",
                       "Revisá lo que leyó la IA o cargá otra constancia.", document="constancia")


@rule("constancia_cuit_matches_holder")
def _cuit_match(ctx: RuleContext) -> Observation | None:
    doc, missing = _constancia(ctx, "constancia_cuit_matches_holder")
    if missing:
        return missing
    leido, declarado = digits(doc.get("cuit")), digits(ctx.holder.get("cuit"))
    if not leido or not declarado:
        return Observation("constancia_cuit_matches_holder", MISSING, "No hay CUIT para comparar.", document="constancia")
    if leido == declarado:
        return Observation("constancia_cuit_matches_holder", OK, "El CUIT de la constancia es el del titular.", document="constancia")
    return Observation("constancia_cuit_matches_holder", BLOCK, "El CUIT de la constancia no coincide con el del titular.",
                       "Cargá la constancia del titular o corregí el CUIT declarado.", document="constancia")


@rule("cuit_contains_dni")
def _cuit_dni(ctx: RuleContext) -> Observation | None:
    doc = ctx.documents.get("constancia")
    cuit = digits((doc or {}).get("cuit")) or digits(ctx.holder.get("cuit"))
    dni = digits(ctx.holder.get("dni"))
    if len(cuit) != 11 or not dni:
        return None
    if cuit[2:10] == dni.zfill(8):
        return Observation("cuit_contains_dni", OK, "El CUIT contiene el DNI del titular.", document="constancia" if doc else None)
    return Observation("cuit_contains_dni", REVIEW, "El CUIT no contiene el DNI del titular (en una persona humana suele contenerlo).",
                       "Verificá que sean del mismo titular.", document="constancia" if doc else None)


@rule("constancia_name_matches_holder")
def _constancia_name(ctx: RuleContext) -> Observation | None:
    doc, missing = _constancia(ctx, "constancia_name_matches_holder")
    if missing:
        return missing
    if names_match(doc.get("nombre"), holder_full_name(ctx.holder)):
        return Observation("constancia_name_matches_holder", OK, "El nombre de la constancia es el del titular.", document="constancia")
    return Observation("constancia_name_matches_holder", REVIEW, "El nombre de la constancia no coincide con el titular.",
                       "Revisá que la constancia sea del titular.", document="constancia")


@rule("constancia_activity_gastronomic")
def _activity(ctx: RuleContext) -> Observation | None:
    doc, missing = _constancia(ctx, "constancia_activity_gastronomic")
    if missing:
        return missing
    texto = f" {norm_text(' '.join(doc.get('actividades') or []))} "
    if any(k in texto for k in GASTRONOMIC_KEYWORDS):
        return Observation("constancia_activity_gastronomic", OK,
                           "La actividad declarada parece gastronómica (lista del equipo, no oficial).",
                           "Verificá en ARCA que el código de actividad sea el correcto.", document="constancia")
    return Observation("constancia_activity_gastronomic", REVIEW,
                       "No se puede verificar de forma automática que la actividad sea gastronómica (no hay tabla oficial de códigos integrada).",
                       "Revisá la actividad en tu constancia de ARCA.", document="constancia")


def _contrato(ctx: RuleContext, rule_id: str) -> tuple[dict[str, Any] | None, Observation | None]:
    doc = ctx.documents.get("contrato")
    if doc is None:
        return None, _missing_doc(rule_id, "contrato", "contrato de locación o escritura")
    return doc, None


@rule("contract_tenant_is_holder")
def _tenant(ctx: RuleContext) -> Observation | None:
    doc, missing = _contrato(ctx, "contract_tenant_is_holder")
    if missing:
        return missing
    if names_match(doc.get("locatario"), holder_full_name(ctx.holder)):
        return Observation("contract_tenant_is_holder", OK, "El locatario es el titular.", document="contrato")
    return Observation("contract_tenant_is_holder", BLOCK, "El locatario del contrato no es el titular.",
                       "El derecho de ocupación tiene que estar a nombre del titular.", document="contrato")


@rule("contract_address_same_parcel")
def _address(ctx: RuleContext) -> Observation | None:
    doc, missing = _contrato(ctx, "contract_address_same_parcel")
    if missing:
        return missing
    check = ctx.doc_meta("contrato").get("address_check") or {}
    case_smp = ((ctx.case.get("location") or {}).get("smp"))
    status = check.get("status")
    if status == "same" and check.get("smp") == case_smp:
        return Observation("contract_address_same_parcel", OK,
                           f"La dirección del contrato corresponde a la misma parcela (SMP {case_smp}).", document="contrato")
    if status in ("same", "different") and check.get("smp"):
        return Observation("contract_address_same_parcel", BLOCK,
                           f"La dirección del contrato ({check.get('normalized') or doc.get('domicilio')}) es otra parcela "
                           f"(SMP {check.get('smp')}), no la del local consultado (SMP {case_smp}).",
                           "Cargá el contrato del local consultado o revisá la dirección del caso.", document="contrato")
    return Observation("contract_address_same_parcel", REVIEW,
                       "No pudimos ubicar la dirección del contrato para compararla con la del local.",
                       "Corregí la dirección leída (calle y altura) o revisala a mano.", document="contrato")


@rule("contract_in_force")
def _in_force(ctx: RuleContext) -> Observation | None:
    doc, missing = _contrato(ctx, "contract_in_force")
    if missing:
        return missing
    fin = parse_date(doc.get("fecha_fin"))
    if fin is None:
        return Observation("contract_in_force", REVIEW, "El contrato no tiene una fecha de fin legible.",
                           "Indicá la fecha de fin o revisala.", document="contrato")
    if fin < ctx.today:
        return Observation("contract_in_force", BLOCK, f"El contrato venció el {fin.strftime('%d/%m/%Y')}.",
                           "Necesitás un derecho de ocupación vigente: renová el contrato.", document="contrato")
    return Observation("contract_in_force", OK, f"El contrato está vigente hasta el {fin.strftime('%d/%m/%Y')}.", document="contrato")


def effective_max_surface(ctx: RuleContext) -> float:
    checks = eligibility_checks(ctx)
    effective = (checks.get("surface_max_effective_m2") or {}).get("limit_m2")
    if effective:
        return float(effective)
    conditions = (selected_variant(ctx.case, ctx.flow.procedure_type_code) or {}).get("conditions") or {}
    return float(conditions.get("surface_max_m2") or 200)


@rule("contract_surface_consistent")
def _surface(ctx: RuleContext) -> Observation | None:
    doc, missing = _contrato(ctx, "contract_surface_consistent")
    if missing:
        return missing
    surface = doc.get("superficie_m2")
    if surface is None:
        return Observation("contract_surface_consistent", REVIEW, "El contrato no indica la superficie.",
                           "Verificá la superficie con un plano o medición.", document="contrato")
    surface = float(surface)
    maximo = effective_max_surface(ctx)
    if surface > maximo:
        return Observation("contract_surface_consistent", BLOCK,
                           f"El contrato indica {surface:g} m², más que el máximo de {maximo:g} m² de la vía exprés.",
                           "Con esa superficie corresponde otra vía de trámite.", document="contrato")
    declared = ctx.slots.get("surface_m2")
    if declared is None:
        return Observation("contract_surface_consistent", REVIEW, f"El contrato indica {surface:g} m²; no declaraste la superficie.",
                           "Declará la superficie del local.", document="contrato")
    declared = float(declared)
    if abs(surface - declared) > max(1.0, declared * 0.05):
        return Observation("contract_surface_consistent", REVIEW,
                           f"El contrato indica {surface:g} m² y declaraste {declared:g} m².",
                           "Corregí la superficie declarada o verificá la del contrato.", document="contrato")
    return Observation("contract_surface_consistent", OK, f"La superficie del contrato ({surface:g} m²) coincide con la declarada.",
                       document="contrato")


@rule("contract_mezzanine_consistent")
def _mezz(ctx: RuleContext) -> Observation | None:
    doc, missing = _contrato(ctx, "contract_mezzanine_consistent")
    if missing:
        return missing
    if doc.get("menciona_entrepiso") is True:
        contradice = ctx.slots.get("has_mezzanine") is False
        return Observation("contract_mezzanine_consistent", BLOCK,
                           "El contrato describe un entrepiso; la vía exprés no admite locales con entrepiso."
                           + (" Además, declaraste que el local no tiene entrepiso." if contradice else ""),
                           "Revisá el local: con entrepiso corresponde otra vía de trámite.", document="contrato")
    return Observation("contract_mezzanine_consistent", OK, "El contrato no menciona un entrepiso.", document="contrato")


@rule("ph_regulation_present")
def _ph_present(ctx: RuleContext) -> Observation | None:
    if ctx.slots.get("is_ph") is not True:
        return None
    if "reglamento" in ctx.documents:
        return Observation("ph_regulation_present", OK, "Cargaste el reglamento de copropiedad.", document="reglamento")
    return _missing_doc("ph_regulation_present", "reglamento", "reglamento de copropiedad (el inmueble es PH)")


@rule("ph_regulation_review")
def _ph_review(ctx: RuleContext) -> Observation | None:
    doc = ctx.documents.get("reglamento")
    if ctx.slots.get("is_ph") is not True or doc is None:
        return None
    prohibe = doc.get("prohibe_actividad")
    reason = {
        "si": "Según lo que leyó la IA, el reglamento prohibiría el uso comercial o gastronómico.",
        "no": "Según lo que leyó la IA, el reglamento no prohíbe la actividad.",
    }.get(prohibe, "La IA no encontró una cláusula sobre el uso comercial.")
    return Observation("ph_regulation_review", REVIEW, reason,
                       "Leé el reglamento: la declaración jurada de que no prohíbe la actividad es tuya.", document="reglamento",
                       extra={"cita": doc.get("cita")})


@rule("use_compatible")
def _use(ctx: RuleContext) -> Observation | None:
    status = ((ctx.case.get("compatibility") or {}).get("status"))
    reasons = {
        "compatible": (OK, "El uso está permitido en la parcela (Cuadro de Usos 3.3). No es una aprobación."),
        "conditional": (REVIEW, "El uso está permitido con condiciones en la parcela."),
        "council_review": (REVIEW, "El uso requiere evaluación del Consejo en esta parcela."),
        "insufficient_data": (REVIEW, "No hay datos suficientes para evaluar el uso (no significa que esté prohibido)."),
        "not_compatible": (BLOCK, "Con los datos informados, el uso no está permitido en la parcela."),
    }
    if status not in reasons:
        return Observation("use_compatible", MISSING, "El uso en la parcela todavía no está evaluado.")
    level, reason = reasons[status]
    return Observation("use_compatible", level, reason, origin="system")


def _from_check(rule_id: str, conditions: tuple[str, ...], field_name: str | None) -> RuleFn:
    def evaluate(ctx: RuleContext) -> Observation | None:
        checks = eligibility_checks(ctx)
        found = [checks[c] for c in conditions if c in checks]
        if not found:
            return None
        worst = max(found, key=lambda c: {"met": 0, "needs_review": 1, "self_check": 2, "unknown": 2, "not_met": 3}.get(c["status"], 2))
        status = worst["status"]
        origin = "declared" if worst.get("origin") == "declared" else "system"
        if status == "met":
            return Observation(rule_id, OK, worst["detail"], field=field_name, origin=origin)
        if status == "not_met":
            return Observation(rule_id, BLOCK, worst["detail"], "Con este dato corresponde otra vía de trámite.", field=field_name, origin=origin)
        if status == "needs_review":
            return Observation(rule_id, REVIEW, worst["detail"], "Revisalo en la normativa específica o consultá a la AGC.", field=field_name, origin=origin)
        return Observation(rule_id, MISSING, worst["detail"], "Declaralo en el paso Datos del local.", field=field_name, origin=origin)
    return evaluate


for _rid, _conds, _field in (
    ("express_surface", ("surface_max_m2", "surface_max_effective_m2"), "surface_m2"),
    ("express_mezzanine", ("mezzanines_not_allowed",), "has_mezzanine"),
    ("express_location", ("excluded_locations",), "location_type"),
    ("express_accessibility", ("accessibility_compliance_required",), "accessibility_compliant"),
    ("express_products", ("excluded_products",), "sells_excluded_products"),
    ("express_regime", ("activity_specific_regulation_may_exclude",), "requires_specific_regime"),
    ("express_catalogued", ("catalogued_building_not_allowed",), None),
    ("express_special_area", ("special_or_protected_area_not_allowed",), None),
):
    RULES[_rid] = _from_check(_rid, _conds, _field)


@rule("location_resolved")
def _location(ctx: RuleContext) -> Observation | None:
    loc = ctx.case.get("location") or {}
    if loc.get("smp"):
        return Observation("location_resolved", OK, f"{loc.get('address_normalized')} · SMP {loc['smp']}.", origin="system")
    return Observation("location_resolved", MISSING, "La ubicación no está identificada.", "Indicá la dirección en el chat.")


@rule("activity_is_1_5_3")
def _activity_code(ctx: RuleContext) -> Observation | None:
    code = (ctx.case.get("activity") or {}).get("code")
    if code == ctx.flow.activity_code:
        return Observation("activity_is_1_5_3", OK, "Rubro 1.5.3 \"Alimentación en general para llevar\".", origin="system")
    if not code:
        return Observation("activity_is_1_5_3", MISSING, "El rubro todavía no está elegido.")
    return Observation("activity_is_1_5_3", BLOCK, f"El rubro del caso es {code}: la vía exprés simulada es solo para 1.5.3 (para llevar).",
                       "Con consumo en el local corresponde la vía con plano.", origin="system")


def required_declarations(ctx: RuleContext) -> list[str]:
    return [d.code for d in ctx.flow.declarations if not d.required_when or ctx.slots.get(d.required_when) is True]


@rule("declarations_accepted")
def _declarations(ctx: RuleContext) -> Observation | None:
    accepted = ctx.case_file.get("declarations") or {}
    pending = [c for c in required_declarations(ctx) if not accepted.get(c)]
    if pending:
        return Observation("declarations_accepted", MISSING, f"Faltan {len(pending)} declaración(es) jurada(s) por aceptar.",
                           "Leelas y aceptalas en el paso Rubro y declaraciones.")
    return Observation("declarations_accepted", OK, "Aceptaste todas las declaraciones juradas.")


# --------------------------------------------------------------------------- evaluación
def evaluate(ctx: RuleContext) -> dict[str, Any]:
    """Resultado por regla, por paso y global. Puro: no accede a la base ni a la red."""
    by_rule: dict[str, dict[str, Any]] = {}
    for definition in ctx.flow.rules:
        fn = RULES[definition.id]
        obs = fn(ctx)
        if obs is None:
            continue
        # `level_on_fail` del flujo es el nivel máximo que puede dar la regla (lo verifica un test).
        level = obs.level
        source_info = ctx.flow.sources.get(definition.source.code)
        by_rule[definition.id] = {
            "rule_id": definition.id, "level": level, "reason": obs.reason, "action": obs.action,
            "field": obs.field, "document": obs.document, "origin": obs.origin, **obs.extra,
            "source": {"code": definition.source.code, "ref": definition.source.ref,
                       "title": source_info.title if source_info else None},
        }

    steps: dict[str, dict[str, Any]] = {}
    acks = ctx.case_file.get("stage_acks") or {}
    for step in ctx.flow.steps:
        results = [by_rule[r] for r in step.rules if r in by_rule]
        docs_pending = [
            slot for slot in step.documents
            if slot in ctx.documents and not ctx.doc_meta(slot).get("confirmed_at")
        ]
        if step.mode == "informative":
            status = "info"
        elif step.mode == "checklist":
            status = "done" if acks.get(step.id) else "pending"
        elif not results:
            status = "ok"
        else:
            worst = max((r["level"] for r in results), key=_LEVEL_RANK.__getitem__)
            status = {OK: "ok", REVIEW: "review", MISSING: "pending", BLOCK: "block"}[worst]
        if docs_pending and status in ("ok", "review"):
            status = "to_confirm"
        steps[step.id] = {"status": status, "rules": [r["rule_id"] for r in results], "documents_to_confirm": docs_pending}

    observations = sorted(by_rule.values(), key=lambda r: -_LEVEL_RANK[r["level"]])
    blocking = [o for o in observations if o["level"] == BLOCK]
    missing = [o for o in observations if o["level"] == MISSING]
    unconfirmed = [s for s, meta in (ctx.case_file.get("documents") or {}).items() if not meta.get("confirmed_at")]
    derived = any(o["rule_id"] in ("activity_is_1_5_3", "holder_kind_supported") and o["level"] == BLOCK for o in observations) or any(
        o["rule_id"].startswith("express_") and o["level"] == BLOCK for o in observations
    ) or any(o["rule_id"] == "use_compatible" and o["level"] == BLOCK for o in observations)
    return {
        "observations": observations,
        "steps": steps,
        "ready_to_submit": not blocking and not missing and not unconfirmed,
        "blocking": len(blocking),
        "missing": len(missing),
        "review": sum(1 for o in observations if o["level"] == REVIEW),
        "unconfirmed_documents": unconfirmed,
        "derived": derived,
    }
