"""
Carga una capa GIS de parcelas en PostGIS en lotes.

Uso: `python -m ingestion.ingest_parcels ARCHIVO --source-version-id ID`.
Usa GeoPandas para leer la capa y el pool síncrono de `app.core.database` para persistirla.
"""

import argparse
from pathlib import Path

import geopandas as gpd
from psycopg.types.json import Jsonb

from app.core.database import close_sync_pool, open_sync_pool, sync_connection

BATCH_SIZE = 1000


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingesta capas GIS de parcelas a PostGIS.")
    parser.add_argument("file", type=Path)
    parser.add_argument("--source-version-id", type=int, required=True)
    args = parser.parse_args()

    if not args.file.is_file():
        raise FileNotFoundError(f"El archivo GIS {args.file} no existe.")

    gdf = gpd.read_file(args.file, engine="pyogrio")
    if gdf.empty:
        print("La capa no contiene registros.")
        return
    if gdf.crs is None:
        raise ValueError("La capa no declara CRS; no se reproyectará implícitamente.")
    gdf = gdf.to_crs(epsg=4326)

    columns = {str(column).lower(): column for column in gdf.columns}
    if "smp" not in columns:
        raise ValueError('La capa vectorial no contiene la columna requerida "smp".')
    smp_col = columns["smp"]
    geometry_col = gdf.geometry.name

    open_sync_pool()
    processed = 0
    try:
        with sync_connection() as conn, conn.cursor() as cur:
            batch = []
            for row in gdf[[smp_col, geometry_col]].itertuples(index=False):
                smp, geometry = row
                if smp is None or geometry is None or geometry.is_empty:
                    continue
                batch.append(
                    (str(smp).strip(), geometry.wkb_hex, args.source_version_id, Jsonb({}))
                )
                if len(batch) >= BATCH_SIZE:
                    cur.executemany(_UPSERT_SQL, batch)
                    processed += len(batch)
                    batch.clear()
            if batch:
                cur.executemany(_UPSERT_SQL, batch)
                processed += len(batch)
        print(f"Carga de parcelas finalizada. Registros procesados={processed}")
    finally:
        close_sync_pool()


_UPSERT_SQL = """
INSERT INTO public.parcels (smp, geometry, source_version_id, attributes)
VALUES (%s, extensions.ST_Multi(extensions.ST_SetSRID(extensions.ST_GeomFromWKB(decode(%s, 'hex')), 4326)), %s, %s)
ON CONFLICT (source_version_id, smp) DO UPDATE SET
    geometry = EXCLUDED.geometry,
    source_version_id = EXCLUDED.source_version_id,
    updated_at = NOW()
"""


if __name__ == "__main__":
    main()
