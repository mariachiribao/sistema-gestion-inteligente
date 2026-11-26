"""Requisitos y documentación del caso agrupados para el panel (contrato 1.3)."""

import copy
import json
from pathlib import Path

from app.services.case_requirements import build_case_requirements
from app.services.procedure_eligibility import annotate_procedures

# Respuesta real de /territory en producción (Corrientes 2500, 1.5.3), del ejemplo del chat.
CASE = json.loads(
    (Path(__file__).resolve().parents[1] / "docs/api/ejemplo-chat-3-caso-resuelto.json").read_text(encoding="utf-8")
)["case"]


def _case(surface_m2=40, premises=None, cost=None):
    case = copy.deepcopy(CASE)
    variant = case["procedures"]["items"][0]["variantes"][0]
    if cost:
        variant["cost"] = cost
    annotate_procedures(case["procedures"]["items"], surface_m2=surface_m2,
                        urban_rule={"catalogado": 0, "special_districts": []}, premises=premises,
                        compatibility=case["compatibility"])
    return case


def by_code(items):
    return {i["code"]: i for i in items}


def test_groups_required_conditional_and_self_check():
    result = build_case_requirements(_case())
    required, self_check = by_code(result["required"]), by_code(result["self_check"])
    assert required["SUPERFICIE_MAX_200"]["status"] == "met"
    assert required["EDIFICIO_NO_CATALOGADO"]["status"] == "met"
    assert "SIN_ENTREPISO" in self_check and self_check["SIN_ENTREPISO"]["unlocked_by"] == "has_mezzanine"
    # El CAA es condicional en la base: nunca se muestra como obligatorio.
    assert by_code(result["conditional"])["CAA"]["status"] == "conditional"
    assert {"field": "has_mezzanine", "unlocks": ["SIN_ENTREPISO"]} in result["pending"]
    assert result["cost"] is None  # sin dato de costo cargado no se inventa


def test_missing_surface_is_pending_and_declared_premises_resolve_items():
    pending = build_case_requirements(_case(surface_m2=None))
    assert by_code(pending["required"])["SUPERFICIE_MAX_200"]["status"] == "missing_data"
    assert any(p["field"] == "surface_m2" for p in pending["pending"])

    declared = build_case_requirements(_case(premises={"has_mezzanine": True}))
    item = by_code(declared["required"])["SIN_ENTREPISO"]
    assert item["status"] == "not_met" and item["origin"] == "declared"


def test_cost_comes_from_variant_with_source():
    cost = {"kind": "free", "label": "Gratuito", "basis": "Según la Ley Tarifaria vigente.", "source_version_id": 7}
    assert build_case_requirements(_case(cost=cost))["cost"] == cost


def test_no_procedures_returns_none():
    assert build_case_requirements({"procedures": {"items": []}}) is None
