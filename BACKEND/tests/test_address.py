"""Verifica parsing y normalización de claves de direcciones."""

from app.services.geocoding import ADDRESS_RE, GeocodingService, normalize_cache_text


def test_address_contract():
    match = ADDRESS_RE.match("Corrientes 2500")
    assert match
    assert match.group(1) == "Corrientes"
    assert match.group(2) == "2500"


def test_cache_key_normalizes_accents_and_punctuation():
    assert normalize_cache_text("Áv. Corrientes") == "av corrientes"
    assert GeocodingService._normalize_query_key("Áv. Corrientes", 2500) == "av corrientes|2500"


def test_surface_is_extracted_only_with_an_area_unit():
    from app.services.initial_query import extract_address, extract_surface_m2

    assert extract_surface_m2("Quiero abrir una cafetería para llevar de 40 m2 en Corrientes 2500") == 40.0
    assert extract_surface_m2("local de 120m² en Corrientes 2500") == 120.0
    assert extract_surface_m2("superficie 35,5 mts2") == 35.5
    assert extract_surface_m2("80 metros cuadrados") == 80.0
    # Sin unidad de área, con dos superficies distintas o pegado a otro texto: sin dato.
    for text in ("Corrientes 2500", "local de 40 metros de frente", "50 m2 de salón y 20 m2 de depósito", "2500m2x"):
        assert extract_surface_m2(text) is None
    # La superficie no se confunde con la altura de la dirección.
    assert extract_address("cafetería de 40 m2 en Corrientes 2500") == "Corrientes 2500"
