from __future__ import annotations

import argparse
import math
import re
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd
from shapely.geometry import MultiPolygon

from app.core.database import close_sync_pool, open_sync_pool, sync_connection


BATCH_SIZE = 2000


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Ingesta de parcelas catastrales de CABA."
    )

    parser.add_argument(
        "dataset",
        choices=["parcelas"],
    )

    parser.add_argument("--file")

    parser.add_argument(
        "--parcelas-file",
        default="data/raw/parcelas/parcelas_catastrales.shp",
    )

    parser.add_argument(
        "--source-version-id",
        type=int,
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
        parser.error("--limit debe ser mayor a 0")

    return args


def is_null(value: Any) -> bool:
    if value is None:
        return True

    if isinstance(value, float) and math.isnan(value):
        return True

    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def to_python(value: Any) -> Any:
    if is_null(value):
        return None

    if hasattr(value, "item"):
        try:
            return value.item()
        except (ValueError, TypeError):
            pass

    return value


def clean_text(value: Any) -> str | None:
    if is_null(value):
        return None

    value = str(value).strip()

    return value or None


def normalize_column(value: str) -> str:
    value = value.strip().lower()

    value = re.sub(r"[áàäâ]", "a", value)
    value = re.sub(r"[éèëê]", "e", value)
    value = re.sub(r"[íìïî]", "i", value)
    value = re.sub(r"[óòöô]", "o", value)
    value = re.sub(r"[úùüû]", "u", value)

    value = re.sub(r"[^a-z0-9]+", "_", value)

    return value.strip("_")


def normalize_smp(value: Any) -> str | None:
    value = clean_text(value)

    if value is None:
        return None

    value = value.upper()
    value = re.sub(r"\s+", "", value)

    return value


def verify_source_version(
    conn,
    source_version_id: int,
    expected_source_code: str,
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
        raise ValueError(
            f"No existe source_version_id={source_version_id}"
        )

    if row[1] != expected_source_code:
        raise ValueError(
            f"source_version_id={source_version_id} pertenece "
            f"a '{row[1]}', se esperaba '{expected_source_code}'"
        )


# ---------------------------------------------------------------------------
# PARCELAS
# ---------------------------------------------------------------------------

PARCELAS_ALIASES = {
    "smp": (
        "smp",
    ),
    "partida_ma": (
        "partida_ma",
        "partida",
        "partida_matriz",
    ),
    "barrio": (
        "barrio",
    ),
}


def resolve_columns(
    columns: list[str],
    aliases: dict[str, tuple[str, ...]],
) -> dict[str, str]:

    normalized = {
        normalize_column(column): column
        for column in columns
    }

    resolved: dict[str, str] = {}

    for target, candidates in aliases.items():

        for candidate in candidates:

            normalized_candidate = normalize_column(candidate)

            if normalized_candidate in normalized:
                resolved[target] = normalized[
                    normalized_candidate
                ]
                break

    return resolved


def load_parcelas(
    file: Path,
    source_version_id: int,
    limit: int | None = None,
    dry_run: bool = False,
) -> None:

    if not file.is_file():
        raise FileNotFoundError(
            f"No existe el archivo de parcelas: {file}"
        )

    print(f"Leyendo parcelas: {file}")

    gdf = gpd.read_file(
        file,
        rows=slice(0, limit) if limit else None,
    )

    if gdf.empty:
        raise ValueError(
            "El SHP de parcelas no contiene registros."
        )

    print(f"Registros leídos: {len(gdf)}")

    # -----------------------------------------------------------------------
    # Resolver columnas
    # -----------------------------------------------------------------------

    resolved = resolve_columns(
        list(gdf.columns),
        PARCELAS_ALIASES,
    )

    missing = [
        key
        for key in PARCELAS_ALIASES
        if key not in resolved
    ]

    if missing:
        raise ValueError(
            "No se pudieron resolver las columnas requeridas "
            f"del SHP: {missing}\n"
            f"Columnas disponibles: {list(gdf.columns)}"
        )

    print("Columnas detectadas:")

    for key, column in resolved.items():
        print(f"  {key}: {column}")

    # -----------------------------------------------------------------------
    # CRS
    # -----------------------------------------------------------------------

    if gdf.crs is None:
        raise ValueError(
            "El SHP no tiene CRS definido."
        )

    print(f"CRS original: {gdf.crs}")

    gdf = gdf.to_crs(epsg=4326)

    print("CRS convertido: EPSG:4326")

    # -----------------------------------------------------------------------
    # SMP
    # -----------------------------------------------------------------------

    gdf["__smp"] = gdf[
        resolved["smp"]
    ].apply(normalize_smp)

    if gdf["__smp"].isna().any():
        cantidad = int(
            gdf["__smp"].isna().sum()
        )

        raise ValueError(
            f"Existen {cantidad} parcelas sin SMP."
        )

    duplicated = gdf["__smp"].duplicated(
        keep=False
    )

    if duplicated.any():

        duplicated_smps = (
            gdf.loc[
                duplicated,
                "__smp",
            ]
            .drop_duplicates()
            .tolist()
        )

        raise ValueError(
            "Existen SMP duplicados en el SHP. "
            f"Ejemplos: {duplicated_smps[:10]}"
        )

    print(
        f"SMP únicos: "
        f"{gdf['__smp'].nunique()}"
    )

    # -----------------------------------------------------------------------
    # Geometrías
    # -----------------------------------------------------------------------

    invalid_geometry = (
        gdf.geometry.isna()
        | gdf.geometry.is_empty
        | ~gdf.geometry.geom_type.isin(
            [
                "Polygon",
                "MultiPolygon",
            ]
        )
    )

    if invalid_geometry.any():

        cantidad = int(
            invalid_geometry.sum()
        )

        raise ValueError(
            f"Existen {cantidad} geometrías inválidas, "
            "vacías o que no son Polygon/MultiPolygon."
        )

    # Polygon → MultiPolygon
    polygon_count = int(
        (gdf.geometry.geom_type == "Polygon").sum()
    )

    if polygon_count:
        print(
            f"Normalizando {polygon_count} "
            "Polygon → MultiPolygon..."
        )

        gdf["geometry"] = gdf.geometry.apply(
            lambda geom: (
                MultiPolygon([geom])
                if geom.geom_type == "Polygon"
                else geom
            )
        )

    # -----------------------------------------------------------------------
    # Preparar datos
    # -----------------------------------------------------------------------

    records = []

    for _, row in gdf.iterrows():

        smp = row["__smp"]

        partida_ma = to_python(
            row[resolved["partida_ma"]]
        )

        barrio = clean_text(
            row[resolved["barrio"]]
        )

        barrio_key = (
            barrio.strip().lower()
            if barrio
            else None
        )

        geometry_wkb = row.geometry.wkb

        records.append(
            (
                smp,
                partida_ma,
                barrio_key,
                geometry_wkb,
                source_version_id,
            )
        )

    print(
        f"Registros preparados: {len(records)}"
    )

    # -----------------------------------------------------------------------
    # Dry run
    # -----------------------------------------------------------------------

    if dry_run:

        print(
            "DRY-RUN: no se modificará la base de datos."
        )

        return

    # -----------------------------------------------------------------------
    # Base de datos
    # -----------------------------------------------------------------------

    open_sync_pool()

    try:

        with sync_connection() as conn:

            verify_source_version(
                conn,
                source_version_id,
                "parcelas",
            )

            # ---------------------------------------------------------------
            # Cargar barrios una sola vez
            # ---------------------------------------------------------------

            barrio_rows = conn.execute(
                """
                SELECT
                    id,
                    lower(trim(name)) AS normalized_name
                FROM public.barrios
                """
            ).fetchall()

            barrios = {
                row[1]: row[0]
                for row in barrio_rows
            }

            print(
                f"Barrios cargados en memoria: "
                f"{len(barrios)}"
            )

            # ---------------------------------------------------------------
            # Resolver barrio_id en memoria
            # ---------------------------------------------------------------

            insert_records = []

            barrios_no_encontrados = set()

            for (
                smp,
                partida_ma,
                barrio_key,
                geometry_wkb,
                source_version_id,
            ) in records:

                barrio_id = None

                if barrio_key:

                    barrio_id = barrios.get(
                        barrio_key
                    )

                    if barrio_id is None:
                        barrios_no_encontrados.add(
                            barrio_key
                        )

                insert_records.append(
                    (
                        smp,
                        partida_ma,
                        barrio_id,
                        geometry_wkb,
                        source_version_id,
                    )
                )

            if barrios_no_encontrados:

                print(
                    "Advertencia: barrios del SHP "
                    "sin correspondencia en public.barrios:"
                )

                for barrio in sorted(
                    barrios_no_encontrados
                )[:20]:

                    print(
                        f"  - {barrio}"
                    )

                if len(barrios_no_encontrados) > 20:
                    print(
                        f"  ... y "
                        f"{len(barrios_no_encontrados) - 20} más"
                    )

            # ---------------------------------------------------------------
            # INSERT por lotes
            # ---------------------------------------------------------------

            insert_sql = """
                INSERT INTO public.parcels (
                    smp,
                    partida_ma,
                    barrio_id,
                    geometry,
                    source_version_id
                )
                VALUES (
                    %s,
                    %s,
                    %s,
                    ST_SetSRID(
                        ST_GeomFromWKB(%s),
                        4326
                    ),
                    %s
                )
                ON CONFLICT (smp)
                DO UPDATE SET
                    partida_ma = EXCLUDED.partida_ma,
                    barrio_id = EXCLUDED.barrio_id,
                    geometry = EXCLUDED.geometry,
                    source_version_id = EXCLUDED.source_version_id
            """

            total = len(insert_records)

            for start in range(
                0,
                total,
                BATCH_SIZE,
            ):

                batch = insert_records[
                    start:start + BATCH_SIZE
                ]

                with conn.cursor() as cur:

                    cur.executemany(
                        insert_sql,
                        batch,
                    )

                processed = min(
                    start + len(batch),
                    total,
                )

                print(
                    f"Procesadas "
                    f"{processed:,}/{total:,} parcelas"
                )

            conn.commit()

            print()
            print(
                f"✓ Ingesta finalizada: "
                f"{total:,} parcelas."
            )

    except Exception:

        raise

    finally:

        close_sync_pool()


def main() -> None:

    args = parse_args()

    source_version_id = args.source_version_id

    if source_version_id is None:
        raise ValueError(
            "Debe indicarse --source-version-id."
        )

    file = Path(
        args.file
        or args.parcelas_file
    )

    load_parcelas(
        file=file,
        source_version_id=source_version_id,
        limit=args.limit,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    main()