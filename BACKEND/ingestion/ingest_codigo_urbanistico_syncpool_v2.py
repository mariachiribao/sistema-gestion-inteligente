"""
Ingesta del Código Urbanístico de CABA.

Origen:
    data/codigo_urbanistico.csv

Destino:
    public.urban_parcel_rules
    public.parcel_special_districts

Reglas:
    - SMP identifica la parcela local.
    - SM es un campo independiente provisto por el CSV.
    - SM nunca se deriva de SMP.
    - SMP inexistentes en public.parcels se informan y se ignoran.
    - uso_1/2/3: 0 -> NULL; 1..4 -> SMALLINT.
    - catalogado: 0/1/2 -> SMALLINT.
    - anac/ci_digital/rh/lep/ensanche/apertura: 0/1 -> SMALLINT.
    - La carga es transaccional.
    - --dry-run ejecuta staging y validaciones, pero hace ROLLBACK.
"""

from __future__ import annotations

import argparse
import hashlib
import math
import re
import sys
import unicodedata
from pathlib import Path

import pandas as pd

from app.core.database import (
    close_sync_pool,
    open_sync_pool,
    sync_connection,
)


CSV_ENCODING = "utf-8-sig"
CSV_SEPARATOR = ","

SOURCE_CODE = "codigo_urbanistico"
SOURCE_NAME = "Código Urbanístico"

SMP_RE = re.compile(
    r"^\d{3}-[A-Za-z0-9]+-\d{3}[A-Za-z0-9]*$"
)

USAGE_ALLOWED = {0, 1, 2, 3, 4}
CATALOGADO_ALLOWED = {0, 1, 2}
BINARY_ALLOWED = {0, 1}

CU_COLUMNS = [
    "smp",
    "sm",
    "uso_1",
    "uso_2",
    "uso_3",
    "catalogado",
    "rh",
    "ensanche",
    "apertura",
    "lep",
    "ci_digital",
    "anac",
]

FLAG_COLUMNS = [
    "rh",
    "ensanche",
    "apertura",
    "lep",
    "ci_digital",
    "anac",
]

DISTRICT_COLUMNS = [
    ("dist_1_grp", "dist_1_esp", 1),
    ("dist_2_grp", "dist_2_esp", 2),
    ("dist_3_grp", "dist_3_esp", 3),
    ("dist_4_grp", "dist_4_esp", 4),
]


# ============================================================================
# UTILIDADES
# ============================================================================

def clean_text(value) -> str | None:
    if value is None:
        return None

    if isinstance(value, float) and math.isnan(value):
        return None

    text = str(value).strip()

    if not text:
        return None

    return text


def normalize_smp(value) -> str | None:
    text = clean_text(value)

    if text is None:
        return None

    return text.upper()


def normalize_header(value: str) -> str:
    value = unicodedata.normalize("NFKD", value)

    value = "".join(
        char
        for char in value
        if not unicodedata.combining(char)
    )

    return (
        value.strip()
        .lower()
        .replace(" ", "_")
    )


def resolve_field(df: pd.DataFrame, *names: str) -> str:
    normalized = {
        normalize_header(column): column
        for column in df.columns
    }

    for name in names:
        key = normalize_header(name)

        if key in normalized:
            return normalized[key]

    raise ValueError(
        f"No se encontró ninguna de las columnas esperadas: {names}"
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()

    with path.open("rb") as file:
        for chunk in iter(
            lambda: file.read(1024 * 1024),
            b"",
        ):
            digest.update(chunk)

    return digest.hexdigest()


# ============================================================================
# PARSERS
# ============================================================================

def parse_smallint(
    value,
    name: str,
    allowed: set[int] | None = None,
) -> int | None:

    text = clean_text(value)

    if text is None:
        return None

    try:
        number = float(text)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"{name}: valor inválido: {value!r}"
        ) from exc

    if not number.is_integer():
        raise ValueError(
            f"{name}: valor no entero: {value!r}"
        )

    parsed = int(number)

    if allowed is not None and parsed not in allowed:
        raise ValueError(
            f"{name}: valor fuera de rango: {value!r}. "
            f"Valores permitidos: {sorted(allowed)}"
        )

    return parsed


