"""Comprueba que el parser de SMP no invente valores ausentes o inválidos."""

from app.services.geocoding import extract_smp


def test_extract_smp_accepts_valid_value():
    assert extract_smp({"smp": "09-123-456"}) == "09-123-456"


def test_extract_smp_never_accepts_invalid_value():
    assert extract_smp({"smp": "valor-invalido"}) is None
    assert extract_smp({"message": "sin SMP"}) is None
