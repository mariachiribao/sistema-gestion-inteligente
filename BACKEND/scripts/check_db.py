"""Smoke check de PostgreSQL/Supabase, PostGIS y pgvector para el MVP."""

from __future__ import annotations

import psycopg

from app.core.config import settings

REQUIRED_EXTENSIONS = {"postgis", "vector", "pg_trgm", "pgcrypto", "unaccent"}
REQUIRED_TABLES = {
    "sources",
    "source_versions",
    "source_resources",
    "ai_models",
    "geocoding_cache",
    "parcels",
    "urban_parcel_rules",
    "land_use_observations",
    "activities",
    "activity_aliases",
    "procedures",
    "activity_procedures",
    "procedure_rules",
    "procedure_requirements",
    "procedure_documents",
    "procedure_steps",
    "documents",
    "document_chunks",
    "query_runs",
    "query_evidence",
}

REQUIRED_COLUMNS = {
    "geocoding_cache": {"source_version_id"},
    "urban_parcel_rules": {"zona_1", "zona_2", "uso_1", "uso_2", "uso_3", "cpu_base", "cpu_obs"},
    "document_chunks": {
        "embedding_status",
        "embedding_claimed_at",
        "embedding_claim_token",
        "embedding_attempts",
        "embedding_error",
    },
    "query_evidence": {"source_version_id"},
}



def main() -> None:
    with psycopg.connect(settings.require_database_url()) as conn:
        database, version = conn.execute(
            "SELECT current_database(), version()"
        ).fetchone()

        extensions = {
            name for (name,) in conn.execute(
                "SELECT extname FROM pg_extension"
            ).fetchall()
        }

        tables = {
            name for (name,) in conn.execute(
                """
                SELECT tablename
                FROM pg_tables
                WHERE schemaname = 'public'
                """
            ).fetchall()
        }

        column_rows = conn.execute(
            """
            SELECT table_name, column_name
            FROM information_schema.columns
            WHERE table_schema = 'public'
            """
        ).fetchall()
        columns_by_table: dict[str, set[str]] = {}
        for table_name, column_name in column_rows:
            columns_by_table.setdefault(table_name, set()).add(column_name)

        models = conn.execute(
            """
            SELECT provider, model_name, model_type, dimension, is_active
            FROM public.ai_models
            ORDER BY id
            """
        ).fetchall()

        activity_count = conn.execute(
            "SELECT COUNT(*) FROM public.activities"
        ).fetchone()[0]

        source_versions = conn.execute(
            """
            SELECT s.code, sv.id, sv.version_label, sv.status
            FROM public.source_versions sv
            JOIN public.sources s ON s.id = sv.source_id
            ORDER BY sv.id
            """
        ).fetchall()

        embedding_row = conn.execute(
            """
            SELECT format_type(a.atttypid, a.atttypmod)
            FROM pg_attribute a
            JOIN pg_class c ON c.oid = a.attrelid
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public'
              AND c.relname = 'document_chunks'
              AND a.attname = 'embedding'
              AND NOT a.attisdropped
            """
        ).fetchone()
        embedding_type = embedding_row[0] if embedding_row else None

        required_seed_checks = {
            "source_usig": conn.execute(
                "SELECT EXISTS (SELECT 1 FROM public.sources WHERE code='usig')"
            ).fetchone()[0],
            "activity_1_5": conn.execute(
                "SELECT EXISTS (SELECT 1 FROM public.activities WHERE code='1.5')"
            ).fetchone()[0],
            "alias_cafeteria": conn.execute(
                "SELECT EXISTS (SELECT 1 FROM public.activity_aliases WHERE normalized_alias='cafeteria')"
            ).fetchone()[0],
            "embedding_model": conn.execute(
                """SELECT EXISTS (
                       SELECT 1 FROM public.ai_models
                       WHERE provider='ollama' AND model_name='bge-m3'
                         AND model_type='embedding' AND dimension=%s AND is_active
                   )""",
                (settings.embedding_dimension,),
            ).fetchone()[0],
        }

    missing_extensions = REQUIRED_EXTENSIONS - extensions
    missing_tables = REQUIRED_TABLES - tables
    missing_columns = {
        table: sorted(columns - columns_by_table.get(table, set()))
        for table, columns in REQUIRED_COLUMNS.items()
        if columns - columns_by_table.get(table, set())
    }

    print(f"Database: {database}")
    print(f"PostgreSQL: {version.split(',')[0]}")
    print(f"Extensiones presentes: {sorted(extensions & REQUIRED_EXTENSIONS)}")
    print(f"Tablas requeridas: {len(REQUIRED_TABLES)}")
    print(f"Actividades catalogadas: {activity_count}")
    print("Source versions:")
    for source_version in source_versions:
        print(f"  - {source_version}")
    print(f"Tipo de embedding en DB: {embedding_type}")
    print("Modelos:")
    for model in models:
        print(f"  - {model}")

    expected_vector_type = f"vector({settings.embedding_dimension})"
    accepted_vector_types = {
        expected_vector_type,
        f"extensions.{expected_vector_type}",
    }
    if embedding_type not in accepted_vector_types:
        raise SystemExit(
            f"DIMENSIÓN DE EMBEDDING INCONSISTENTE: DB={embedding_type}, "
            f"config={expected_vector_type}"
        )

    if missing_extensions or missing_tables or missing_columns:
        raise SystemExit(
            "DB INCOMPLETA. "
            f"Extensiones faltantes={sorted(missing_extensions)}; "
            f"tablas faltantes={sorted(missing_tables)}; "
            f"columnas faltantes={missing_columns}"
        )

    missing_seed_data = [name for name, present in required_seed_checks.items() if not present]
    if missing_seed_data:
        raise SystemExit(f"DATOS BASE DEL MVP FALTANTES: {missing_seed_data}")

    print("DB CHECK: OK")


if __name__ == "__main__":
    main()