def parse_usage(value) -> int | None:
    """
    0 -> NULL
    1..4 -> valor SMALLINT
    """

    parsed = parse_smallint(
        value,
        "uso",
        USAGE_ALLOWED,
    )

    if parsed == 0:
        return None

    return parsed


def parse_catalogado(value) -> int:
    """
    0/1/2 -> SMALLINT.
    Vacío -> 0.
    """

    parsed = parse_smallint(
        value,
        "catalogado",
        CATALOGADO_ALLOWED,
    )

    if parsed is None:
        return 0

    return parsed


def parse_binary_flag(
    value,
    name: str,
) -> int:
    """
    Flags:
        0 = no afectada
        1 = afectada

    Se almacenan como SMALLINT.
    """

    parsed = parse_smallint(
        value,
        name,
        BINARY_ALLOWED,
    )

    if parsed is None:
        return 0

    return parsed


# ============================================================================
# IMPORTANTE: CONVERSIÓN FINAL PARA COPY
# ============================================================================

def copy_smallint(value):
    """
    Convierte cualquier valor proveniente de pandas/numpy
    a un int Python real antes de enviarlo mediante COPY.

    Esto evita que pandas convierta:

        3 -> 3.0

    debido a la presencia de NULL/None en la columna.

    PostgreSQL recibe:

        3

    y no:

        "3.0"
    """

    if value is None:
        return None

    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass

    number = float(value)

    if not number.is_integer():
        raise ValueError(
            f"Valor SMALLINT no entero antes de COPY: {value!r}"
        )

    return int(number)


def copy_text(value):
    if value is None:
        return None

    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass

    return str(value)


# ============================================================================
# VALIDACIÓN SOURCE VERSION
# ============================================================================

def validate_source_version(
    conn,
    source_version_id: int,
    local_checksum: str,
) -> None:

    with conn.cursor() as cur:

        cur.execute(
            """
            SELECT
                sv.id,
                s.code,
                s.name,
                sv.version_label,
                sv.checksum_sha256,
                sv.status
            FROM public.source_versions sv
            JOIN public.sources s
              ON s.id = sv.source_id
            WHERE sv.id = %s
            """,
            (source_version_id,),
        )

        row = cur.fetchone()

    if row is None:
        raise ValueError(
            f"No existe source_version_id={source_version_id}"
        )

    (
        version_id,
        source_code,
        source_name,
        version_label,
        db_checksum,
        status,
    ) = row

    if source_code != SOURCE_CODE:
        raise ValueError(
            "La source_version indicada no corresponde a "
            f"{SOURCE_CODE!r}. "
            f"Fuente encontrada: {source_code!r}"
        )

    if db_checksum:
        if db_checksum.lower() != local_checksum.lower():
            raise ValueError(
                "El SHA-256 del CSV no coincide con el registrado "
                "en source_versions.\n"
                f"CSV: {local_checksum}\n"
                f"DB : {db_checksum}"
            )

    print("Source version:")
    print(f"  id:       {version_id}")
    print(f"  code:     {source_code}")
    print(f"  name:     {source_name}")
    print(f"  version:  {version_label}")
    print(f"  status:   {status}")
    print(f"  SHA-256:  {local_checksum}")


# ============================================================================
# VALIDACIÓN DEL ESQUEMA
# ============================================================================

EXPECTED_TYPES = {
    "urban_parcel_rules": {
        "parcel_id": "bigint",
        "source_version_id": "bigint",
        "sm": "text",
        "uso_1": "smallint",
        "uso_2": "smallint",
        "uso_3": "smallint",
        "catalogado": "smallint",
        "rh": "smallint",
        "ensanche": "smallint",
        "apertura": "smallint",
        "lep": "smallint",
        "ci_digital": "smallint",
        "anac": "smallint",
    },
    "parcel_special_districts": {
        "parcel_id": "bigint",
        "source_version_id": "bigint",
        "orden": "smallint",
        "group_code": "text",
        "special_code": "text",
    },
}


