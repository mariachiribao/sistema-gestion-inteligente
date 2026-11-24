"""Casos de extracción y normalización del SMP devuelto por USIG."""

from app.services.geocoding import extract_smp


def test_extract_smp_never_invents_value():
    assert extract_smp({"smp": "09-123-456"}) == "009-123-456"
    assert extract_smp({"message": "sin SMP"}) is None


def test_extract_smp_accepts_nested_usig_payload():
    assert extract_smp({"resultado": {"SMP": "045-143-004A"}}) == "045-143-004A"


def test_extract_smp_accepts_cadastral_components():
    assert extract_smp({"Seccion": "003", "Manzana": "035", "Parcela": "019"}) == "003-035-019"


def test_extract_smp_accepts_components_nested_under_smp():
    assert extract_smp({"SMP": {"seccion": "014", "manzana": "075", "parcela": "011A"}}) == "014-075-011A"


def test_extract_smp_normalizes_spacing_and_case():
    assert extract_smp("014 - 075 - 011a") == "014-075-011A"


def test_smp_accepts_enie_in_block_and_parcel():
    # 70 parcelas del catastro tienen Ñ (p. ej. 066-011Ñ-002); antes no se resolvían por SMP.
    from app.core.smp import normalize_smp
    from app.services.parcel_geometry import canonical_smp

    assert normalize_smp("066 - 011ñ - 002") == "066-011Ñ-002"
    assert normalize_smp("65-028-001Ñ") == "065-028-001Ñ"
    assert canonical_smp("080 - 004K - 001Ñ") == "080-004K-001Ñ"
    assert normalize_smp("066-011?-002") is None
