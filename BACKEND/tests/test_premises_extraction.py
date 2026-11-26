"""Datos del local declarados en el chat (condiciones de la vía exprés, F-03 art. 23 a)."""

import pytest

from app.services.premises_extraction import extract_premises


@pytest.mark.parametrize("message, expected", [
    ("El local tiene entrepiso", {"has_mezzanine": True}),
    ("no tiene entrepiso, es un local a la calle", {"has_mezzanine": False, "location_type": "ninguna"}),
    ("Está en una galería de Once", {"location_type": "galeria"}),
    ("queda dentro de un shopping", {"location_type": "centro_comercial"}),
    ("en el patio de comidas del mercado", {"location_type": "patio_gastronomico"}),
    ("en un puesto del Mercado de San Telmo", {"location_type": "mercado"}),
    ("No está en una galería", {}),  # negación: no se infiere nada
    ("es un PH", {"is_ph": True}),
    ("no es PH", {"is_ph": False}),
    ("el local es accesible y tiene rampa", {"accessibility_compliant": True}),
    ("no es accesible", {"accessibility_compliant": False}),
    ("quiero abrir una cafetería en Corrientes 2500", {}),
    ("", {}),
])
def test_extract_premises(message, expected):
    assert extract_premises(message) == expected
