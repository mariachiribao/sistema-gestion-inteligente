"""Transforma una ubicación geocodificada en información territorial."""

from __future__ import annotations

from typing import Any

from app.api.query_context import GeocodingResult
from app.repositories.territory import TerritoryRepository


class TerritoryService:
    """Caso de uso territorial; recibe el repositorio desde el composition root."""

    def __init__(self, repository: TerritoryRepository | None = None) -> None:
        self.repo = repository or TerritoryRepository()

    async def resolve(
        self,
        location: GeocodingResult | dict[str, Any] | None,
        include_geometry: bool = False,
    ) -> dict[str, Any]:
        if not location:
            return {
                "parcel": None,
                "smp": None,
                "urban_rules": [],
                "land_use": [],
            }

        if isinstance(location, GeocodingResult):
            smp = location.smp
            latitude = location.latitude
            longitude = location.longitude
        else:
            smp = location.get("smp")
            latitude = location.get("latitude")
            longitude = location.get("longitude")

        if latitude is not None and not -90 <= latitude <= 90:
            raise ValueError("La latitud debe estar entre -90 y 90.")
        if longitude is not None and not -180 <= longitude <= 180:
            raise ValueError("La longitud debe estar entre -180 y 180.")

        return await self.repo.resolve(
            smp,
            latitude,
            longitude,
            include_geometry,
        )
