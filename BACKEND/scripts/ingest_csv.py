"""
Carga datasets CSV en PostgreSQL utilizando una tabla temporal de staging.

Datasets soportados: rus, urban
"""

import argparse
import csv
import logging
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from psycopg.types.json import Jsonb

from app.core.database import close_sync_pool, open_sync_pool, sync_connection

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DatasetSpec:
    table: str
    key_column: str
    columns: frozenset[str]
    column_casts: dict[str, str]


# Definición de estrategias por dataset
DATASET_SPECS: dict[str, DatasetSpec] = {
    "rus": DatasetSpec(
        table="land_use_observations",
        key_column="OBJECTID",
        columns=frozenset(
            {
                "OBJECTID",
                "SMP",
                "BARRIO",
                "TIPO1",
                "TIPO2",
                "ESTADO",
                "PISOS",
                "GP_Q",
                "OBS",
                "CALLE",
                "PUERTA",
                "UNIFICADO",
                "SMP_IDEM",
                "AÑO",
            }
        ),
        column_casts={"OBJECTID": "bigint", "AÑO": "int"},
    ),
    "urban": DatasetSpec(
        table="urban_parcel_rules",
        key_column="smp",
        columns=frozenset(
            {
                "gid",
                "smp",
                "seccion",
                "manzana",
                "parcela",
                "uni_edif_1",
                "uni_edif_2",
                "uni_edif_3",
                "uni_edif_4",
                "uso_1",
                "uso_2",
                "uso_3",
                "dist_1_grp",
                "dist_1_esp",
                "dist_2_grp",
                "dist_2_esp",
                "dist_3_grp",
                "dist_3_esp",
                "dist_4_grp",
                "dist_4_esp",
                "zona_1",
                "zona_2",
                "anac",
                "ci_digital",
                "rh",
                "lep",
                "ensanche",
                "apertura",
                "catalogado",
                "tipo_mza",
                "rivolta",
                "barrio",
                "comuna",
                "plano_l",
                "plano_l_ob",
                "dist_cpu_1",
                "dist_cpu_2",
                "fot_em_1",
                "fot_em_2",
                "fot_pl_1",
                "fot_pl_2",
                "fot_sl_1",
                "fot_sl_2",
                "cpu_base",
                "ae_fot_bas",
                "cpu_obs",
                "alicuota",
                "inc_uva_21",
                "sm",
                "adps",
                "memo",
                "microcentr",
            }
        ),
        column_casts={
            "uni_edif_1": "numeric",
            "uni_edif_2": "numeric",
            "uni_edif_3": "numeric",
            "uni_edif_4": "numeric",
            "uso_1": "int",
            "uso_2": "int",
            "uso_3": "int",
            "comuna": "int",
            "plano_l": "numeric",
            "alicuota": "numeric",
            "inc_uva_21": "numeric",
        },
    ),
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ingresa datasets CSV a PostgreSQL.")
    parser.add_argument("dataset", choices=tuple(DATASET_SPECS.keys()))
    parser.add_argument("csv", type=Path, help="Archivo CSV de entrada.")
    parser.add_argument("--source-version-id", type=int, required=True)
    return parser.parse_args()


def validate_csv_headers(fieldnames: list[str] | None, expected: frozenset[str]) -> None:
    if not fieldnames:
        raise ValueError("El CSV no contiene headers.")

    duplicates = [col for col, count in Counter(fieldnames).items() if count > 1]
    if duplicates:
        raise ValueError(f"Headers duplicados: {sorted(duplicates)}")

    missing = expected - set(fieldnames)
    if missing:
        raise ValueError(f"Columnas faltantes: {sorted(missing)}")

    extra = set(fieldnames) - expected
    if extra:
        logger.warning("Columnas adicionales que se preservarán en 'raw': %s", sorted(extra))


def load_staging(cur, csv_path: Path, spec: DatasetSpec) -> None:
    """Carga masiva a la tabla staging utilizando COPY FROM STDIN."""
    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        validate_csv_headers(reader.fieldnames, spec.columns)

        with cur.copy("COPY staging_rows(payload) FROM STDIN") as copy:
            for row_num, row in enumerate(reader, start=2):
                if None in row:
                    raise ValueError(
                        f"Fila {row_num}: contiene más valores que columnas en header."
                    )

                # Normalizar strings vacíos a None/NULL
                clean_payload = {k: v.strip() if v and v.strip() else None for k, v in row.items()}
                copy.write_row([Jsonb(clean_payload)])


def validate_duplicates(cur, spec: DatasetSpec) -> None:
    query = f"""
        SELECT payload->>'{spec.key_column}' AS key_val, COUNT(*)
        FROM staging_rows
        WHERE NULLIF(BTRIM(payload->>'{spec.key_column}'), '') IS NOT NULL
        GROUP BY 1 HAVING COUNT(*) > 1 LIMIT 10
    """
    cur.execute(query)
    if duplicates := cur.fetchall():
        raise ValueError(f"Duplicados detectados en clave '{spec.key_column}': {duplicates}")


def execute_upsert(cur, spec: DatasetSpec, source_version_id: int) -> int:
    """Genera e ingresa dinámicamente el SQL de UPSERT según la especificación del dataset."""
    target_cols = []
    select_exprs = []
    update_exprs = []

    # Map normalizado de nombres de columnas de destino (ej: AÑO -> anio)
    col_mapping = {"AÑO": "anio"}

    for col in sorted(spec.columns):
        db_col = col_mapping.get(col, col.lower())
        if db_col == "gid":  # Omitir PKs autogend/secuencias si aplican
            continue

        cast_type = spec.column_casts.get(col, "")
        cast_str = f"::{cast_type}" if cast_type else ""

        target_cols.append(db_col)
        select_exprs.append(f"NULLIF(BTRIM(payload->>'{col}'), ''){cast_str}")

        if db_col != spec.key_column.lower():
            update_exprs.append(f"{db_col} = EXCLUDED.{db_col}")

    # Columnas fijas del sistema
    target_cols.extend(["source_version_id", "raw"])
    select_exprs.extend([f"{source_version_id}", "payload"])
    update_exprs.append("raw = EXCLUDED.raw")

    key_db_col = col_mapping.get(spec.key_column, spec.key_column.lower())

    upsert_sql = f"""
        INSERT INTO {spec.table} ({", ".join(target_cols)})
        SELECT {", ".join(select_exprs)}
        FROM staging_rows
        WHERE NULLIF(BTRIM(payload->>'{spec.key_column}'), '') IS NOT NULL
        ON CONFLICT (source_version_id, {key_db_col})
        DO UPDATE SET {", ".join(update_exprs)};
    """
    cur.execute(upsert_sql)
    return cur.rowcount


def main() -> None:
    args = parse_args()

    if not args.csv.is_file():
        raise ValueError(f"Ruta inválida o no es un archivo: {args.csv}")
    if args.source_version_id <= 0:
        raise ValueError("--source-version-id debe ser mayor que 0.")

    spec = DATASET_SPECS[args.dataset]

    logger.info("Iniciando ingestión. Dataset=%s Archivo=%s", args.dataset, args.csv)
    open_sync_pool()

    try:
        with sync_connection() as conn, conn.cursor() as cur:
            cur.execute("CREATE TEMP TABLE staging_rows (payload jsonb) ON COMMIT DROP;")

            load_staging(cur, args.csv, spec)
            validate_duplicates(cur, spec)

            rows_affected = execute_upsert(cur, spec, args.source_version_id)
            conn.commit()

            logger.info(
                "Ingestión completada con éxito. Filas procesadas/actualizadas: %d",
                rows_affected,
            )

    except Exception:
        logger.exception("Error durante la ingestión del dataset '%s'.", args.dataset)
        raise
    finally:
        close_sync_pool()


if __name__ == "__main__":
    main()
