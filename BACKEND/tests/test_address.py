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