def validate_target_schema(conn) -> None:

    problems = []

    with conn.cursor() as cur:

        for table_name, expected_columns in EXPECTED_TYPES.items():

            for column_name, expected_type in expected_columns.items():

                cur.execute(
                    """
                    SELECT data_type
                    FROM information_schema.columns
                    WHERE table_schema = 'public'
                      AND table_name = %s
                      AND column_name = %s
                    """,
                    (
                        table_name,
                        column_name,
                    ),
                )

                row = cur.fetchone()

                if row is None:
                    problems.append(
                        f"{table_name}.{column_name}: "
                        "columna inexistente"
                    )
                    continue

                actual_type = row[0]

                if actual_type != expected_type:
                    problems.append(
                        f"{table_name}.{column_name}: "
                        f"esperado={expected_type}, "
                        f"actual={actual_type}"
                    )

    if problems:
        raise ValueError(
            "Tipos incompatibles en el esquema destino:\n  "
            + "\n  ".join(problems)
        )


# ============================================================================
# CONSTRUCCIÓN DE DATOS
# ============================================================================

def build_data(
    csv_path: Path,
) -> tuple[pd.DataFrame, pd.DataFrame]:

    print("Leyendo CSV...")

    df = pd.read_csv(
        csv_path,
        sep=CSV_SEPARATOR,
        encoding=CSV_ENCODING,
        dtype=object,
        keep_default_na=True,
    )

    print(f"Registros CU: {len(df):,}")
    print(f"Columnas:      {len(df.columns)}")

    smp_column = resolve_field(
        df,
        "smp",
        "smp1",
    )

    sm_column = resolve_field(
        df,
        "sm",
    )

    uso_columns = [
        resolve_field(df, "uso_1"),
        resolve_field(df, "uso_2"),
        resolve_field(df, "uso_3"),
    ]

    catalogado_column = resolve_field(
        df,
        "catalogado",
    )

    flag_source_columns = {
        flag: resolve_field(df, flag)
        for flag in FLAG_COLUMNS
    }

    records = []
    district_records = []

    seen_smp = set()

    diagnostics = {
        "sm_null": 0,
        "catalogado_defaulted": 0,
        "usage_non_null": [0, 0, 0],
        "flags_true": {
            flag: 0
            for flag in FLAG_COLUMNS
        },
        "flags_defaulted": {
            flag: 0
            for flag in FLAG_COLUMNS
        },
        "sm_differences": 0,
    }

    for index, row in df.iterrows():

        smp = normalize_smp(
            row[smp_column]
        )

        if smp is None:
            raise ValueError(
                f"Fila {index + 2}: SMP vacío"
            )

        if smp in seen_smp:
            raise ValueError(
                f"SMP duplicado en CSV: {smp}"
            )

        seen_smp.add(smp)

        # ================================================================
        # SM VIENE DEL CSV.
        # NO SE DERIVA DESDE SMP.
        # ================================================================

        sm = clean_text(
            row[sm_column]
        )

        if sm is None:
            diagnostics["sm_null"] += 1

        # ================================================================
        # USOS
        # ================================================================

        usages = [
            parse_usage(row[column])
            for column in uso_columns
        ]

        for position, value in enumerate(usages):
            if value is not None:
                diagnostics["usage_non_null"][position] += 1

        if (
            usages[1] is not None
            and usages[0] is None
        ):
            raise ValueError(
                f"SMP {smp}: uso_2 informado "
                "pero uso_1 vacío"
            )

        if (
            usages[2] is not None
            and usages[1] is None
        ):
            raise ValueError(
                f"SMP {smp}: uso_3 informado "
                "pero uso_2 vacío"
            )

        # ================================================================
        # CATALOGADO
        # ================================================================

        raw_catalogado = row[catalogado_column]

        parsed_catalogado = parse_catalogado(
            raw_catalogado
        )

        if clean_text(raw_catalogado) is None:
            diagnostics["catalogado_defaulted"] += 1

        # ================================================================
        # FLAGS 0/1
        # ================================================================

        flags = {}

        for flag, column in flag_source_columns.items():

            raw_value = row[column]

            parsed = parse_binary_flag(
                raw_value,
                flag,
            )

            flags[flag] = parsed

            if parsed == 1:
                diagnostics["flags_true"][flag] += 1

            if clean_text(raw_value) is None:
                diagnostics["flags_defaulted"][flag] += 1

        # ================================================================
        # RECORD
        # ================================================================

        records.append(
            {
                "smp": smp,
                "sm": sm,
                "uso_1": usages[0],
                "uso_2": usages[1],
                "uso_3": usages[2],
                "catalogado": parsed_catalogado,
                "rh": flags["rh"],
                "ensanche": flags["ensanche"],
                "apertura": flags["apertura"],
                "lep": flags["lep"],
                "ci_digital": flags["ci_digital"],
                "anac": flags["anac"],
            }
        )

        # ================================================================
        # DISTRITOS ESPECIALES
        # ================================================================

        for (
            group_column,
            special_column,
            order,
        ) in DISTRICT_COLUMNS:

            group_code = clean_text(
                row[
                    resolve_field(
                        df,
                        group_column,
                    )
                ]
            )

            special_code = clean_text(
                row[
                    resolve_field(
                        df,
                        special_column,
                    )
                ]
            )

            if (
                group_code is None
                and special_code is None
            ):
                continue

            if group_code is None:
                raise ValueError(
                    f"SMP {smp}: "
                    f"{special_column} informado "
                    "sin grupo"
                )

            district_records.append(
                {
                    "smp": smp,
                    "orden": order,
                    "group_code": group_code,
                    "special_code": special_code,
                }
            )

    data = pd.DataFrame(
        records,
        columns=CU_COLUMNS,
    )

    districts = pd.DataFrame(
        district_records,
        columns=[
            "smp",
            "orden",
            "group_code",
            "special_code",
        ],
    )

    # ================================================================
    # DIAGNÓSTICOS
    # ================================================================

    print()
    print("Normalización:")
    print(
        f"  Registros CU:             "
        f"{len(data):,}"
    )
    print(
        f"  SMP válidos:              "
        f"{len(seen_smp):,}"
    )
    print(
        f"  SM nulos:                 "
        f"{diagnostics['sm_null']:,}"
    )
    print(
        f"  Catalogado vacío -> 0:    "
        f"{diagnostics['catalogado_defaulted']:,}"
    )

    for position, count in enumerate(
        diagnostics["usage_non_null"],
        start=1,
    ):
        print(
            f"  uso_{position} no nulos:       "
            f"{count:,}"
        )

    for flag in FLAG_COLUMNS:

        print(
            f"  {flag}=1:                  "
            f"{diagnostics['flags_true'][flag]:,}"
        )

        defaulted = diagnostics[
            "flags_defaulted"
        ][flag]

        if defaulted:
            print(
                f"    vacíos -> 0:             "
                f"{defaulted:,}"
            )

    # ================================================================
    # DIAGNÓSTICO SM
    # ================================================================

    for record in records:

        sm = record["sm"]
        smp = record["smp"]

        if sm is None:
            continue

        smp_prefix = "-".join(
            smp.split("-")[:2]
        )

        if sm != smp_prefix:
            diagnostics["sm_differences"] += 1

    print(
        "  SM diferencias diagnóstico: "
        f"{diagnostics['sm_differences']:,}"
    )

    print()
    print(
        f"Distritos especiales detectados: "
        f"{len(districts):,}"
    )

    return data, districts


