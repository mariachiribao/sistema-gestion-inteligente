"""Evita duplicar llamadas a USIG para la misma dirección durante un cache miss concurrente."""

import asyncio

from app.services.geocoding import GeocodingService


class FakeRepo:
    def __init__(self):
        self.cache = {}
        self.upserts = 0

    async def get(self, query_key, provider="USIG"):
        await asyncio.sleep(0)
        return self.cache.get((query_key, provider))

    async def upsert(self, payload, ttl_hours):
        self.upserts += 1
        source_version_id = 1
        self.cache[(payload["query_key"], "USIG")] = {
            **payload,
            "source_version_id": source_version_id,
            "expires_at": None,
        }
        return source_version_id

    async def update_smp(self, query_key, provider, smp):
        item = self.cache[(query_key, provider)]
        item["smp"] = smp
        item["response_json"] = {**item.get("response_json", {}), "smp": {"smp": smp}}


class FakeUSIG:
    def __init__(self):
        self.calls = {
            name: 0 for name in ("normalize", "convert", "useful", "adjacent", "smp", "reverse")
        }

    async def normalize_and_geocode(self, street, height):
        self.calls["normalize"] += 1
        await asyncio.sleep(0.01)
        return {
            "Normalizacion": {
                "DireccionesCalleAltura": {
                    "direcciones": [
                        {"CodigoCalle": "3174", "Calle": "CORRIENTES AV.", "Altura": "2500"}
                    ]
                }
            },
            "GeoCodificacion": {"x": "105624.672339", "y": "102713.658996"},
        }

    async def convert_gkba_to_lonlat(self, x, y):
        self.calls["convert"] += 1
        return {"resultado": {"x": "-58.401981", "y": "-34.604792"}}

    async def useful_data(self, x, y):
        self.calls["useful"] += 1
        return {}

    async def adjacent_streets(self, street_code, height):
        self.calls["adjacent"] += 1
        return {"calles": []}

    async def smp(self, street_code, height):
        self.calls["smp"] += 1
        return {"smp": "09-123-456"}

    async def reverse_geocoding(self, longitude, latitude):
        self.calls["reverse"] += 1
        return {}


async def _run():
    usig = FakeUSIG()
    service = GeocodingService(usig, FakeRepo())
    first, second = await asyncio.gather(
        service.geocode("Áv. Corrientes 2500"),
        service.geocode("av corrientes 2500"),
    )
    return first, second, usig


def test_same_address_uses_singleflight():
    first, second, usig = asyncio.run(_run())
    assert first.latitude == second.latitude == -34.604792
    assert first.smp == second.smp == "009-123-456"
    assert usig.calls == {
        "normalize": 1,
        "convert": 1,
        "useful": 1,
        "adjacent": 1,
        "smp": 1,
        "reverse": 1,
    }


class PartialCacheRepo(FakeRepo):
    def __init__(self):
        super().__init__()
        self.cache[("corrientes|2500", "USIG")] = {
            "query_key": "corrientes|2500",
            "input_address": "Corrientes 2500",
            "normalized_street": "CORRIENTES AV.",
            "street_code": 3174,
            "height": 2500,
            "latitude": -34.604792,
            "longitude": -58.401981,
            "smp": None,
            "resolved_parcel_id": None,
            "response_json": {},
            "source_version_id": 1,
        }


def test_partial_cache_refreshes_missing_smp():
    async def run():
        usig = FakeUSIG()
        repo = PartialCacheRepo()
        service = GeocodingService(usig, repo)
        result = await service.geocode("Corrientes 2500")
        return result, usig

    result, usig = asyncio.run(run())
    assert result.smp == "009-123-456"
    assert result.from_cache is True
    assert usig.calls["smp"] == 1
    assert usig.calls["normalize"] == 0
