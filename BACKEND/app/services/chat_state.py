"""Estado determinista de una conversación del chat.

A partir de los datos acumulados (slots) y de la última respuesta de `/territory` calcula qué
se sabe, qué falta y qué opciones son válidas. Es la única fuente que usa la IA para decidir
qué preguntar: la IA redacta, pero no decide qué datos son válidos ni el resultado del caso.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.rag.prompting import build_case_context

COLLECTING = "collecting"
CASE_READY = "case_ready"

# Faltantes posibles (contrato `missing` de /chat).
MISSING_ADDRESS = "address"
MISSING_ACTIVITY = "activity"
MISSING_ACTIVITY_CHOICE = "activity_choice"
MISSING_SURFACE = "surface_m2"

MISSING_DESCRIPTIONS = {
    MISSING_ADDRESS: "Dirección del local en CABA (calle y altura).",
    MISSING_ACTIVITY: "Actividad o rubro del comercio.",
    MISSING_ACTIVITY_CHOICE: "Elegir entre los rubros posibles (ver opciones): lo que dijo la persona corresponde a más de uno.",
    MISSING_SURFACE: "Superficie del local en m²: decide si corresponde la vía de trámite indicada (ver condiciones).",
}


def empty_slots() -> dict[str, Any]:
    return {
        "address": None,          # dirección tal como la escribió la persona (validada por USIG al evaluar)
        "address_error": None,    # dirección que USIG no encontró
        "activity_code": None,    # rubro elegido o resuelto sin ambigüedad (código del catálogo)
        "activity_text": None,    # mención del rubro sin resolver todavía (alias o texto)
        "surface_m2": None,
        "street_width_m": None,
        "frontage_m": None,
    }


@dataclass
class ChatOption:
    option_id: str          # = código del rubro
    code: str
    name: str
    procedure: str | None = None   # vía de trámite del rubro (Anexo II), si se conoce

    def as_dict(self) -> dict[str, Any]:
        return {"option_id": self.option_id, "code": self.code, "name": self.name, "procedure": self.procedure}


@dataclass
class ChatState:
    state: str
    missing: list[str] = field(default_factory=list)
    options: list[ChatOption] = field(default_factory=list)
    address_not_found: bool = False
    case_context: dict[str, Any] | None = None

    @property
    def option_ids(self) -> set[str]:
        return {o.option_id for o in self.options}


def activity_candidates(case: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Candidatos de rubro pendientes de elección en la respuesta de /territory."""
    activity = (case or {}).get("activity") or {}
    if activity.get("status") in ("ambiguous", "not_found"):
        return [c for c in activity.get("candidates") or [] if c.get("code")]
    return []


def resolved_activity(case: dict[str, Any] | None) -> dict[str, Any] | None:
    activity = (case or {}).get("activity") or {}
    return activity if activity.get("code") and activity.get("status") not in ("ambiguous", "not_found") else None


def surface_decides_procedure(case: dict[str, Any] | None) -> bool:
    """True si alguna vía del trámite tiene tope de superficie y no se informó la superficie."""
    for procedure in ((case or {}).get("procedures") or {}).get("items") or []:
        for variant in procedure.get("variantes") or []:
            for check in (variant.get("eligibility") or {}).get("checks") or []:
                if check.get("condition") == "surface_max_m2" and check.get("status") == "unknown":
                    return True
    warnings = (case or {}).get("warnings") or []
    return "SURFACE_REQUIRED_FOR_PROCEDURE_VARIANT" in warnings


def compute_state(
    slots: dict[str, Any],
    case: dict[str, Any] | None,
    options: list[ChatOption] | None = None,
) -> ChatState:
    """Estado de la conversación. `options` trae los candidatos ya enriquecidos con su vía."""
    missing: list[str] = []
    address_ok = bool(slots.get("address")) and not slots.get("address_error")
    if not address_ok:
        missing.append(MISSING_ADDRESS)

    activity = resolved_activity(case)
    candidates = activity_candidates(case)
    if activity is None:
        if candidates:
            missing.append(MISSING_ACTIVITY_CHOICE)
        elif not slots.get("activity_code"):
            missing.append(MISSING_ACTIVITY)
    else:
        options = []

    located = bool((case or {}).get("location"))
    ready = activity is not None and located and address_ok
    if ready and slots.get("surface_m2") is None and surface_decides_procedure(case):
        missing.append(MISSING_SURFACE)

    return ChatState(
        state=CASE_READY if ready else COLLECTING,
        missing=missing,
        options=list(options or []) if MISSING_ACTIVITY_CHOICE in missing or MISSING_ACTIVITY in missing else [],
        address_not_found=bool(slots.get("address_error")),
        case_context=build_case_context(case) if case else None,
    )