# ============================================================================
# STAGING
# ============================================================================

def create_staging_tables(conn) -> None:

    with conn.cursor() as cur:

        cur.execute(
            """
            CREATE TEMP TABLE _stg_cu (
                smp text NOT NULL,
                sm text,
                uso_1 smallint,
                uso_2 smallint,
                uso_3 smallint,
                catalogado smallint NOT NULL,
                rh smallint NOT NULL,
                ensanche smallint NOT NULL,
                apertura smallint NOT NULL,
                lep smallint NOT NULL,
                ci_digital smallint NOT NULL,
                anac smallint NOT NULL
            ) ON COMMIT DROP
            """
        )

        cur.execute(
            """
            CREATE TEMP TABLE _stg_districts (
                smp text NOT NULL,
                orden smallint NOT NULL,
                group_code text NOT NULL,
                special_code text
            ) ON COMMIT DROP
            """
        )


def copy_cu_to_staging(
    conn,
    data: pd.DataFrame,
) -> None:

    copy_sql = """
        COPY _stg_cu (
            smp,
            sm,
            uso_1,
            uso_2,
            uso_3,
            catalogado,
            rh,
            ensanche,
            apertura,
            lep,
            ci_digital,
            anac
        )
        FROM STDIN
    """

    with conn.cursor() as cur:

        with cur.copy(copy_sql) as copy:

            for row in data.itertuples(
                index=False
            ):

                # ========================================================
                # CLAVE DE LA CORRECCIÓN
                #
                # pandas puede entregar:
                #
                #     3.0
                #
                # aunque conceptualmente sea:
                #
                #     3
                #
                # copy_smallint() fuerza el tipo Python int.
                # ========================================================

                copy.write_row(
                    (
                        copy_text(row.smp),
                        copy_text(row.sm),

                        copy_smallint(row.uso_1),
                        copy_smallint(row.uso_2),
                        copy_smallint(row.uso_3),

                        copy_smallint(
                            row.catalogado
                        ),

                        copy_smallint(row.rh),
                        copy_smallint(
                            row.ensanche
                        ),
                        copy_smallint(
                            row.apertura
                        ),
                        copy_smallint(row.lep),
                        copy_smallint(
                            row.ci_digital
                        ),
                        copy_smallint(row.anac),
                    )
                )


