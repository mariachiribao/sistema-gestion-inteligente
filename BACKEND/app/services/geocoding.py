"""Orquesta USIG, caché y enriquecimiento de una dirección."""

from __future__ import annotations

import asyncio
import logging
import re
import unicodedata
from typing import Any

from app.api.query_context import GeocodingResult
from app.core.config import settings
from app.integrations.usig import USIGClient, USIGClientError

logger = logging.getLogger(__name__)

SMP_PATTERN = re.compile(r"^\d{2,3}-[A-Z0-9]+-[A-Z0-9]+$", re.IGNORECASE)
ADDRESS_RE = re.compile(r"^(.*?)\s+(\d+)\s*$")


def normalize_cache_text(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.casefold())
    value = "".join(char for char in value if not unicodedata.combining(char))
    value = re.sub(r"[^\w\s]", " ", value, flags=re.UNICODE)
    return " ".join(value.split())


def extract_smp(value: Any) -> str | None:
    """Busca un SMP válido sin aceptar cadenas arbitrarias bajo la clave ``smp``."""
    if isinstance(value, str):
        cleaned = value.strip()
        return cleaned if SMP_PATTERN.fullmatch(cleaned) else None

    if isinstance(value, dict):
        for key, item in value.items():
            if str(key).lower() == "smp":
                found = extract_smp(item)
                if found:
                    return found
        for item in value.values():
            found = extract_smp(item)
            if found:
                return found

    elif isinstance(value, list):
        for item in value:
            found = extract_smp(item)
            if found:
                return found

    return None


def _number(value: Any, name: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"USIG no devolvió una coordenada válida para '{name}'.") from exc


