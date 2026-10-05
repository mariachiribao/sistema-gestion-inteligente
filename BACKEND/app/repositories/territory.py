"""Consulta parcelas, reglas urbanísticas y usos de suelo por ubicación."""

from __future__ import annotations

import json
from typing import Any

from app.core.config import settings
from app.core.database import connection

_VERSION_ORDER = """
    ORDER BY (sv.status = 'active') DESC,
             COALESCE(sv.effective_from, sv.published_at) DESC NULLS LAST,
             sv.id DESC
"""


class TerritoryRepository:
    """Acceso de lectura a la información territorial del MVP."""

    async def resolve(
        self,
        smp: str | None,
        latitude: float | None,
        longitude: float | None,
        include_geometry: bool = False,
    ) -> dict[str, Any]:
        async with connection() as conn, conn.cursor() as cur:
            parcel = None
            select_geometry = (
                "extensions.ST_AsGeoJSON(p.geometry)" if include_geometry else "NULL"
            )

            if smp:
                await cur.execute(
                    f"""
                        SELECT p.smp, p.source_version_id, {select_geometry}
                        FROM public.parcels p
                        LEFT JOIN public.source_versions sv ON sv.id = p.source_version_id
                        WHERE p.smp = %s
                        {_VERSION_ORDER}
                        LIMIT 1
                        """,
                    (smp,),
                )
                row = await cur.fetchone()
                if row:
                    parcel = self._parcel_from_row(row, include_geometry)

            if parcel is None and latitude is not None and longitude is not None:
                await cur.execute(
                    f"""
                        SELECT p.smp, p.source_version_id, {select_geometry}
                        FROM public.parcels p
                        LEFT JOIN public.source_versions sv ON sv.id = p.source_version_id
                        WHERE p.geometry IS NOT NULL
                          AND extensions.ST_Covers(
                              p.geometry,
                              extensions.ST_SetSRID(
                                  extensions.ST_MakePoint(%s, %s),
                                  4326
                              )
                          )
                        {_VERSION_ORDER}
                        LIMIT 1
                        """,
                    (longitude, latitude),
                )
                row = await cur.fetchone()
                if row:
                    parcel = self._parcel_from_row(row, include_geometry)

            resolved_smp = parcel["smp"] if parcel else smp
            urban_rules: list[dict[str, Any]] = []
            land_use: list[dict[str, Any]] = []

            if resolved_smp:
                await cur.execute(
                    f"""
                        SELECT
                            upr.id,
                            upr.smp,
                            upr.zona_1,
                            upr.zona_2,
                            upr.uso_1,
                            upr.uso_2,
                            upr.uso_3,
                            upr.cpu_base,
                            upr.cpu_obs,
                            upr.comuna,
                            upr.barrio,
                            upr.source_version_id
                        FROM public.urban_parcel_rules upr
                        LEFT JOIN public.source_versions sv ON sv.id = upr.source_version_id
                        WHERE upr.smp = %s
                        {_VERSION_ORDER}
                        LIMIT 1
                        """,
                    (resolved_smp,),
                )
                row = await cur.fetchone()
                if row:
                    urban_rules.append(
                        {
                            "id": row[0],
                            "smp": row[1],
                            "zona_1": row[2],
                            "zona_2": row[3],
                            "uso_1": row[4],
                            "uso_2": row[5],
                            "uso_3": row[6],
                            "cpu_base": row[7],
                            "cpu_obs": row[8],
                            "comuna": row[9],
                            "barrio": row[10],
                            "source_version_id": row[11],
                        }
                    )

                await cur.execute(
                    f"""
                        SELECT
                            lu.smp,
                            lu.barrio,
                            lu.tipo1,
                            lu.tipo2,
                            lu.estado,
                            lu.pisos,
                            lu.gp_q,
                            lu.obs,
                            lu.calle,
                            lu.puerta,
                            lu.unificado,
                            lu.smp_idem,
                            lu.anio,
                            lu.source_version_id
                        FROM public.land_use_observations lu
                        LEFT JOIN public.source_versions sv ON sv.id = lu.source_version_id
                        WHERE lu.smp = %s
                        {_VERSION_ORDER}, lu.anio DESC NULLS LAST, lu.id DESC
                        LIMIT %s
                        """,
                    (resolved_smp, settings.territory_land_use_limit),
                )
                for row in await cur.fetchall():
                    land_use.append(
                        {
                            "smp": row[0],
                            "barrio": row[1],
                            "tipo1": row[2],
                            "tipo2": row[3],
                            "estado": row[4],
                            "pisos": row[5],
                            "gp_q": row[6],
                            "obs": row[7],
                            "calle": row[8],
                            "puerta": row[9],
                            "unificado": row[10],
                            "smp_idem": row[11],
                            "anio": row[12],
                            "source_version_id": row[13],
                        }
                    )

        return {
            "parcel": parcel,
            "smp": resolved_smp,
            "urban_rules": urban_rules,
            "land_use": land_use,
        }

    @staticmethod
    def _parcel_from_row(row: tuple[Any, ...], include_geometry: bool) -> dict[str, Any]:
        geometry = None
        if include_geometry and row[2]:
            try:
                geometry = json.loads(row[2])
            except (TypeError, json.JSONDecodeError) as exc:
                raise ValueError("La geometría de la parcela no es GeoJSON válido.") from exc

        return {
            "smp": row[0],
            "source_version_id": row[1],
            "geometry": geometry,
        }
