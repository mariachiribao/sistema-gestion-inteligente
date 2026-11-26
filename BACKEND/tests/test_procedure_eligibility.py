"""Condiciones de las variantes de trámite (exprés ≤ 200 m², edificio no catalogado, etc.)."""

from app.rag.prompting import build_case_context
from app.services.procedure_eligibility import annotate_procedures, evaluate_variant

EXPRES = {
    "surface_max_m2": 200,
    "catalogued_building_not_allowed": True,
    "special_or_protected_area_not_allowed": True,
    "mezzanines_not_allowed": True,
}


def statuses(result):
    return {c["condition"]: c["status"] for c in result["checks"]}


def test_surface_over_limit_is_not_eligible():
    result = evaluate_variant(EXPRES, surface_m2=250, catalogado=0, special_districts=[])
    assert result["status"] == "not_eligible" and statuses(result)["surface_max_m2"] == "not_met"


def test_known_conditions_met_leave_only_self_checks():
    result = evaluate_variant(EXPRES, surface_m2=40, catalogado=0, special_districts=[])
    assert result["status"] == "no_blocking_condition_found"
    assert statuses(result) == {
        "surface_max_m2": "met", "catalogued_building_not_allowed": "met",
        "special_or_protected_area_not_allowed": "met", "mezzanines_not_allowed": "self_check",
    }


def test_missing_surface_catalogued_building_and_special_district():
    assert evaluate_variant(EXPRES, surface_m2=None, catalogado=0, special_districts=[])["status"] == "needs_review"
    assert evaluate_variant(EXPRES, surface_m2=40, catalogado=2, special_districts=[])["status"] == "not_eligible"
    district = evaluate_variant(EXPRES, surface_m2=40, catalogado=0, special_districts=[{"special_code": "APH1"}])
    assert district["status"] == "needs_review" and "APH1" in district["checks"][2]["detail"]


def test_annotate_procedures_warnings_and_assistant_context():
    procedures = [{"name": "Exprés", "variantes": [{"code": "DDRR_E", "name": "Exprés", "conditions": EXPRES}]}]
    urban_rule = {"catalogado": 0, "special_districts": []}
    assert annotate_procedures(procedures, surface_m2=250, urban_rule=urban_rule) == ["PROCEDURE_VARIANT_CONDITIONS_NOT_MET"]
    context = build_case_context({"procedures": {"items": procedures},
                                  "procedure_type_mapping": {"procedure_type_code": "DDRR_E"}})
    assert context["condiciones_del_tramite"][0]["estado"] == "not_met"
    assert context["tramite"]["aplica_al_caso"] is False and "250" in context["tramite"]["motivo"]
    assert annotate_procedures(procedures, surface_m2=None, urban_rule=urban_rule) == ["SURFACE_REQUIRED_FOR_PROCEDURE_VARIANT"]


def test_case_notice_for_unchosen_activity_and_non_applicable_procedure():
    from app.rag.prompting import case_notice

    ambiguous = build_case_context({"activity": {"status": "ambiguous", "candidates": [
        {"code": "1.5", "name": "Gastronomía"}, {"code": "1.5.3", "name": "Para llevar"}]}})
    warning, text = case_notice(ambiguous)
    assert warning == "CASE_ACTIVITY_NOT_CHOSEN" and "1.5 Gastronomía o 1.5.3 Para llevar" in text
    procedures = [{"name": "Exprés", "variantes": [{"code": "DDRR_E", "conditions": EXPRES}]}]
    annotate_procedures(procedures, surface_m2=250, urban_rule={"catalogado": 0, "special_districts": []})
    over = build_case_context({"procedures": {"items": procedures}, "procedure_type_mapping": {
        "procedure_type_code": "DDRR_E", "procedure_type_label": "Declaración Responsable Exprés"}})
    warning, text = case_notice(over)
    assert warning == "CASE_PROCEDURE_NOT_APPLICABLE" and "250 m²" in text and "[caso]" not in text
    assert case_notice(build_case_context({"activity": {"code": "1.5.3", "confirmation_required": False}})) is None


