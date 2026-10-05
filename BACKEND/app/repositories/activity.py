"""Resuelve una actividad del catálogo a partir de su alias normalizado."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from app.core.database import connection


def normalize_activity(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.casefold())
    value = "".join(char for char in value if not unicodedata.combining(char))
    value = re.sub(r"[^\w\s]", " ", value, flags=re.UNICODE)
    return " ".join(value.split())


class ActivityRepository:
    async def resolve(self, value: str) -> dict[str, Any] | None:
        normalized = normalize_activity(value)

        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                SELECT
                    a.id,
                    a.code,
                    a.name,
                    a.category,
                    a.mapping_status,
                    a.source_version_id,
                    aa.source_version_id
                FROM public.activity_aliases aa
                JOIN public.activities a ON a.id = aa.activity_id
                WHERE aa.normalized_alias = %s
                  AND aa.status <> 'deprecated'
                  AND a.mapping_status <> 'deprecated'
                ORDER BY
                    (aa.status = 'official') DESC,
                    (a.mapping_status = 'official') DESC,
                    a.id
                LIMIT 1
                """,
                (normalized,),
            )
            row = await cur.fetchone()
            if row:
                return self._to_dict(row)

            await cur.execute(
                """
                SELECT
                    a.id,
                    a.code,
                    a.name,
                    a.category,
                    a.mapping_status,
                    a.source_version_id,
                    NULL::BIGINT
                FROM public.activities a
                WHERE extensions.unaccent(lower(a.name)) = extensions.unaccent(lower(%s))
                  AND a.mapping_status <> 'deprecated'
                ORDER BY (a.mapping_status = 'official') DESC, a.id
                LIMIT 1
                """,
                (value.strip(),),
            )
            row = await cur.fetchone()
            return self._to_dict(row) if row else None

    @staticmethod
    def _to_dict(row: tuple[Any, ...]) -> dict[str, Any]:
        return {
            "id": row[0],
            "code": row[1],
            "name": row[2],
            "category": row[3],
            "mapping_status": row[4],
            "source_version_id": row[5],
            "alias_source_version_id": row[6],
        }
