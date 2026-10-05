"""Evita duplicar llamadas a USIG para la misma dirección durante un cache miss concurrente."""

import asyncio

from app.services.geocoding import GeocodingService


class FakeRepo:
    def __init__(self):
        self.cache = {}
        self.upserts = 0

    async def get_valid(self, query_key):
        await asyncio.sleep(0)
        return self.cache.get(query_key)

    async def upsert(self, **payload):
        self.upserts += 1
        self.cache[payload["query_key"]] = {
            **payload,
            "source_version_id": 1,
            "provider": "USIG",
            "provider_version": "rest+geocoder2.2",
        }
        return 1


class FakeUSIG:
    def __init__(self):
        self.calls = {
            name: 0
            for name in (
                "normalize",
                "convert",
                "useful",
                "adjacent",
                "smp",
                "reverse",
            )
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
    repo = FakeRepo()
    service = GeocodingService(usig, repo)
    first, second = await asyncio.gather(
        service.geocode("Áv. Corrientes 2500"),
        service.geocode("av corrientes 2500"),
    )
    return first, second, usig, repo


def test_same_address_uses_singleflight():
    first, second, usig, repo = asyncio.run(_run())
    assert first.latitude == second.latitude == -34.604792
    assert first.smp == second.smp == "09-123-456"
    assert first.source_version_id == second.source_version_id == 1
    assert repo.upserts == 1
    assert usig.calls == {
        "normalize": 1,
        "convert": 1,
        "useful": 1,
        "adjacent": 1,
        "smp": 1,
        "reverse": 1,
    }
