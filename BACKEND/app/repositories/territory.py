"""Acceso a la parcela canónica y a su contexto territorial del MVP."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from psycopg_pool import AsyncConnectionPool

from app.core.config import settings


class TerritoryRepository:
    """Consulta territorio por SMP o por coordenadas usando la parcela como entidad raíz."""

    def __init__(self, pool: AsyncConnectionPool) -> None:
        self._pool = pool

    async def resolve(
        self,
        smp: str | None,
        latitude: float | None,
        longitude: float | None,
        include_geometry: bool = False,
    ) -> dict[str, Any]:
        async with self._pool.connection() as conn, conn.cursor() as cur:
            parcel = await self._find_parcel_by_smp(cur, smp, include_geometry)
            if parcel is None and latitude is not None and longitude is not None:
                parcel = await self._find_parcel_by_point(
                    cur, latitude, longitude, include_geometry
                )

            if parcel is None:
                return {
                    "parcel": None,
                    "smp": smp,
                    "urban_rules": [],
                    "land_use": [],
                }

            parcel_id = int(parcel["id"])
            urban_rule = await self._find_urban_rule(cur, parcel_id)
            land_use = await self._find_land_use(cur, parcel_id)

            return {
                "parcel": parcel,
                "smp": parcel["smp"],
                "urban_rules": [urban_rule] if urban_rule else [],
                "land_use": land_use,
            }

    async def postgis_point_check(
        self,
        latitude: float,
        longitude: float,
    ) -> dict[str, Any]:
        """Diagnóstico PostGIS para saber qué parcelas cubren un punto."""
        async with self._pool.connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                WITH target AS (
                    SELECT ST_SetSRID(ST_MakePoint(%s, %s), 4326) AS point
                )
                SELECT
                    ST_IsValid(target.point) AS point_valid,
                    COUNT(p.id) AS parcels_containing,
                    COALESCE(
                        ARRAY_AGG(p.smp ORDER BY p.smp)
                        FILTER (WHERE p.smp IS NOT NULL),
                        ARRAY[]::text[]
                    ) AS matching_smps
                FROM target
                LEFT JOIN parcels p
                    ON p.geometry IS NOT NULL
                   AND ST_Covers(p.geometry, target.point)
                GROUP BY target.point
                """,
                (longitude, latitude),
            )
            row = await cur.fetchone()

        if row is None:
            return {
                "point_valid": False,
                "parcels_containing": 0,
                "matching_smps": [],
            }

        return {
            "point_valid": bool(row[0]),
            "parcels_containing": int(row[1]),
            "matching_smps": list(row[2] or []),
        }

    async def _find_parcel_by_smp(
        self,
        cur: Any,
        smp: str | None,
        include_geometry: bool,
    ) -> dict[str, Any] | None:
        if not smp:
            return None

        return await self._fetch_parcel(
            cur,
            "p.smp = %s",
            (smp,),
            include_geometry,
        )

    async def _find_parcel_by_point(
        self,
        cur: Any,
        latitude: float,
        longitude: float,
        include_geometry: bool,
    ) -> dict[str, Any] | None:
        return await self._fetch_parcel(
            cur,
            """
            p.geometry IS NOT NULL
            AND ST_Covers(
                p.geometry,
                ST_SetSRID(ST_MakePoint(%s, %s), 4326)
            )
            """,
            (longitude, latitude),
            include_geometry,
        )

    async def _fetch_parcel(
        self,
        cur: Any,
        where_clause: str,
        params: tuple[Any, ...],
        include_geometry: bool,
    ) -> dict[str, Any] | None:
        geometry_sql = "ST_AsGeoJSON(p.geometry)" if include_geometry else "NULL"
        await cur.execute(
            f"""
            SELECT
                p.id,
                p.smp,
                p.partida_ma,
                p.barrio_id,
                b.name AS barrio,
                b.comuna_id,
                c.name AS comuna,
                p.source_version_id,
                {geometry_sql}
            FROM parcels p
            LEFT JOIN barrios b ON b.id = p.barrio_id
            LEFT JOIN comunas c ON c.id = b.comuna_id
            WHERE {where_clause}
            LIMIT 1
            """,
            params,
        )
        row = await cur.fetchone()
        if row is None:
            return None

        geometry = json.loads(row[8]) if include_geometry and row[8] else None
        return {
            "id": row[0],
            "smp": row[1],
            "partida_ma": row[2],
            "barrio_id": row[3],
            "barrio": row[4],
            "comuna_id": row[5],
            "comuna": row[6],
            "source_version_id": row[7],
            "geometry": geometry,
        }

    async def _find_urban_rule(
        self,
        cur: Any,
        parcel_id: int,
    ) -> dict[str, Any] | None:
        await cur.execute(
            """
            SELECT
                upr.id,
                upr.parcel_id,
                upr.uso_1,
                upr.uso_2,
                upr.uso_3,
                upr.source_version_id
            FROM urban_parcel_rules upr
            WHERE upr.parcel_id = %s
            LIMIT 1
            """,
            (parcel_id,),
        )
        row = await cur.fetchone()
        if row is None:
            return None

        await cur.execute(
            """
            SELECT group_code, special_code
            FROM parcel_special_districts
            WHERE parcel_id = %s
            ORDER BY id
            """,
            (parcel_id,),
        )
        districts = [
            {"group_code": item[0], "special_code": item[1]}
            for item in await cur.fetchall()
        ]

        return {
            "id": row[0],
            "parcel_id": row[1],
            "uso_1": row[2],
            "uso_2": row[3],
            "uso_3": row[4],
            "source_version_id": row[5],
            "special_districts": districts,
        }

    async def _find_land_use(
        self,
        cur: Any,
        parcel_id: int,
    ) -> list[dict[str, Any]]:
        await cur.execute(
            """
            SELECT
                lu.id,
                lu.source_record_id,
                lu.tipo1,
                lu.tipo2,
                lu.estado,
                lu.pisos,
                lu.obs,
                lu.anio,
                lu.source_version_id
            FROM land_use_observations lu
            WHERE lu.parcel_id = %s
            ORDER BY lu.anio DESC NULLS LAST, lu.id DESC
            LIMIT %s
            """,
            (parcel_id, settings.territory_land_use_limit),
        )
        return [
            {
                "id": row[0],
                "source_record_id": row[1],
                "tipo1": row[2],
                "tipo2": row[3],
                "estado": row[4],
                "pisos": row[5],
                "obs": row[6],
                "anio": row[7],
                "source_version_id": row[8],
            }
            for row in await cur.fetchall()
        ]