def copy_districts_to_staging(
    conn,
    districts: pd.DataFrame,
) -> None:

    copy_sql = """
        COPY _stg_districts (
            smp,
            orden,
            group_code,
            special_code
        )
        FROM STDIN
    """

    with conn.cursor() as cur:

        with cur.copy(copy_sql) as copy:

            for row in districts.itertuples(
                index=False
            ):

                copy.write_row(
                    (
                        copy_text(row.smp),
                        copy_smallint(row.orden),
                        copy_text(row.group_code),
                        copy_text(row.special_code),
                    )
                )


# ============================================================================
# ORPHANS
# ============================================================================

def report_orphans(conn) -> int:

    with conn.cursor() as cur:

        cur.execute(
            """
            SELECT COUNT(*)
            FROM _stg_cu stg
            LEFT JOIN public.parcels p
              ON p.smp = stg.smp
            WHERE p.id IS NULL
            """
        )

        count = cur.fetchone()[0]

    print(
        f"SMP inexistentes en public.parcels: "
        f"{count:,}"
    )

    if count:

        with conn.cursor() as cur:

            cur.execute(
                """
                SELECT stg.smp
                FROM _stg_cu stg
                LEFT JOIN public.parcels p
                  ON p.smp = stg.smp
                WHERE p.id IS NULL
                ORDER BY stg.smp
                LIMIT 20
                """
            )

            examples = [
                row[0]
                for row in cur.fetchall()
            ]

        print(
            "Ejemplos de SMP ignorados:"
        )

        for smp in examples:
            print(f"  - {smp}")

    return count


# ============================================================================
# CARGA urban_parcel_rules
# ============================================================================

def load_urban_parcel_rules(
    conn,
    source_version_id: int,
) -> int:

    with conn.cursor() as cur:

        cur.execute(
            """
            INSERT INTO public.urban_parcel_rules (
                parcel_id,
                source_version_id,
                sm,
                uso_1,
                uso_2,
                uso_3,
                catalogado,
                rh,
                ensanche,
                apertura,
                lep,
                ci_digital,
                anac
            )
            SELECT
                p.id,
                %s,
                stg.sm,
                stg.uso_1,
                stg.uso_2,
                stg.uso_3,
                stg.catalogado,
                stg.rh,
                stg.ensanche,
                stg.apertura,
                stg.lep,
                stg.ci_digital,
                stg.anac
            FROM _stg_cu stg
            JOIN public.parcels p
              ON p.smp = stg.smp

            ON CONFLICT (
                parcel_id,
                source_version_id
            )

            DO UPDATE SET
                sm = EXCLUDED.sm,
                uso_1 = EXCLUDED.uso_1,
                uso_2 = EXCLUDED.uso_2,
                uso_3 = EXCLUDED.uso_3,
                catalogado = EXCLUDED.catalogado,
                rh = EXCLUDED.rh,
                ensanche = EXCLUDED.ensanche,
                apertura = EXCLUDED.apertura,
                lep = EXCLUDED.lep,
                ci_digital = EXCLUDED.ci_digital,
                anac = EXCLUDED.anac
            """,
            (source_version_id,),
        )

        return cur.rowcount


