"""Caso de uso territorial: transforma una ubicación en contexto geográfico utilizable."""

from __future__ import annotations

from typing import Any

from app.api.query_context import GeocodingResult
from app.repositories.territory import TerritoryRepository


class TerritoryService:
    """Coordina la resolución territorial delegando persistencia al repositorio."""

    def __init__(self, repo: TerritoryRepository) -> None:
        self.repo = repo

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

        return await self.repo.resolve(
            smp,
            latitude,
            longitude,
            include_geometry,
        )
