"""Recupera procedimientos vigentes asociados a una actividad."""

from typing import Any

from app.core.database import connection


class ProcedureRepository:
    async def for_activity(self, activity_id: int) -> list[dict[str, Any]]:
        async with connection() as conn, conn.cursor() as cur:
                await cur.execute(
                    """
                    WITH ranked AS (
                        SELECT ap.id AS activity_procedure_id,
                               ap.activity_id, ap.procedure_id, ap.source_version_id,
                               ap.priority, ap.notes,
                               ROW_NUMBER() OVER (
                                   PARTITION BY ap.activity_id, ap.procedure_id
                                   ORDER BY (sv.status = 'active') DESC,
                                            COALESCE(sv.effective_from, sv.published_at) DESC NULLS LAST,
                                            sv.id DESC
                               ) AS rn
                        FROM public.activity_procedures ap
                        JOIN public.source_versions sv ON sv.id = ap.source_version_id
                        WHERE ap.activity_id = %s
                          AND sv.status IN ('active', 'ingested')
                    )
                    SELECT r.activity_procedure_id, p.id, p.code, p.name, p.description,
                           r.priority, r.notes, r.source_version_id
                    FROM ranked r
                    JOIN public.procedures p ON p.id = r.procedure_id
                    WHERE r.rn = 1
                    ORDER BY r.priority, p.name
                    """,
                    (activity_id,),
                )
                procedures = [
                    {
                        "id": r[1],
                        "code": r[2],
                        "name": r[3],
                        "description": r[4],
                        "priority": r[5],
                        "notes": r[6],
                        "source_version_id": r[7],
                        "requisitos": [],
                        "documentos": [],
                        "pasos": [],
                        "reglas": [],
                    }
                    for r in await cur.fetchall()
                ]
                if not procedures:
                    return []

                procedure_ids = [item["id"] for item in procedures]
                await cur.execute(
                    """
                    SELECT procedure_id, requirement_code, title, description,
                           conditional, conditions, source_version_id
                    FROM public.procedure_requirements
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
                    FROM public.procedure_documents
                    WHERE procedure_id = ANY(%s)
                    ORDER BY procedure_id, id
                    """,
                    (procedure_ids,),
                )
                documents = await cur.fetchall()

                await cur.execute(
                    """
                    SELECT procedure_id, step_order, title, description, source_version_id
                    FROM public.procedure_steps
                    WHERE procedure_id = ANY(%s)
                    ORDER BY procedure_id, step_order
                    """,
                    (procedure_ids,),
                )
                steps = await cur.fetchall()

                await cur.execute(
                    """
                    SELECT COALESCE(pr.procedure_id, ap.procedure_id) AS procedure_id,
                           pr.rule_type, pr.priority, pr.min_surface_m2, pr.max_surface_m2,
                           pr.conditions, pr.rationale, pr.active, pr.source_version_id
                    FROM public.procedure_rules pr
                    LEFT JOIN public.activity_procedures ap ON ap.id = pr.activity_procedure_id
                    WHERE COALESCE(pr.procedure_id, ap.procedure_id) = ANY(%s)
                      AND pr.active = TRUE
                    ORDER BY 1, pr.priority, pr.id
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
                    "rule_type": row[1],
                    "priority": row[2],
                    "min_surface_m2": row[3],
                    "max_surface_m2": row[4],
                    "conditions": row[5] or {},
                    "rationale": row[6],
                    "active": row[7],
                    "source_version_id": row[8],
                }
            )
        return procedures
