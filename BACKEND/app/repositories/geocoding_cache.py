"""Acceso a la caché persistente de geocodificación."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool


class GeocodingCacheRepository:
    """Repositorio de caché asociado al pool asíncrono de la aplicación."""

    def __init__(
        self,
        pool: AsyncConnectionPool,
        provider: str = "USIG",
        provider_version: str | None = None,
    ) -> None:
        self._pool = pool
        self._provider = provider
        self._provider_version = provider_version

    async def get_valid(self, query_key: str) -> dict[str, Any] | None:
        async with self._pool.connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                SELECT
                    id,
                    query_key,
                    input_address,
                    normalized_street,
                    street_code,
                    height,
                    gkba_x,
                    gkba_y,
                    latitude,
                    longitude,
                    smp,
                    provider,
                    provider_version,
                    useful_data,
                    adjacent_streets,
                    reverse_geocoding,
                    response_json,
                    fetched_at,
                    expires_at,
                    source_version_id
                FROM public.geocoding_cache
                WHERE query_key = %s
                  AND provider = %s
                  AND (expires_at IS NULL OR expires_at > CURRENT_TIMESTAMP)
                ORDER BY fetched_at DESC
                LIMIT 1;
                """,
                (query_key, self._provider),
            )
            row = await cur.fetchone()

        if row is None:
            return None

        columns = [
            "id",
            "query_key",
            "input_address",
            "normalized_street",
            "street_code",
            "height",
            "gkba_x",
            "gkba_y",
            "latitude",
            "longitude",
            "smp",
            "provider",
            "provider_version",
            "useful_data",
            "adjacent_streets",
            "reverse_geocoding",
            "response_json",
            "fetched_at",
            "expires_at",
            "source_version_id",
        ]
        cached = dict(zip(columns, row, strict=True))

        # Compatibilidad con entradas creadas antes del fallback de SMP.
        # Si reverse_geocoding ya contiene la parcela, podemos reparar la fila
        # en caché sin volver a llamar a USIG.
        if cached.get("smp") is None:
            reverse = cached.get("reverse_geocoding")
            parcel_smp = reverse.get("parcela") if isinstance(reverse, dict) else None
            if isinstance(parcel_smp, str) and _looks_like_smp(parcel_smp):
                async with self._pool.connection() as conn, conn.cursor() as cur:
                    await cur.execute(
                        """
                        UPDATE public.geocoding_cache
                        SET smp = %s
                        WHERE id = %s
                          AND smp IS NULL;
                        """,
                        (parcel_smp.strip(), cached["id"]),
                    )
                cached["smp"] = parcel_smp.strip()

        return cached

    async def upsert(
        self,
        *,
        query_key: str,
        input_address: str,
        normalized_street: str | None = None,
        street_code: int | None = None,
        height: int | None = None,
        gkba_x: float | None = None,
        gkba_y: float | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        smp: str | None = None,
        useful_data: dict[str, Any] | None = None,
        adjacent_streets: list[Any] | None = None,
        reverse_geocoding: dict[str, Any] | None = None,
        response_json: dict[str, Any] | None = None,
        ttl_hours: int = 24,
    ) -> int | None:
        if ttl_hours <= 0:
            raise ValueError("ttl_hours debe ser mayor que 0")

        fetched_at = datetime.now(timezone.utc)
        expires_at = fetched_at + timedelta(hours=ttl_hours)

        async with self._pool.connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO public.geocoding_cache (
                    query_key,
                    input_address,
                    normalized_street,
                    street_code,
                    height,
                    gkba_x,
                    gkba_y,
                    latitude,
                    longitude,
                    smp,
                    provider,
                    provider_version,
                    useful_data,
                    adjacent_streets,
                    reverse_geocoding,
                    response_json,
                    fetched_at,
                    expires_at,
                    source_version_id
                )
                VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s,
                    %s, %s, %s,
                    (
                        SELECT sv.id
                        FROM public.source_versions sv
                        JOIN public.sources s ON s.id = sv.source_id
                        WHERE s.code = 'usig'
                          AND sv.status = 'active'
                        ORDER BY sv.id DESC
                        LIMIT 1
                    )
                )
                ON CONFLICT (query_key, provider)
                DO UPDATE SET
                    input_address = EXCLUDED.input_address,
                    normalized_street = EXCLUDED.normalized_street,
                    street_code = EXCLUDED.street_code,
                    height = EXCLUDED.height,
                    gkba_x = EXCLUDED.gkba_x,
                    gkba_y = EXCLUDED.gkba_y,
                    latitude = EXCLUDED.latitude,
                    longitude = EXCLUDED.longitude,
                    smp = EXCLUDED.smp,
                    provider_version = EXCLUDED.provider_version,
                    useful_data = EXCLUDED.useful_data,
                    adjacent_streets = EXCLUDED.adjacent_streets,
                    reverse_geocoding = EXCLUDED.reverse_geocoding,
                    response_json = EXCLUDED.response_json,
                    fetched_at = EXCLUDED.fetched_at,
                    expires_at = EXCLUDED.expires_at,
                    source_version_id = EXCLUDED.source_version_id
                RETURNING source_version_id;
                """,
                (
                    query_key,
                    input_address,
                    normalized_street,
                    street_code,
                    height,
                    gkba_x,
                    gkba_y,
                    latitude,
                    longitude,
                    smp,
                    self._provider,
                    self._provider_version,
                    Jsonb(useful_data or {}),
                    Jsonb(adjacent_streets or []),
                    Jsonb(reverse_geocoding or {}),
                    Jsonb(response_json or {}),
                    fetched_at,
                    expires_at,
                ),
            )
            row = await cur.fetchone()

        return int(row[0]) if row and row[0] is not None else None

    async def delete_expired(self, limit: int = 1000) -> int:
        if limit < 1:
            raise ValueError("limit debe ser mayor que 0")

        async with self._pool.connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                DELETE FROM public.geocoding_cache
                WHERE id IN (
                    SELECT id
                    FROM public.geocoding_cache
                    WHERE expires_at IS NOT NULL
                      AND expires_at <= CURRENT_TIMESTAMP
                    ORDER BY expires_at
                    LIMIT %s
                )
                """,
                (limit,),
            )
            return cur.rowcount


def _looks_like_smp(value: str) -> bool:
    parts = value.strip().split("-")
    return len(parts) == 3 and all(part.strip() for part in parts)