# ============================================================================
# CARGA DISTRITOS ESPECIALES
# ============================================================================

def load_special_districts(
    conn,
    source_version_id: int,
) -> None:

    with conn.cursor() as cur:

        # Elimina datos anteriores de esta misma
        # source_version para los registros involucrados.
        cur.execute(
            """
            DELETE FROM public.parcel_special_districts d
            USING public.parcels p,
                  _stg_districts stg
            WHERE d.parcel_id = p.id
              AND p.smp = stg.smp
              AND d.source_version_id = %s
            """,
            (source_version_id,),
        )

        cur.execute(
            """
            INSERT INTO public.parcel_special_districts (
                parcel_id,
                source_version_id,
                orden,
                group_code,
                special_code
            )
            SELECT
                p.id,
                %s,
                stg.orden,
                stg.group_code,
                stg.special_code
            FROM _stg_districts stg
            JOIN public.parcels p
              ON p.smp = stg.smp

            ON CONFLICT (
                parcel_id,
                source_version_id,
                orden
            )

            DO UPDATE SET
                group_code = EXCLUDED.group_code,
                special_code = EXCLUDED.special_code
            """,
            (source_version_id,),
        )


# ============================================================================
# VALIDACIÓN POST-CARGA
# ============================================================================

def validate_loaded_data(
    conn,
    source_version_id: int,
) -> None:

    with conn.cursor() as cur:

        # ------------------------------------------------------------
        # Cantidad de reglas
        # ------------------------------------------------------------

        cur.execute(
            """
            SELECT COUNT(*)
            FROM _stg_cu stg
            JOIN public.parcels p
              ON p.smp = stg.smp
            """
        )

        expected_rules = cur.fetchone()[0]

        cur.execute(
            """
            SELECT COUNT(*)
            FROM public.urban_parcel_rules
            WHERE source_version_id = %s
            """,
            (source_version_id,),
        )

        actual_rules = cur.fetchone()[0]

        if actual_rules != expected_rules:
            raise RuntimeError(
                "Cantidad inesperada de "
                "urban_parcel_rules: "
                f"esperado={expected_rules}, "
                f"actual={actual_rules}"
            )

        # ------------------------------------------------------------
        # Dominios
        # ------------------------------------------------------------

        cur.execute(
            """
            SELECT COUNT(*)
            FROM public.urban_parcel_rules
            WHERE source_version_id = %s
              AND (
                    rh NOT IN (0, 1)
                 OR ensanche NOT IN (0, 1)
                 OR apertura NOT IN (0, 1)
                 OR lep NOT IN (0, 1)
                 OR ci_digital NOT IN (0, 1)
                 OR anac NOT IN (0, 1)
                 OR catalogado NOT IN (0, 1, 2)
              )
            """,
            (source_version_id,),
        )

        invalid_values = cur.fetchone()[0]

        if invalid_values:
            raise RuntimeError(
                "Se encontraron valores fuera de dominio "
                f"en urban_parcel_rules: {invalid_values}"
            )

        # ------------------------------------------------------------
        # Jerarquía de usos
        # ------------------------------------------------------------

        cur.execute(
            """
            SELECT COUNT(*)
            FROM public.urban_parcel_rules
            WHERE source_version_id = %s
              AND (
                    (
                        uso_2 IS NOT NULL
                        AND uso_1 IS NULL
                    )
                    OR
                    (
                        uso_3 IS NOT NULL
                        AND uso_2 IS NULL
                    )
              )
            """,
            (source_version_id,),
        )

        invalid_usage_hierarchy = cur.fetchone()[0]

        if invalid_usage_hierarchy:
            raise RuntimeError(
                "Se encontraron usos con "
                "jerarquía inválida: "
                f"{invalid_usage_hierarchy}"
            )

    print()
    print("Validación posterior: OK")
    print(
        f"  urban_parcel_rules: "
        f"{actual_rules:,} registros"
    )


# ============================================================================
# RUN
# ============================================================================

