"""Reglas deterministas del expediente con el caso real (Corrientes 2500, 1.5.3) y el kit de muestra."""

from __future__ import annotations

import copy
import json
from datetime import date
from pathlib import Path

import pytest

from app.services.case_flow import load_flow
from app.services.case_rules import RuleContext, cuit_valid, evaluate, names_match
from app.services.procedure_eligibility import annotate_procedures
from app.services.sample_kit import KIT_DIR

ROOT = Path(__file__).resolve().parents[1]
CASE = json.loads((ROOT / "docs/api/ejemplo-chat-3-caso-resuelto.json").read_text(encoding="utf-8"))["case"]
MANIFEST = json.loads((KIT_DIR / "manifest.json").read_text(encoding="utf-8"))
PERSONA = MANIFEST["persona"]
SMP = CASE["location"]["smp"]
TODAY = date(2026, 11, 25)

PREMISES_OK = {"has_mezzanine": False, "location_type": "ninguna", "accessibility_compliant": True,
               "sells_excluded_products": False, "requires_specific_regime": False}


def kit(item_id: str) -> dict:
    return next(i for i in MANIFEST["items"] if i["id"] == item_id)


def fields_for(item_id: str) -> dict:
    """Lo que leería la IA de un documento del kit (campos esperados del manifiesto)."""
    item = kit(item_id)
    expected = dict(item["expected_fields"])
    if item["slot"] == "dni":
        return expected
    if item["slot"] == "constancia":
        return {**expected, "actividades": ["Venta de café, bebidas y alimentos para llevar"]}
    if item["slot"] == "contrato":
        return {"locatario": f"{PERSONA['nombre']} {PERSONA['apellido']}", "domicilio": expected["domicilio"],
                "superficie_m2": expected["superficie_m2"], "fecha_fin": expected["fin"],
                "menciona_entrepiso": expected["menciona_entrepiso"]}
    return expected


def build(surface=40.0, premises=None, docs=("dni_ok", "constancia_ok", "contrato_ok"), contract_smp=SMP,
          declarations=True, confirmed=True, holder=None, slots_extra=None):
    flow = load_flow()
    case = copy.deepcopy(CASE)
    premises = PREMISES_OK if premises is None else premises
    annotate_procedures(case["procedures"]["items"], surface_m2=surface,
                        urban_rule={"catalogado": 0, "special_districts": []}, premises=premises,
                        compatibility=case["compatibility"])
    documents, metas = {}, {}
    for item_id in docs:
        slot = kit(item_id)["slot"]
        documents[slot] = fields_for(item_id)
        metas[slot] = {"confirmed_at": "2026-11-25T00:00:00Z" if confirmed else None}
        if slot == "contrato":
            metas[slot]["address_check"] = {"status": "same" if contract_smp == SMP else "different", "smp": contract_smp}
    accepted = {d.code: "x" for d in flow.declarations} if declarations else {}
    holder = holder or {"kind": "humana", "nombre": PERSONA["nombre"], "apellido": PERSONA["apellido"],
                        "dni": PERSONA["dni"], "cuit": PERSONA["cuit"].replace("-", "")}
    case_file = {"holder": holder, "documents": metas, "declarations": accepted, "stage_acks": {}}
    slots = {"surface_m2": surface, **premises, **(slots_extra or {})}
    return evaluate(RuleContext(flow=flow, case=case, slots=slots, case_file=case_file, documents=documents, today=TODAY))


def levels(result):
    return {o["rule_id"]: o["level"] for o in result["observations"]}


def test_correct_kit_is_ready_to_submit_and_every_observation_cites_its_source():
    result = build()
    assert result["ready_to_submit"], [o for o in result["observations"] if o["level"] != "ok"]
    assert result["blocking"] == 0 and not result["derived"]
    assert all(o["source"]["code"] and o["source"]["ref"] for o in result["observations"])
    # La actividad gastronómica se reconoce con la lista del equipo, y se dice que no es oficial.
    activity = next(o for o in result["observations"] if o["rule_id"] == "constancia_activity_gastronomic")
    assert activity["level"] == "ok" and "no oficial" in activity["reason"]


@pytest.mark.parametrize("item_id", [i["id"] for i in MANIFEST["items"] if i["expected_errors"]])
def test_each_kit_error_is_detected_by_its_rule(item_id):
    slot = kit(item_id)["slot"]
    base = {"dni": "dni_ok", "constancia": "constancia_ok", "contrato": "contrato_ok"}
    base[slot] = item_id
    contract_smp = "009-028-099" if item_id == "contrato_otra_direccion" else SMP
    result = build(docs=tuple(base.values()), contract_smp=contract_smp)
    found = levels(result)
    for rule_id in kit(item_id)["expected_errors"]:
        assert found[rule_id] in ("block", "review"), (rule_id, found[rule_id])
    assert not result["ready_to_submit"] or all(found[r] == "review" for r in kit(item_id)["expected_errors"])


def test_kit_errors_block_with_their_norm():
    vencido = build(docs=("dni_ok", "constancia_ok", "contrato_vencido"))
    obs = next(o for o in vencido["observations"] if o["rule_id"] == "contract_in_force")
    assert obs["level"] == "block" and "31/05/2026" in obs["reason"] and obs["source"]["code"] == "F-03"

    entrepiso = build(docs=("dni_ok", "constancia_ok", "contrato_entrepiso_240m2"))
    found = levels(entrepiso)
    assert found["contract_mezzanine_consistent"] == "block" and found["contract_surface_consistent"] == "block"
    mezz = next(o for o in entrepiso["observations"] if o["rule_id"] == "contract_mezzanine_consistent")
    assert "art. 23 a)" in mezz["source"]["ref"] and "declaraste que el local no tiene entrepiso" in mezz["reason"]

    cuit = build(docs=("dni_ok", "constancia_cuit_distinto", "contrato_ok"))
    assert levels(cuit)["constancia_cuit_matches_holder"] == "block"


def test_surface_over_200_derives_to_another_procedure():
    result = build(surface=250)
    assert levels(result)["express_surface"] == "block" and result["derived"]


def test_declared_mezzanine_and_missing_premises():
    assert levels(build(premises={**PREMISES_OK, "has_mezzanine": True}))["express_mezzanine"] == "block"
    pending = build(premises={})
    assert levels(pending)["express_mezzanine"] == "missing" and not pending["ready_to_submit"]
    # Faltar un dato nunca es "no permitido".
    assert not pending["derived"]


def test_unconfirmed_documents_and_declarations_prevent_submitting():
    result = build(confirmed=False)
    assert not result["ready_to_submit"] and set(result["unconfirmed_documents"]) == {"dni", "constancia", "contrato"}
    assert result["steps"]["A1"]["status"] == "to_confirm"
    no_ddjj = build(declarations=False)
    assert levels(no_ddjj)["declarations_accepted"] == "missing"


def test_ph_requires_regulation_and_it_is_always_review():
    without = build(slots_extra={"is_ph": True})
    assert levels(without)["ph_regulation_present"] == "missing"


def test_legal_person_is_derived():
    result = build(holder={"kind": "juridica"})
    assert levels(result)["holder_kind_supported"] == "block" and result["derived"]


def test_helpers():
    assert cuit_valid(PERSONA["cuit"]) and not cuit_valid("27111111110")
    assert names_match("EJEMPLO MUESTRA, MARÍA", "María Ejemplo Muestra")
    assert not names_match("Juan Pérez", "María Ejemplo Muestra")
