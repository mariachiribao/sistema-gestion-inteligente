"""Recupera procedimientos y condiciones asociados a una actividad."""

from typing import Any

from app.core.database import connection


class ProcedureRepository:
    async def for_activity(self, activity_id: int) -> list[dict[str, Any]]:
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                WITH ranked AS (
                    SELECT
                        ap.id AS activity_procedure_id,
                        ap.activity_id,
                        ap.procedure_id,
                        ap.source_version_id,
                        ap.priority,
                        ROW_NUMBER() OVER (
                            PARTITION BY ap.activity_id, ap.procedure_id
                            ORDER BY
                                (sv.status = 'active') DESC,
                                COALESCE(sv.effective_from, sv.published_at) DESC NULLS LAST,
                                sv.id DESC
                        ) AS rn
                    FROM activity_procedures ap
                    JOIN source_versions sv ON sv.id = ap.source_version_id
                    WHERE ap.activity_id = %s
                      AND sv.status IN ('active', 'ingested')
                )
                SELECT
                    r.activity_procedure_id,
                    p.id,
                    p.code,
                    p.name,
                    p.description,
                    r.priority,
                    r.source_version_id
                FROM ranked r
                JOIN procedures p ON p.id = r.procedure_id
                WHERE r.rn = 1
                ORDER BY r.priority, p.name
                """,
                (activity_id,),
            )
            procedures = [
                {
                    "activity_procedure_id": row[0],
                    "id": row[1],
                    "code": row[2],
                    "name": row[3],
                    "description": row[4],
                    "priority": row[5],
                    "source_version_id": row[6],
                    "requisitos": [],
                    "documentos": [],
                    "pasos": [],
                    "reglas": [],
                }
                for row in await cur.fetchall()
            ]
            if not procedures:
                return []

            procedure_ids = [item["id"] for item in procedures]

            await cur.execute(
                """
                SELECT procedure_id, requirement_code, title, description,
                       conditional, conditions, source_version_id
                FROM procedure_requirements
                WHERE procedure_id = ANY(%s)
                ORDER BY procedure_id, id
                """,
                (procedure_ids,),
            )
            requirements = await cur.fetchall()

            await cur.execute(
                """
                SELECT procedure_id, document_code, title, description,
                       conditional, conditions, source_version_id
                FROM procedure_documents
                WHERE procedure_id = ANY(%s)
                ORDER BY procedure_id, id
                """,
                (procedure_ids,),
            )
            documents = await cur.fetchall()

            await cur.execute(
                """
                SELECT procedure_id, step_order, title, description, source_version_id
                FROM procedure_steps
                WHERE procedure_id = ANY(%s)
                ORDER BY procedure_id, step_order
                """,
                (procedure_ids,),
            )
            steps = await cur.fetchall()

            await cur.execute(
                """
                SELECT
                    ap.procedure_id,
                    pr.id,
                    pr.rule_type,
                    pr.priority,
                    pr.min_surface_m2,
                    pr.max_surface_m2,
                    pr.conditions,
                    pr.rationale,
                    pr.active,
                    pr.source_version_id
                FROM procedure_rules pr
                JOIN activity_procedures ap
                  ON ap.id = pr.activity_procedure_id
                WHERE ap.procedure_id = ANY(%s)
                  AND pr.active = TRUE
                ORDER BY ap.procedure_id, pr.priority, pr.id
                """,
                (procedure_ids,),
            )
            rules = await cur.fetchall()

        by_id = {item["id"]: item for item in procedures}
        for row in requirements:
            by_id[row[0]]["requisitos"].append(
                {
                    "code": row[1],
                    "title": row[2],
                    "description": row[3],
                    "conditional": row[4],
                    "conditions": row[5] or {},
                    "source_version_id": row[6],
                }
            )
        for row in documents:
            by_id[row[0]]["documentos"].append(
                {
                    "code": row[1],
                    "title": row[2],
                    "description": row[3],
                    "conditional": row[4],
                    "conditions": row[5] or {},
                    "source_version_id": row[6],
                }
            )
        for row in steps:
            by_id[row[0]]["pasos"].append(
                {
                    "order": row[1],
                    "title": row[2],
                    "description": row[3],
                    "source_version_id": row[4],
                }
            )
        for row in rules:
            by_id[row[0]]["reglas"].append(
                {
                    "id": row[1],
                    "rule_type": row[2],
                    "priority": row[3],
                    "min_surface_m2": row[4],
                    "max_surface_m2": row[5],
                    "conditions": row[6] or {},
                    "rationale": row[7],
                    "active": row[8],
                    "source_version_id": row[9],
                }
            )
        return procedures