# --- 0.6.0: datos del local declarados y máximo efectivo del Cuadro 3.3 ---------------------

EXPRES_FULL = {
    **EXPRES,
    "excluded_locations": ["galerías"],
    "excluded_products": ["explosivos"],
    "accessibility_compliance_required": True,
    "activity_specific_regulation_may_exclude": True,
}


def test_declared_premises_turn_self_checks_into_met_or_not_met():
    ok = evaluate_variant(EXPRES_FULL, surface_m2=40, catalogado=0, special_districts=[], premises={
        "has_mezzanine": False, "location_type": "ninguna", "accessibility_compliant": True,
        "sells_excluded_products": False, "requires_specific_regime": False})
    assert ok["status"] == "no_blocking_condition_found"
    assert "self_check" not in statuses(ok).values()
    assert all(c.get("origin") == "declared" for c in ok["checks"]
               if c["condition"] in ("mezzanines_not_allowed", "excluded_locations"))

    mezzanine = evaluate_variant(EXPRES_FULL, surface_m2=40, catalogado=0, special_districts=[],
                                 premises={"has_mezzanine": True})
    assert mezzanine["status"] == "not_eligible" and statuses(mezzanine)["mezzanines_not_allowed"] == "not_met"
    gallery = evaluate_variant(EXPRES_FULL, surface_m2=40, catalogado=0, special_districts=[],
                               premises={"location_type": "galeria"})
    assert statuses(gallery)["excluded_locations"] == "not_met"
    # Sin declaración sigue siendo "verificá vos", con el campo que lo resuelve.
    unknown = evaluate_variant(EXPRES_FULL, surface_m2=40, catalogado=0, special_districts=[])
    check = next(c for c in unknown["checks"] if c["condition"] == "mezzanines_not_allowed")
    assert check["status"] == "self_check" and check["field"] == "has_mezzanine"


def test_effective_surface_uses_cuadro_3_3_cap_when_stricter():
    compat_m1 = {"evaluations": [{"mixtura": 1, "max_surface_m2": 100.0, "status": "not_compatible"}]}
    procedures = [{"name": "Exprés", "variantes": [{"code": "DDRR_E", "conditions": EXPRES}]}]
    warnings = annotate_procedures(procedures, surface_m2=150, urban_rule={"catalogado": 0, "special_districts": []},
                                   compatibility=compat_m1)
    result = procedures[0]["variantes"][0]["eligibility"]
    assert statuses(result)["surface_max_m2"] == "met"
    assert statuses(result)["surface_max_effective_m2"] == "not_met"
    assert "mixtura 1" in result["checks"][1]["detail"] and warnings == ["PROCEDURE_VARIANT_CONDITIONS_NOT_MET"]

    # Mixtura 4 sin tope: no se agrega el check; mixtura 2 (500 m²) tampoco, porque no es más estricta.
    for evaluations in ([{"mixtura": 4, "max_surface_m2": None, "status": "compatible"}],
                        [{"mixtura": 2, "max_surface_m2": 500.0, "status": "conditional"}]):
        procedures = [{"name": "Exprés", "variantes": [{"code": "DDRR_E", "conditions": EXPRES}]}]
        annotate_procedures(procedures, surface_m2=150, urban_rule={"catalogado": 0, "special_districts": []},
                            compatibility={"evaluations": evaluations})
        assert "surface_max_effective_m2" not in statuses(procedures[0]["variantes"][0]["eligibility"])


def test_normalize_premises_drops_unknown_values():
    from app.services.procedure_eligibility import normalize_premises

    assert normalize_premises({"has_mezzanine": "si", "location_type": "Galeria", "otro": True,
                               "is_ph": True}) == {"location_type": "galeria", "is_ph": True}
