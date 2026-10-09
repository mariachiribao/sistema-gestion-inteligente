from __future__ import annotations

import argparse
import hashlib
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

import pandas as pd

from app.core.database import (
    close_sync_pool,
    open_sync_pool,
    sync_connection,
)

CSV_ENCODING = "utf-8-sig"
CSV_SEPARATOR = ","
BATCH_SIZE = 5000

SOURCE_CODE = "codigo_urbanistico"
SOURCE_NAME = "Código Urbanístico"
SOURCE_PUBLISHER = "Gobierno de la Ciudad de Buenos Aires"
SOURCE_URL = "https://data.buenosaires.gob.ar/dataset/codigo-urbanistico"

FLAG_FIELDS = (
    "catalogado",
    "rh",
    "ensanche",
    "apertura",
    "lep",
    "ci_digital",
    "anac",
)

DISTRICT_FIELDS = 4


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Ingesta del Código Urbanístico de CABA."
    )

    parser.add_argument(
        "input_path",
        type=Path,
    )

    parser.add_argument(
        "--version-label",
        default="2024-12-31",
    )

    parser.add_argument(
        "--source-version-id",
        type=int,
    )

    parser.add_argument(
        "--storage-uri",
    )

    parser.add_argument(
        "--limit",
        type=int,
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
    )

    args = parser.parse_args()

    if args.limit is not None and args.limit < 1:
        parser.error("--limit debe ser mayor que 0")

    return args


def is_null(value: Any) -> bool:
    if value is None:
        return True

    try:
        result = pd.isna(value)
    except (TypeError, ValueError):
        return False

    if isinstance(result, bool):
        return result

    return False


def clean_text(value: Any) -> str | None:
    if is_null(value):
        return None

    value = str(value).strip()

    if not value or value.upper() in {
        "NA",
        "N/A",
        "NULL",
        "NONE",
        "NAN",
        "\\N",
    }:
        return None

    return value


def normalize_column(value: str) -> str:
    value = unicodedata.normalize(
        "NFKD",
        value,
    )

    value = "".join(
        char
        for char in value
        if not unicodedata.combining(char)
    )

    value = value.lower().strip()

    value = re.sub(
        r"[^a-z0-9]+",
        "_",
        value,
    )

    return value.strip("_")


def normalize_smp(value: Any) -> str | None:
    value = clean_text(value)

    if value is None:
        return None

    return re.sub(
        r"\s+",
        "",
        value.upper(),
    )


def parse_smallint(
    value: Any,
    field: str,
    minimum: int | None = None,
    maximum: int | None = None,
) -> int | None:
    value = clean_text(value)

    if value is None:
        return None

    text = value.replace(",", ".")

    try:
        number = float(text)
    except ValueError as exc:
        raise ValueError(
            f"{field}: valor inválido {value!r}"
        ) from exc

    if not number.is_integer():
        raise ValueError(
            f"{field}: valor no entero {value!r}"
        )

    number = int(number)

    if minimum is not None and number < minimum:
        raise ValueError(
            f"{field}: valor fuera de rango: {value!r}"
        )

    if maximum is not None and number > maximum:
        raise ValueError(
            f"{field}: valor fuera de rango: {value!r}"
        )

    return number


def parse_usage(value: Any) -> int | None:
    value = parse_smallint(
        value,
        "uso",
        0,
        4,
    )

    if value == 0:
        return None

    return value


def parse_catalogado(value: Any) -> int:
    value = parse_smallint(
        value,
        "catalogado",
        0,
        2,
    )

    if value is None:
        return 0

    return value


def parse_flag(value: Any) -> int:
    value = parse_smallint(
        value,
        "flag",
        0,
        1,
    )

    if value is None:
        return 0

    return value


def resolve_field(
    fields: list[str],
    candidates: list[str],
    required: bool = True,
) -> str | None:
    mapping = {
        normalize_column(field): field
        for field in fields
    }

    for candidate in candidates:
        key = normalize_column(candidate)

        if key in mapping:
            return mapping[key]

    if required:
        raise RuntimeError(
            "No se encontró el campo requerido. "
            f"Candidatos: {candidates}. "
            f"Campos disponibles: {fields}"
        )

    return None


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()

    with path.open("rb") as file:
        for chunk in iter(
            lambda: file.read(1024 * 1024),
            b"",
        ):
            digest.update(chunk)

    return digest.hexdigest()


