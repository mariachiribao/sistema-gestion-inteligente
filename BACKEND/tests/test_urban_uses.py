"""Reglas del Cuadro de Usos 3.3: un dato faltante solo puede empeorar el estado, nunca mejorarlo."""

from app.services.urban_uses import evaluate_activity, evaluate_use_rule


def test_missing_street_width_downgrades_compatible_to_conditional():
    result = evaluate_use_rule({"status": "compatible", "requires_street_width_min_m": 26})
    assert result["status"] == "conditional"
    assert any("ancho de calle" in note for note in result["notes"])


def test_missing_data_never_upgrades_not_compatible_or_council_review():
    for status in ("not_compatible", "council_review"):
        for rule in (
            {"requires_street_width_min_m": 26},
            {"min_surface_m2": 100},
            {"requires_frontage_min_m": 8},
            {"requires_frontage_max_m": 20},
        ):
            assert evaluate_use_rule({"status": status, **rule})["status"] == status


def test_surface_limits():
    rule = {"status": "compatible", "max_surface_m2": 200}
    assert evaluate_use_rule(rule, surface_m2=40)["status"] == "compatible"
    assert evaluate_use_rule(rule, surface_m2=250)["status"] == "not_compatible"
    council = {**rule, "exceeds_max_requires_council": True}
    assert evaluate_use_rule(council, surface_m2=250)["status"] == "council_review"


def test_activity_takes_most_favorable_mixtura_and_special_districts_condition_it():
    rules = {"3": {"id": 1, "status": "not_compatible"}, "4": {"id": 2, "status": "compatible"}}
    urban_rule = {"mixturas": [3, 4], "activity_rules": rules, "special_districts": []}
    result = evaluate_activity({"id": 13}, urban_rule)
    assert result["status"] == "compatible" and result["selected_mixtura"] == 4
    with_district = evaluate_activity({"id": 13}, {**urban_rule, "special_districts": [{"special_code": "APH1"}]})
    assert with_district["status"] == "conditional"
    assert evaluate_activity({"id": 13}, None)["status"] == "insufficient_data"