def run(
    csv_path: Path,
    source_version_id: int,
    dry_run: bool,
) -> None:

    if not csv_path.exists():
        raise FileNotFoundError(
            f"No existe el archivo: {csv_path}"
        )

    print("=" * 70)
    print("INGESTA CÓDIGO URBANÍSTICO")
    print("=" * 70)

    print(f"CSV:              {csv_path}")
    print(
        f"Source version:   "
        f"{source_version_id}"
    )
    print(f"Dry run:          {dry_run}")
    print()

    checksum = sha256_file(
        csv_path
    )

    print(
        f"SHA-256: {checksum}"
    )
    print()

    data, districts = build_data(
        csv_path
    )

    open_sync_pool()

    try:

        with sync_connection() as conn:

            try:

                validate_source_version(
                    conn,
                    source_version_id,
                    checksum,
                )

                print()
                print(
                    "Validando esquema destino..."
                )

                validate_target_schema(
                    conn
                )

                print(
                    "Esquema destino: OK"
                )

                print()
                print(
                    "Creando tablas temporales..."
                )

                create_staging_tables(
                    conn
                )

                print(
                    "Copiando CU a staging..."
                )

                copy_cu_to_staging(
                    conn,
                    data,
                )

                print(
                    f"  OK: {len(data):,} registros"
                )

                print(
                    "Copiando distritos a staging..."
                )

                copy_districts_to_staging(
                    conn,
                    districts,
                )

                print(
                    f"  OK: {len(districts):,} registros"
                )

                print()

                orphan_count = report_orphans(
                    conn
                )

                print()
                print(
                    "Cargando urban_parcel_rules..."
                )

                loaded_rules = (
                    load_urban_parcel_rules(
                        conn,
                        source_version_id,
                    )
                )

                print(
                    f"  Registros afectados: "
                    f"{loaded_rules:,}"
                )

                print()
                print(
                    "Cargando "
                    "parcel_special_districts..."
                )

                load_special_districts(
                    conn,
                    source_version_id,
                )

                print("  OK")

                print()
                print(
                    "Ejecutando validaciones..."
                )

                validate_loaded_data(
                    conn,
                    source_version_id,
                )

                # ========================================================
                # DRY RUN
                # ========================================================

                if dry_run:

                    print()
                    print("=" * 70)
                    print(
                        "DRY-RUN: ROLLBACK"
                    )
                    print("=" * 70)
                    print(
                        "No se confirmó ninguna "
                        "modificación en la BD."
                    )

                    conn.rollback()

                # ========================================================
                # CARGA REAL
                # ========================================================

                else:

                    conn.commit()

                    print()
                    print("=" * 70)
                    print(
                        "INGESTA COMPLETADA"
                    )
                    print("=" * 70)

                    print(
                        f"urban_parcel_rules: "
                        f"{loaded_rules:,}"
                    )

                    print(
                        f"SMP huérfanos ignorados: "
                        f"{orphan_count:,}"
                    )

                    print(
                        f"Distritos especiales: "
                        f"{len(districts):,}"
                    )

            except Exception:
                conn.rollback()
                raise

    finally:
        close_sync_pool()


# ============================================================================
# CLI
# ============================================================================

def main() -> int:

    parser = argparse.ArgumentParser(
        description=(
            "Ingresa el Código Urbanístico "
            "de CABA a PostgreSQL/PostGIS."
        )
    )

    parser.add_argument(
        "csv_path",
        type=Path,
        help="Ruta al CSV del Código Urbanístico.",
    )

    parser.add_argument(
        "--source-version-id",
        type=int,
        required=True,
        help=(
            "ID existente en public.source_versions "
            "correspondiente a codigo_urbanistico."
        ),
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help=(
            "Ejecuta staging, carga y validaciones, "
            "pero termina haciendo ROLLBACK."
        ),
    )

    args = parser.parse_args()

    try:

        run(
            csv_path=args.csv_path,
            source_version_id=args.source_version_id,
            dry_run=args.dry_run,
        )

        return 0

    except KeyboardInterrupt:

        print(
            "\nInterrumpido por el usuario."
        )

        return 130

    except Exception as exc:

        print(
            f"ERROR: {exc}",
            file=sys.stderr,
        )

        return 1


if __name__ == "__main__":
    raise SystemExit(
        main()
    )
