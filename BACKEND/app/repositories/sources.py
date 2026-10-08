"""Recupera metadatos de las versiones de fuentes utilizadas por una consulta."""

from app.core.database import connection


class SourceRepository:
    async def get_versions(self, source_version_ids: set[int]) -> list[dict]:
        ids = sorted(value for value in source_version_ids if value is not None)
        if not ids:
            return []

        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                    SELECT sv.id, s.code, s.name, s.publisher, sv.version_label,
                           sv.status, s.canonical_url
                    FROM public.source_versions sv
                    JOIN public.sources s ON s.id = sv.source_id
                    WHERE sv.id = ANY(%s)
                    ORDER BY sv.id
                    """,
                (ids,),
            )
            rows = await cur.fetchall()

        return [
            {
                "source_version_id": row[0],
                "code": row[1],
                "name": row[2],
                "publisher": row[3],
                "version": row[4],
                "status": row[5],
                "url": row[6],
            }
            for row in rows
        ]