def resolve_source_version_id(
    conn,
    source_code: str,
) -> int:
    rows = conn.execute(
        """
        SELECT sv.id
        FROM public.source_versions sv
        JOIN public.sources s
          ON s.id = sv.source_id
        WHERE s.code = %s
          AND sv.status = 'active'
        ORDER BY sv.id
        """,
        (source_code,),
    ).fetchall()

    if not rows:
        raise RuntimeError(
            f"No existe una source_version activa para "
            f"'{source_code}'."
        )

    if len(rows) > 1:
        ids = [int(row[0]) for row in rows]

        raise RuntimeError(
            f"Hay múltiples source_versions activas para "
            f"'{source_code}': {ids}. "
            "Debe existir una sola versión activa."
        )

    return int(rows[0][0])


def verify_source_version(
    conn,
    source_version_id: int,
    source_code: str,
) -> None:
    row = conn.execute(
        """
        SELECT
            sv.id,
            s.code
        FROM public.source_versions sv
        JOIN public.sources s
          ON s.id = sv.source_id
        WHERE sv.id = %s
        """,
        (source_version_id,),
    ).fetchone()

    if row is None:
        raise RuntimeError(
            f"No existe source_version_id="
            f"{source_version_id}."
        )

    if row[1] != source_code:
        raise RuntimeError(
            f"source_version_id={source_version_id} "
            f"pertenece a '{row[1]}' y no a "
            f"'{source_code}'."
        )


def get_or_create_source_version(
    conn,
    version_label: str,
    checksum: str,
) -> int:
    conn.execute(
        """
        INSERT INTO public.sources (
            code,
            name,
            publisher,
            canonical_url
        )
        VALUES (
            %s,
            %s,
            %s,
            %s
        )
        ON CONFLICT (code)
        DO UPDATE SET
            name = EXCLUDED.name,
            publisher = EXCLUDED.publisher,
            canonical_url = EXCLUDED.canonical_url
        """,
        (
            SOURCE_CODE,
            SOURCE_NAME,
            SOURCE_PUBLISHER,
            SOURCE_URL,
        ),
    )

    row = conn.execute(
        """
        SELECT id
        FROM public.sources
        WHERE code = %s
        """,
        (SOURCE_CODE,),
    ).fetchone()

    source_id = int(row[0])

    row = conn.execute(
        """
        SELECT id
        FROM public.source_versions
        WHERE source_id = %s
          AND version_label = %s
        """,
        (
            source_id,
            version_label,
        ),
    ).fetchone()

    if row is not None:
        source_version_id = int(row[0])

        conn.execute(
            """
            UPDATE public.source_versions
            SET
                checksum_sha256 = %s,
                status = 'active'
            WHERE id = %s
            """,
            (
                checksum,
                source_version_id,
            ),
        )

        return source_version_id

    row = conn.execute(
        """
        INSERT INTO public.source_versions (
            source_id,
            version_label,
            checksum_sha256,
            status
        )
        VALUES (
            %s,
            %s,
            %s,
            'active'
        )
        RETURNING id
        """,
        (
            source_id,
            version_label,
            checksum,
        ),
    ).fetchone()

    return int(row[0])


def validate_usage_hierarchy(
    data: pd.DataFrame,
) -> None:
    invalid = (
        data["uso_2"].notna()
        & data["uso_1"].isna()
    ) | (
        data["uso_3"].notna()
        & data["uso_2"].isna()
    )

    if not invalid.any():
        return

    count = int(invalid.sum())

    examples = data.loc[
        invalid,
        [
            "smp",
            "uso_1",
            "uso_2",
            "uso_3",
        ],
    ].head(20)

    raise RuntimeError(
        "Jerarquía de usos inválida.\n"
        f"Cantidad: {count:,}\n"
        f"{examples.to_string(index=False)}"
    )


