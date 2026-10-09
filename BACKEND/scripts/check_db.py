"""Audita que la base implemente el contrato del schema MVP definitivo."""

from __future__ import annotations

import asyncio
import sys
import selectors
from collections import defaultdict

from psycopg import AsyncConnection

from app.core.config import settings

EXPECTED_TABLES = {
    "sources",
    "source_versions",
    "source_resources",
    "comunas",
    "barrios",
    "parcels",
    "urban_parcel_rules",
    "parcel_special_districts",
    "land_use_observations",
    "geocoding_cache",
    "activities",
    "activity_aliases",
    "activity_use_rules",
    "procedures",
    "activity_procedures",
    "procedure_rules",
    "procedure_requirements",
    "procedure_documents",
    "procedure_steps",
    "ai_models",
    "documents",
    "document_chunks",
    "query_runs",
    "query_evidence",
}

EXPECTED_COLUMNS = {
    "parcels": {"id", "smp", "partida_ma", "barrio_id", "geometry", "source_version_id"},
    "urban_parcel_rules": {
        "id", "parcel_id", "source_version_id", "uso_1", "uso_2", "uso_3"
    },
    "parcel_special_districts": {
        "id", "parcel_id", "source_version_id", "group_code", "special_code"
    },
    "land_use_observations": {
        "id", "source_record_id", "parcel_id", "source_version_id", "tipo1", "tipo2",
        "estado", "pisos", "obs", "anio", "geometry"
    },
    "geocoding_cache": {
        "id", "query_key", "input_address", "normalized_street", "street_code", "height",
        "latitude", "longitude", "smp", "resolved_parcel_id", "response_json", "fetched_at",
        "expires_at", "source_version_id"
    },
    "document_chunks": {
        "id", "document_id", "chunk_index", "content", "heading_path", "page_from",
        "page_to", "embedding", "embedding_model_id", "embedded_at", "embedding_status",
        "embedding_claimed_at", "embedding_claim_token", "embedding_attempts", "embedding_error"
    },
}

FORBIDDEN_LEGACY_COLUMNS = {
    "parcels": {"seccion", "manzana", "parcela", "barrio", "comuna", "attributes"},
    "urban_parcel_rules": {
        "smp", "seccion", "manzana", "parcela", "barrio", "comuna", "raw", "zona_1",
        "zona_2", "cpu_base", "cpu_obs", "uni_edif_1", "uni_edif_2", "uni_edif_3", "uni_edif_4",
    },
    "land_use_observations": {"smp", "barrio", "calle", "puerta", "smp_idem", "gp_q", "unificado"},
    "document_chunks": {"metadata", "content_tsv"},
}


def main() -> int:
    return asyncio.run(
        _main(),
        loop_factory=lambda: asyncio.SelectorEventLoop(
            selectors.SelectSelector()
        ),
    )


async def _main() -> int:
    errors: list[str] = []
    async with await AsyncConnection.connect(settings.database_url) as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                """
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public'
                """
            )
            tables = {row[0] for row in await cur.fetchall()}

            missing_tables = sorted(EXPECTED_TABLES - tables)
            if missing_tables:
                errors.append(f"Tablas faltantes: {missing_tables}")

            await cur.execute(
                """
                SELECT table_name, column_name
                FROM information_schema.columns
                WHERE table_schema = 'public'
                """
            )
            columns_by_table: dict[str, set[str]] = defaultdict(set)
            for table, column in await cur.fetchall():
                columns_by_table[table].add(column)

            for table, expected in EXPECTED_COLUMNS.items():
                missing = sorted(expected - columns_by_table[table])
                if missing:
                    errors.append(f"Columnas faltantes en {table}: {missing}")

            for table, forbidden in FORBIDDEN_LEGACY_COLUMNS.items():
                present = sorted(forbidden & columns_by_table[table])
                if present:
                    errors.append(f"Columnas legacy todavía presentes en {table}: {present}")

            await cur.execute(
                "SELECT extname FROM pg_extension WHERE extname IN ('postgis','vector','unaccent','pgcrypto')"
            )
            extensions = {row[0] for row in await cur.fetchall()}
            missing_extensions = sorted({"postgis", "vector", "unaccent", "pgcrypto"} - extensions)
            if missing_extensions:
                errors.append(f"Extensiones faltantes: {missing_extensions}")

            await cur.execute(
                "SELECT format_type(a.atttypid, a.atttypmod) FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relname='document_chunks' AND a.attname='embedding' AND a.attnum>0"
            )
            embedding_type = (await cur.fetchone() or [None])[0]
            if embedding_type != "halfvec(1024)":
                errors.append(f"Tipo de embedding inesperado: {embedding_type!r}; esperado halfvec(1024)")

            await cur.execute(
                """
                SELECT COUNT(*)
                FROM sources s
                LEFT JOIN source_versions sv
                  ON sv.source_id = s.id
                 AND sv.status = 'active'
                WHERE s.code = 'usig'
                  AND sv.id IS NULL
                """
            )
            usig_without_active = (await cur.fetchone() or [0])[0]
            if usig_without_active:
                errors.append("USIG no tiene source_version activa")

            await cur.execute("SELECT COUNT(*) FROM activities")
            activity_count = (await cur.fetchone() or [0])[0]
            await cur.execute("SELECT COUNT(*) FROM parcels")
            parcel_count = (await cur.fetchone() or [0])[0]
            await cur.execute("SELECT COUNT(*) FROM urban_parcel_rules")
            urban_rule_count = (await cur.fetchone() or [0])[0]
            await cur.execute("SELECT COUNT(*) FROM activity_use_rules")
            activity_rule_count = (await cur.fetchone() or [0])[0]
            await cur.execute("SELECT COUNT(*) FROM document_chunks")
            chunk_count = (await cur.fetchone() or [0])[0]

    print(f"Actividades: {activity_count}")
    print(f"Parcelas: {parcel_count}")
    print(f"Reglas territoriales: {urban_rule_count}")
    print(f"Reglas de usos: {activity_rule_count}")
    print(f"Chunks documentales: {chunk_count}")

    if errors:
        print("DB INCOMPLETA:")
        for error in errors:
            print(f"- {error}")
        return 1

    print("DB OK: schema MVP definitivo compatible.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
