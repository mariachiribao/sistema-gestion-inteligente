"""Verifica la resolución robusta de SMP para alturas sin puerta oficial."""

import asyncio

from app.services.geocoding import GeocodingService


class FakeRepo:
    """Misma interfaz que GeocodingCacheRepository: get / upsert / update_smp."""

    def __init__(self):
        self.cache = {}

    async def get(self, query_key, provider="USIG"):
        return self.cache.get((query_key, provider))

    async def upsert(self, payload, ttl_hours):
        self.cache[(payload["query_key"], "USIG")] = {**payload, "source_version_id": 1, "expires_at": None}
        return 1

    async def update_smp(self, query_key, provider, smp):
        self.cache[(query_key, provider)]["smp"] = smp


class FakeUSIG:
    def __init__(self, first_smp, fallback_smp=None):
        self.first_smp = first_smp
        self.fallback_smp = fallback_smp
        self.smp_heights = []

    async def normalize_and_geocode(self, street, height):
        return {
            "Normalizacion": {
                "DireccionesCalleAltura": {
                    "direcciones": [
                        {"CodigoCalle": "3174", "Calle": "CORRIENTES AV.", "Altura": str(height)}
                    ]
                }
            },
            "GeoCodificacion": {"x": "106111.889705", "y": "102733.498867"},
        }

    async def convert_gkba_to_lonlat(self, x, y):
        return {"resultado": {"x": "-58.396670", "y": "-34.604611"}}

    async def useful_data(self, x, y):
        return {"comuna": "Comuna 3"}

    async def adjacent_streets(self, street_code, height):
        return {"calles": []}

    async def smp(self, street_code, height):
        self.smp_heights.append(height)
        if len(self.smp_heights) == 1:
            return self.first_smp
        return self.fallback_smp

    async def reverse_geocoding(self, longitude, latitude):
        return {
            "parcela": "09-061-013",
            "puerta": "CORRIENTES AV. 2092",
        }


def run(first_smp, fallback_smp=None):
    usig = FakeUSIG(first_smp, fallback_smp)
    service = GeocodingService(usig, FakeRepo())
    result = asyncio.run(service.geocode("Corrientes 2100"))
    return result, usig


def test_smp_direct_response_is_preserved():
    result, usig = run({"smp": "09-061-013"})

    assert result.smp == "009-061-013"
    assert usig.smp_heights == [2100]
    assert result.usig_raw["smp_resolution"]["source"] == "usig_smp"


def test_smp_retries_using_official_reverse_door():
    result, usig = run({"tipo_resultado": "ErrorPuertaInexistente"}, {"smp": "09-061-013"})

    assert result.smp == "009-061-013"
    assert usig.smp_heights == [2100, 2092]
    assert result.usig_raw["smp"] == {"tipo_resultado": "ErrorPuertaInexistente"}
    assert result.usig_raw["smp_resolution"]["source"] == "usig_smp_official_door"


def test_smp_falls_back_to_reverse_parcela_when_smp_endpoint_still_fails():
    result, usig = run(
        {"tipo_resultado": "ErrorPuertaInexistente"},
        {"tipo_resultado": "ErrorPuertaInexistente"},
    )

    assert result.smp == "009-061-013"
    assert usig.smp_heights == [2100, 2092]
    assert result.usig_raw["smp_resolution"]["source"] == "reverse_geocoding_parcela"
