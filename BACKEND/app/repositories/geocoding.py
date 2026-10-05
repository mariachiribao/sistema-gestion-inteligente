"""Persistencia de la caché de geocodificación de USIG."""

from typing import Any

from app.core.database import connection


class GeocodingRepository:
    async def get(self, query_key: str, provider: str) -> dict[str, Any] | None:
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                    SELECT query_key, input_address, normalized_street, street_code, height,
                           gkba_x, gkba_y, latitude, longitude, smp,
                           useful_data, adjacent_streets, reverse_geocoding,
                           response_json, expires_at, source_version_id
                    FROM geocoding_cache
                    WHERE query_key = %s
                      AND provider = %s
                      AND (expires_at IS NULL OR expires_at > NOW())
                    LIMIT 1
                    """,
                (query_key, provider),
            )
            row = await cur.fetchone()
        if not row:
            return None
        return {
            "query_key": row[0],
            "input_address": row[1],
            "normalized_street": row[2],
            "street_code": row[3],
            "height": row[4],
            "gkba_x": row[5],
            "gkba_y": row[6],
            "latitude": row[7],
            "longitude": row[8],
            "smp": row[9],
            "useful_data": row[10] or {},
            "adjacent_streets": row[11] or [],
            "reverse_geocoding": row[12] or {},
            "response_json": row[13] or {},
            "expires_at": row[14],
            "source_version_id": row[15],
        }

    async def upsert(self, payload: dict[str, Any], ttl_hours: int) -> int | None:
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                    INSERT INTO geocoding_cache (
                        query_key, input_address, normalized_street, street_code, height,
                        gkba_x, gkba_y, latitude, longitude, smp, provider, provider_version,
                        useful_data, adjacent_streets, reverse_geocoding, response_json,
                        fetched_at, expires_at, source_version_id
                    ) VALUES (
                        %(query_key)s, %(input_address)s, %(normalized_street)s,
                        %(street_code)s, %(height)s, %(gkba_x)s, %(gkba_y)s,
                        %(latitude)s, %(longitude)s, %(smp)s, %(provider)s,
                        %(provider_version)s, %(useful_data)s, %(adjacent_streets)s,
                        %(reverse_geocoding)s, %(response_json)s, NOW(),
                        NOW() + (%(ttl_hours)s * INTERVAL '1 hour'),
                        (SELECT sv.id
                         FROM source_versions sv
                         JOIN sources s ON s.id = sv.source_id
                         WHERE s.code = 'usig' AND sv.status = 'active'
                         ORDER BY sv.id DESC LIMIT 1)
                    )
                    ON CONFLICT (query_key, provider) DO UPDATE SET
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
                        fetched_at = NOW(),
                        expires_at = EXCLUDED.expires_at,
                        source_version_id = EXCLUDED.source_version_id
                    RETURNING source_version_id
                    """,
                {**payload, "ttl_hours": ttl_hours},
            )
            row = await cur.fetchone()
        return row[0] if row else None


    async def update_smp(self, query_key: str, provider: str, smp: str) -> None:
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                    UPDATE geocoding_cache
                    SET smp = %s,
                        response_json = jsonb_set(
                            COALESCE(response_json, '{}'::jsonb),
                            '{smp}',
                            to_jsonb(%s::text),
                            true
                        ),
                        fetched_at = NOW()
                    WHERE query_key = %s AND provider = %s
                """,
                (smp, smp, query_key, provider),
            )

    async def delete_expired(self, limit: int = 1000) -> int:
        if limit < 1:
            raise ValueError("limit debe ser mayor que 0")
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                    DELETE FROM geocoding_cache
                    WHERE id IN (
                        SELECT id
                        FROM geocoding_cache
                        WHERE expires_at IS NOT NULL
                          AND expires_at <= NOW()
                        ORDER BY expires_at
                        LIMIT %s
                    )
                    """,
                (limit,),
            )
            return cur.rowcount