class GeocodingService:
    """Caso de uso de geocodificación con caché y single-flight por dirección."""

    def __init__(self, usig: USIGClient, repo) -> None:
        self.usig = usig
        self.repo = repo
        self._inflight: dict[str, asyncio.Task[GeocodingResult]] = {}

    async def geocode(self, address: str) -> GeocodingResult:
        street, height = self._parse_address(address)
        cache_key = self._normalize_query_key(street, height)

        cached = await self.repo.get_valid(cache_key)
        if cached:
            return GeocodingResult.from_cached(cached)

        task = self._inflight.get(cache_key)
        if task is None:
            task = asyncio.create_task(
                self._geocode_uncached(address, street, height, cache_key)
            )
            self._inflight[cache_key] = task
            task.add_done_callback(lambda done: self._discard_inflight(cache_key, done))

        return await asyncio.shield(task)

    def _discard_inflight(self, cache_key: str, task: asyncio.Task[GeocodingResult]) -> None:
        if self._inflight.get(cache_key) is task:
            self._inflight.pop(cache_key, None)

    async def _geocode_uncached(
        self,
        address: str,
        street: str,
        height: int,
        cache_key: str,
    ) -> GeocodingResult:
        normalized = await self.usig.normalize_and_geocode(street, height)
        item = self._extract_first_direction(normalized, address)
        try:
            street_code = int(item["CodigoCalle"])
            normalized_street = str(item["Calle"])
            normalized_height = int(item["Altura"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("USIG devolvió una dirección normalizada incompleta.") from exc

        geo = normalized.get("GeoCodificacion") or {}
        gkba_x = _number(geo.get("x"), "gkba_x")
        gkba_y = _number(geo.get("y"), "gkba_y")

        converted = await self.usig.convert_gkba_to_lonlat(gkba_x, gkba_y)
        result = converted.get("resultado") if isinstance(converted, dict) else None
        coords = result if isinstance(result, dict) else converted
        longitude = self._read_coordinate(coords, ("x", "lon", "lng"), "longitude")
        latitude = self._read_coordinate(coords, ("y", "lat"), "latitude")

        useful, adjacent, smp_raw, reverse = await asyncio.gather(
            self._fetch_useful_data(gkba_x, gkba_y),
            self._fetch_adjacent_streets(street_code, normalized_height),
            self._fetch_smp(street_code, normalized_height),
            self._fetch_reverse_geocoding(longitude, latitude),
        )

        warning_codes: list[str] = []
        for value in (useful, adjacent, smp_raw, reverse):
            if isinstance(value, _SupplementaryFailure):
                warning_codes.append(value.code)

        useful_data = {} if isinstance(useful, _SupplementaryFailure) else useful
        adjacent_data = [] if isinstance(adjacent, _SupplementaryFailure) else adjacent
        reverse_data = {} if isinstance(reverse, _SupplementaryFailure) else reverse

        smp_value, smp_raw, smp_resolution = await self._resolve_smp(
            street_code=street_code,
            requested_height=normalized_height,
            smp_raw=smp_raw,
            reverse_data=reverse_data,
        )

        raw_response = {
            "normalization_geocoding": normalized,
            "wgs84": converted,
            "smp": smp_raw,
            "smp_resolution": smp_resolution,
        }
        ttl = (
            settings.usig_partial_cache_ttl_hours
            if warning_codes
            else settings.usig_cache_ttl_hours
        )

        source_version_id = await self.repo.upsert(
            query_key=cache_key,
            input_address=address,
            normalized_street=normalized_street,
            street_code=street_code,
            height=normalized_height,
            gkba_x=gkba_x,
            gkba_y=gkba_y,
            latitude=latitude,
            longitude=longitude,
            smp=smp_value,
            useful_data=useful_data,
            adjacent_streets=adjacent_data,
            reverse_geocoding=reverse_data,
            response_json={**raw_response, "warnings": warning_codes},
            ttl_hours=ttl,
        )

        return GeocodingResult(
            input_address=address,
            normalized_address=f"{normalized_street} {normalized_height}",
            street_code=street_code,
            height=normalized_height,
            gkba_x=gkba_x,
            gkba_y=gkba_y,
            latitude=latitude,
            longitude=longitude,
            smp=smp_value,
            source_version_id=source_version_id,
            useful_data=useful_data,
            adjacent_streets=adjacent_data,
            reverse_geocoding=reverse_data,
            usig_raw=raw_response,
            warnings=warning_codes,
        )

    async def _fetch_useful_data(self, x: float, y: float):
        try:
            return await self.usig.useful_data(x, y)
        except USIGClientError as exc:
            logger.warning("USIG useful_data falló: %s", exc)
            return _SupplementaryFailure("usig_useful_data_unavailable")

    async def _fetch_adjacent_streets(self, street_code: int, height: int):
        try:
            result = await self.usig.adjacent_streets(street_code, height)
            return result.get("calles", []) if isinstance(result, dict) else []
        except USIGClientError as exc:
            logger.warning("USIG adjacent_streets falló: %s", exc)
            return _SupplementaryFailure("usig_adjacent_streets_unavailable")

    async def _fetch_smp(self, street_code: int, height: int):
        try:
            return await self.usig.smp(street_code, height)
        except USIGClientError as exc:
            logger.warning("USIG SMP falló: %s", exc)
            return _SupplementaryFailure("usig_smp_unavailable")

    async def _resolve_smp(
        self,
        *,
        street_code: int,
        requested_height: int,
        smp_raw: Any,
        reverse_data: dict[str, Any],
    ) -> tuple[str | None, Any, dict[str, Any]]:
        """Resuelve el SMP sin perder el resultado bruto de USIG.

        USIG puede geocodificar una altura interpolada aunque esa puerta no exista.
        En ese caso /smp puede devolver ``ErrorPuertaInexistente``. Como el reverse
        geocoding ya nos devuelve la puerta oficial/parcela asociada al punto,
        intentamos primero esa puerta y finalmente usamos su parcela si ya tiene
        formato SMP válido.
        """
        if isinstance(smp_raw, _SupplementaryFailure):
            reverse_smp = self._extract_reverse_smp(reverse_data)
            if reverse_smp:
                return reverse_smp, None, {
                    "status": "resolved",
                    "source": "reverse_geocoding_parcela",
                    "reason": smp_raw.code,
                    "requested_height": requested_height,
                }
            return None, None, {
                "status": "unavailable",
                "source": "usig_smp",
                "code": smp_raw.code,
            }

        direct_smp = extract_smp(smp_raw)
        if direct_smp:
            return direct_smp, smp_raw, {
                "status": "resolved",
                "source": "usig_smp",
                "height": requested_height,
            }

        fallback_height = self._extract_reverse_door_height(reverse_data)
        fallback_raw = None

        if fallback_height is not None and fallback_height != requested_height:
            try:
                fallback_raw = await self.usig.smp(street_code, fallback_height)
            except USIGClientError as exc:
                logger.warning(
                    "USIG SMP de puerta oficial falló para calle=%s altura=%s: %s",
                    street_code,
                    fallback_height,
                    exc,
                )
            else:
                fallback_smp = extract_smp(fallback_raw)
                if fallback_smp:
                    return fallback_smp, smp_raw, {
                        "status": "resolved",
                        "source": "usig_smp_official_door",
                        "requested_height": requested_height,
                        "official_door_height": fallback_height,
                        "fallback_response": fallback_raw,
                    }

        reverse_smp = self._extract_reverse_smp(reverse_data)
        if reverse_smp:
            return reverse_smp, smp_raw, {
                "status": "resolved",
                "source": "reverse_geocoding_parcela",
                "requested_height": requested_height,
                "official_door_height": fallback_height,
            }

        return None, smp_raw, {
            "status": "unresolved",
            "source": "usig_smp",
            "requested_height": requested_height,
            "official_door_height": fallback_height,
        }

    @staticmethod
    def _extract_reverse_door_height(reverse_data: dict[str, Any]) -> int | None:
        if not isinstance(reverse_data, dict):
            return None

        door = reverse_data.get("puerta")
        if not isinstance(door, str):
            return None

        match = re.search(r"(?:^|\s)(\d+)\s*$", door.strip())
        if not match:
            return None

        try:
            return int(match.group(1))
        except ValueError:
            return None

    @staticmethod
    def _extract_reverse_smp(reverse_data: dict[str, Any]) -> str | None:
        if not isinstance(reverse_data, dict):
            return None
        return extract_smp(reverse_data.get("parcela"))

    async def _fetch_reverse_geocoding(self, longitude: float, latitude: float):
        try:
            return await self.usig.reverse_geocoding(longitude, latitude)
        except USIGClientError as exc:
            logger.warning("USIG reverse_geocoding falló: %s", exc)
            return _SupplementaryFailure("usig_reverse_geocoding_unavailable")

    @staticmethod
    def _read_coordinate(
        data: dict[str, Any],
        keys: tuple[str, ...],
        name: str,
    ) -> float:
        if not isinstance(data, dict):
            raise ValueError(f"USIG no devolvió '{name}'.")
        for key in keys:
            if key in data and data[key] not in (None, ""):
                return _number(data[key], name)
        raise ValueError(f"USIG no devolvió '{name}'.")

    @staticmethod
    def _parse_address(address: str) -> tuple[str, int]:
        match = ADDRESS_RE.fullmatch(address.strip())
        if not match:
            raise ValueError(
                "La dirección debe contener calle y altura, por ejemplo: Corrientes 2500"
            )
        street, height_text = match.groups()
        return street.strip(), int(height_text)

    @staticmethod
    def _normalize_query_key(street: str, height: int) -> str:
        return f"{normalize_cache_text(street)}|{height}"

    @staticmethod
    def _extract_first_direction(
        normalized: dict[str, Any],
        original_address: str,
    ) -> dict[str, Any]:
        items = (
            normalized.get("Normalizacion", {})
            .get("DireccionesCalleAltura", {})
            .get("direcciones", [])
        )
        if not items:
            raise ValueError(f"USIG no pudo normalizar la dirección: {original_address}")
        return items[0]

    @staticmethod
    def map_url(result: GeocodingResult | None) -> str | None:
        if result is None or result.latitude is None or result.longitude is None:
            return None
        return (
            "https://mapa.usig.buenosaires.gob.ar/"
            f"?lat={result.latitude:.7f}&lng={result.longitude:.7f}"
        )


class _SupplementaryFailure:
    __slots__ = ("code",)

    def __init__(self, code: str) -> None:
        self.code = code