def main() -> None:
    args = parse_args()

    input_path = args.input_path

    if not input_path.is_file():
        raise FileNotFoundError(
            f"No existe el archivo: {input_path}"
        )

    print("=" * 72)
    print("SGI - INGESTA DEL CÓDIGO URBANÍSTICO")
    print("=" * 72)

    checksum = sha256_file(input_path)

    print(f"Archivo: {input_path}")
    print(f"SHA-256: {checksum}")

    try:
        csv = pd.read_csv(
            input_path,
            sep=CSV_SEPARATOR,
            encoding=CSV_ENCODING,
            dtype=str,
            keep_default_na=False,
            na_values=[
                "",
                "NA",
                "N/A",
                "NULL",
                "null",
                "None",
                "none",
                "NaN",
                "nan",
                "\\N",
            ],
        )
    except Exception as exc:
        raise RuntimeError(
            f"No se pudo leer el CSV: {exc}"
        ) from exc

    if csv.empty:
        raise RuntimeError(
            "El CSV está vacío."
        )

    if args.limit:
        csv = csv.head(args.limit).copy()

    fields = list(csv.columns)

    print(
        f"Registros detectados: {len(csv):,}"
    )
    print(
        f"Campos detectados: {len(fields)}"
    )

    smp_field = resolve_field(
        fields,
        ["smp"],
    )

    sm_field = resolve_field(
        fields,
        ["sm"],
    )

    uso_fields = {
        f"uso_{i}": resolve_field(
            fields,
            [f"uso_{i}"],
        )
        for i in range(1, 4)
    }

    flag_fields = {
        field: resolve_field(
            fields,
            [field],
        )
        for field in FLAG_FIELDS
    }

    district_fields = []

    for order in range(
        1,
        DISTRICT_FIELDS + 1,
    ):
        group_field = resolve_field(
            fields,
            [
                f"dist_{order}_grp",
                f"dist_{order}_grupo",
            ],
            required=False,
        )

        special_field = resolve_field(
            fields,
            [
                f"dist_{order}_esp",
                f"dist_{order}_especial",
            ],
            required=False,
        )

        if group_field or special_field:
            district_fields.append(
                (
                    order,
                    group_field,
                    special_field,
                )
            )

    print()
    print("Campos resueltos:")
    print(f"  SMP: {smp_field}")
    print(f"  SM: {sm_field}")
    print(f"  Usos: {uso_fields}")
    print(f"  Flags: {flag_fields}")
    print(
        f"  Distritos: {len(district_fields)} pares"
    )

    data = pd.DataFrame()

    data["smp"] = csv[smp_field].map(
        normalize_smp
    )

    data["sm"] = csv[sm_field].map(
        clean_text
    )

    for field, column in uso_fields.items():
        data[field] = csv[column].map(
            parse_usage
        )

    data["catalogado"] = csv[
        flag_fields["catalogado"]
    ].map(
        parse_catalogado
    )

    for field in (
        "rh",
        "ensanche",
        "apertura",
        "lep",
        "ci_digital",
        "anac",
    ):
        data[field] = csv[
            flag_fields[field]
        ].map(
            parse_flag
        )

    invalid_smp = data["smp"].isna()

    if invalid_smp.any():
        print(
            f"AVISO: {int(invalid_smp.sum()):,} "
            "registros sin SMP. Se omiten."
        )

        data = data.loc[
            ~invalid_smp
        ].copy()

    duplicate_mask = data["smp"].duplicated(
        keep=False
    )

    if duplicate_mask.any():
        examples = (
            data.loc[
                duplicate_mask,
                "smp",
            ]
            .drop_duplicates()
            .head(20)
            .tolist()
        )

        raise RuntimeError(
            "Existen SMP duplicados en el CSV. "
            f"Ejemplos: {examples}"
        )

    validate_usage_hierarchy(data)

    print()
    print("Resumen:")
    print(
        f"  Registros CU: {len(data):,}"
    )
    print(
        f"  SMP válidos: "
        f"{int(data['smp'].notna().sum()):,}"
    )
    print(
        f"  SM nulos: "
        f"{int(data['sm'].isna().sum()):,}"
    )

    for field in (
        "uso_1",
        "uso_2",
        "uso_3",
    ):
        print(
            f"  {field} no nulos: "
            f"{int(data[field].notna().sum()):,}"
        )

    for field in FLAG_FIELDS:
        print(
            f"  {field}: "
            f"0={int((data[field] == 0).sum()):,}, "
            f"1={int((data[field] == 1).sum()):,}, "
            f"2={int((data[field] == 2).sum()) if field == 'catalogado' else 0:,}"
        )

    if args.dry_run:
        print()
        print("DRY-RUN OK")
        print("No se modificará la base de datos.")
        return

    open_sync_pool()

    try:
        with sync_connection() as conn:
            try:
                if args.source_version_id is not None:
                    source_version_id = (
                        args.source_version_id
                    )

                    verify_source_version(
                        conn,
                        source_version_id,
                        SOURCE_CODE,
                    )

                    print(
                        f"source_version_id: "
                        f"{source_version_id}"
                    )
                else:
                    source_version_id = (
                        resolve_source_version_id(
                            conn,
                            SOURCE_CODE,
                        )
                    )

                    print(
                        f"source_version_id activa: "
                        f"{source_version_id}"
                    )

                conn.execute(
                    """
                    CREATE TEMP TABLE _stg_cu (
                        smp TEXT PRIMARY KEY,
                        sm TEXT,
                        uso_1 SMALLINT,
                        uso_2 SMALLINT,
                        uso_3 SMALLINT,
                        catalogado SMALLINT NOT NULL,
                        rh SMALLINT NOT NULL,
                        ensanche SMALLINT NOT NULL,
                        apertura SMALLINT NOT NULL,
                        lep SMALLINT NOT NULL,
                        ci_digital SMALLINT NOT NULL,
                        anac SMALLINT NOT NULL
                    )
                    ON COMMIT DROP
                    """
                )

                staging_records = list(
                    data[
                        [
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
                    ].itertuples(
                        index=False,
                        name=None,
                    )
                )

                staging_sql = """
                    INSERT INTO _stg_cu (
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
                    VALUES (
                        %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s, %s
                    )
                """

                for start in range(
                    0,
                    len(staging_records),
                    BATCH_SIZE,
                ):
                    batch = staging_records[
                        start:start + BATCH_SIZE
                    ]

                    with conn.cursor() as cur:
                        cur.executemany(
                            staging_sql,
                            batch,
                        )

                cur = conn.execute(
                    """
                    SELECT COUNT(*)
                    FROM _stg_cu s
                    LEFT JOIN public.parcels p
                      ON p.smp = s.smp
                    WHERE p.id IS NULL
                    """
                )

                orphan_count = int(
                    cur.fetchone()[0]
                )

                print()
                print(
                    "SMP del CU sin parcela local: "
                    f"{orphan_count:,}"
                )

                if orphan_count:
                    rows = conn.execute(
                        """
                        SELECT s.smp
                        FROM _stg_cu s
                        LEFT JOIN public.parcels p
                          ON p.smp = s.smp
                        WHERE p.id IS NULL
                        ORDER BY s.smp
                        LIMIT 20
                        """
                    ).fetchall()

                    print(
                        "Primeros SMP huérfanos:"
                    )

                    for row in rows:
                        print(
                            f"  - {row[0]}"
                        )

                conn.execute(
                    """
                    CREATE TEMP TABLE _stg_districts (
                        smp TEXT NOT NULL,
                        orden SMALLINT NOT NULL,
                        group_code TEXT,
                        special_code TEXT
                    )
                    ON COMMIT DROP
                    """
                )

                district_count = 0

                for (
                    order,
                    group_field,
                    special_field,
                ) in district_fields:

                    group_values = (
                        csv[group_field]
                        if group_field
                        else pd.Series(
                            [None] * len(csv)
                        )
                    )

                    special_values = (
                        csv[special_field]
                        if special_field
                        else pd.Series(
                            [None] * len(csv)
                        )
                    )

                    district_records = []

                    for index, raw_smp in enumerate(
                        csv[smp_field]
                    ):
                        smp = normalize_smp(
                            raw_smp
                        )

                        if smp is None:
                            continue

                        group_code = clean_text(
                            group_values.iloc[index]
                        )

                        special_code = clean_text(
                            special_values.iloc[index]
                        )

                        if (
                            group_code is None
                            and special_code is None
                        ):
                            continue

                        district_records.append(
                            (
                                smp,
                                order,
                                group_code,
                                special_code,
                            )
                        )

                    if district_records:
                        conn.executemany(
                            """
                            INSERT INTO _stg_districts (
                                smp,
                                orden,
                                group_code,
                                special_code
                            )
                            VALUES (
                                %s, %s, %s, %s
                            )
                            """,
                            district_records,
                        )

                        district_count += len(
                            district_records
                        )

                print(
                    "Filas de distritos: "
                    f"{district_count:,}"
                )

                if args.dry_run:
                    conn.rollback()
                    print()
                    print("DRY-RUN OK")
                    print(
                        "ROLLBACK realizado."
                    )
                    return

                urban_rules_sql = """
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
                        s.sm,
                        s.uso_1,
                        s.uso_2,
                        s.uso_3,
                        s.catalogado,
                        s.rh,
                        s.ensanche,
                        s.apertura,
                        s.lep,
                        s.ci_digital,
                        s.anac
                    FROM _stg_cu s
                    JOIN public.parcels p
                      ON p.smp = s.smp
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
                """

                affected = conn.execute(
                    urban_rules_sql,
                    (source_version_id,),
                ).rowcount

                conn.execute(
                    """
                    DELETE FROM public.parcel_special_districts d
                    USING public.parcels p
                    WHERE d.parcel_id = p.id
                      AND d.source_version_id = %s
                      AND EXISTS (
                          SELECT 1
                          FROM _stg_cu s
                          WHERE s.smp = p.smp
                      )
                    """,
                    (source_version_id,),
                )

                districts_inserted = conn.execute(
                    """
                    INSERT INTO public.parcel_special_districts (
                        parcel_id,
                        source_version_id,
                        orden,
                        group_code,
                        special_code
                    )
                    SELECT DISTINCT
                        p.id,
                        %s,
                        d.orden,
                        NULLIF(
                            btrim(d.group_code),
                            ''
                        ),
                        NULLIF(
                            btrim(d.special_code),
                            ''
                        )
                    FROM _stg_districts d
                    JOIN public.parcels p
                      ON p.smp = d.smp
                    WHERE
                        NULLIF(
                            btrim(d.group_code),
                            ''
                        ) IS NOT NULL
                        OR NULLIF(
                            btrim(d.special_code),
                            ''
                        ) IS NOT NULL
                    """,
                    (source_version_id,),
                ).rowcount

                if args.storage_uri:
                    conn.execute(
                        """
                        INSERT INTO public.source_resources (
                            source_version_id,
                            resource_type,
                            uri,
                            mime_type,
                            size_bytes,
                            checksum_sha256,
                            retrieved_at
                        )
                        VALUES (
                            %s,
                            'source_file',
                            %s,
                            'text/csv',
                            %s,
                            %s,
                            now()
                        )
                        ON CONFLICT (
                            source_version_id,
                            uri
                        )
                        DO UPDATE SET
                            size_bytes =
                                EXCLUDED.size_bytes,
                            checksum_sha256 =
                                EXCLUDED.checksum_sha256,
                            retrieved_at =
                                EXCLUDED.retrieved_at
                        """,
                        (
                            source_version_id,
                            args.storage_uri,
                            input_path.stat().st_size,
                            checksum,
                        ),
                    )

                conn.commit()

                print()
                print("=" * 72)
                print(
                    "INGESTA CÓDIGO URBANÍSTICO OK"
                )
                print("=" * 72)
                print(
                    f"Registros CSV: {len(data):,}"
                )
                print(
                    f"Reglas afectadas: {affected:,}"
                )
                print(
                    f"Distritos insertados: "
                    f"{districts_inserted:,}"
                )
                print(
                    f"SMP sin parcela: "
                    f"{orphan_count:,}"
                )
                print(
                    f"source_version_id: "
                    f"{source_version_id}"
                )

            except Exception:
                conn.rollback()
                raise

    finally:
        close_sync_pool()


if __name__ == "__main__":
    main()