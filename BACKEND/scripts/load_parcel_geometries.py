"""Carga en lote los polígonos de las parcelas (dataset oficial "Parcelas" de BA Data) en PostGIS.

Por qué: en Render no hay archivo de geometría (PARCEL_GEOMETRY_SOURCE_PATH vacío), así que
/territory devolvía `geometry: null` y el frontend dibujaba un rectángulo genérico. Con esta
carga, `parcel_geometries` queda completa y /territory sirve el polígono real desde la base
(`include_geometry=true`), sin dependencias geoespaciales en el runtime.

Pasos (idempotente, una sola transacción):
  1. Lee el archivo (GeoJSON, SHP, GPKG, ZIP con SHP, o CSV con columna WKT) y detecta la columna SMP.
  2. Reproyecta a EPSG:4326, repara geometrías inválidas, simplifica sin cambiar la topología
     de cada polígono (--simplify-m, 5 cm por defecto: quita vértices colineales redundantes; el
     catastro trae 24 vértices por parcela en promedio y quedan ~6) y redondea a 1e-7° (~1 cm).
     Con el dataset completo: 133 MB → ~39 MB de geometría.
  3. Vincula cada SMP con `parcels` (app.core.smp.normalize_smp, el parser único). Los SMP repetidos en el
     archivo se omiten (no se elige uno arbitrariamente) y se informan.
  4. Usa la versión de la fuente `parcelas` indicada con --source-version-id (cuando el archivo
     es la misma publicación que ya cargó `parcels`), o registra una nueva en estado `ingested`
     (no reemplaza la versión activa de los atributos). Hace upsert en `parcel_geometries`.

Seguridad: --database-url o --use-env-database-url; si el host no es local exige --confirm-production.

Uso:
  pip install -r requirements-ingestion.txt
  python scripts/load_parcel_geometries.py --file parcelas.geojson --dry-run --database-url postgresql://postgres:postgres@127.0.0.1:54322/postgres
  python scripts/load_parcel_geometries.py --file parcelas.geojson --published-at 2026-11-19 --database-url <local>
  python scripts/load_parcel_geometries.py --file parcelas.geojson --published-at 2026-11-19 --use-env-database-url --confirm-production
  python scripts/load_parcel_geometries.py --file parcelas_catastrales.shp --source-version-id 2 --database-url <local>   # misma publicación que parcels
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import time
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import psycopg  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.smp import normalize_smp  # noqa: E402
from app.services.parcel_geometry import _norm_col  # noqa: E402

LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
SMP_COLUMNS = ("smp", "smp_completa", "nomenclatura_catastral", "nomenclatura", "parcela_smp")
WKT_COLUMNS = ("wkt", "geometry", "geom", "the_geom", "geometria")
PRECISION_DEGREES = 1e-7
METERS_PER_DEGREE = 111_320.0  # latitud; en CABA un grado de longitud mide ~92 km: la tolerancia es conservadora


def check_target(database_url: str, confirm_production: bool) -> None:
    host = urlparse(database_url).hostname
    if host not in LOCAL_HOSTS and not confirm_production:
        raise SystemExit(f"ABORTADO: {host} no es local. Para producción agregar --confirm-production.")


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def pick_column(columns, wanted: tuple[str, ...], explicit: str | None, what: str) -> str:
    if explicit:
        if explicit not in columns:
            raise SystemExit(f"La columna {explicit!r} no existe. Columnas: {list(columns)}")
        return explicit
    normalized = {_norm_col(c): c for c in columns}
    found = next((normalized[k] for k in wanted if k in normalized), None)
    if not found:
        raise SystemExit(f"No se encontró la columna {what}. Columnas: {list(columns)}. Usar --{what}-field.")
    return found


def read_frame(path: Path, layer: str | None, smp_field: str | None, wkt_field: str | None):
    """GeoDataFrame con columnas `smp_raw` y geometría en EPSG:4326."""
    import geopandas as gpd
    import pyogrio

    if path.suffix.casefold() == ".csv":
        import pandas as pd
        from shapely import from_wkt

        raw = pd.read_csv(path, dtype=str)
        smp_col = pick_column(raw.columns, SMP_COLUMNS, smp_field, "smp")
        wkt_col = pick_column(raw.columns, WKT_COLUMNS, wkt_field, "wkt")
        frame = gpd.GeoDataFrame({"smp_raw": raw[smp_col]}, geometry=from_wkt(raw[wkt_col], on_invalid="ignore"))
        print("CSV sin CRS declarado: se asume EPSG:4326 (verificar que las coordenadas sean lon/lat).")
        return frame.set_crs("EPSG:4326")

    source = f"zip://{path}" if path.suffix.casefold() == ".zip" else str(path)
    info = pyogrio.read_info(source, layer=layer)
    smp_col = pick_column([str(f) for f in info["fields"]], SMP_COLUMNS, smp_field, "smp")
    frame = pyogrio.read_dataframe(source, layer=layer, columns=[smp_col])
    frame = frame.rename(columns={smp_col: "smp_raw"})
    if frame.crs is None:
        if path.suffix.casefold() in {".geojson", ".json"}:
            frame = frame.set_crs("EPSG:4326")  # RFC 7946
        else:
            raise SystemExit("El archivo no declara CRS: no se infiere para SHP/GPKG.")
    print(f"CRS de origen: {frame.crs}")
    return frame.to_crs("EPSG:4326") if str(frame.crs).upper() not in {"EPSG:4326", "OGC:CRS84"} else frame


def _polygons(geom):
    from shapely.geometry import MultiPolygon, Polygon

    if isinstance(geom, Polygon):
        return [geom]
    if isinstance(geom, MultiPolygon):
        return list(geom.geoms)
    return [p for part in getattr(geom, "geoms", []) for p in _polygons(part)]


def clean_geometry(geom, simplify_degrees: float = 0.0):
    """Repara, simplifica, redondea a ~1 cm y devuelve un MultiPolygon válido, o None si no queda polígono."""
    import shapely
    from shapely.geometry import MultiPolygon

    if geom is None or geom.is_empty:
        return None
    try:
        if not geom.is_valid:
            geom = shapely.make_valid(geom)
        if simplify_degrees > 0:
            geom = shapely.simplify(geom, simplify_degrees, preserve_topology=True)
        # Redondear después de reparar: sobre una geometría inválida GEOS falla (TopologyException).
        geom = shapely.set_precision(geom, PRECISION_DEGREES)
        if not geom.is_valid:
            geom = shapely.make_valid(geom)
    except shapely.errors.GEOSException:
        return None
    polygons = [p for p in _polygons(geom) if not p.is_empty and p.area > 0]
    return MultiPolygon(polygons) if polygons else None


def clean_geometries(frame, simplify_m: float = 0.0):
    import geopandas as gpd

    tolerance = simplify_m / METERS_PER_DEGREE
    cleaned = gpd.GeoSeries([clean_geometry(g, tolerance) for g in frame.geometry], index=frame.index, crs="EPSG:4326")
    frame = frame.set_geometry(cleaned)
    return frame[frame.geometry.notna()]


def canonical_or_none(value) -> str | None:
    try:
        return normalize_smp(value)
    except (TypeError, ValueError):
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--file", required=True, type=Path, help="Archivo descargado de BA Data (Parcelas)")
    parser.add_argument("--layer")
    parser.add_argument("--smp-field", help="Columna SMP si no se detecta sola")
    parser.add_argument("--wkt-field", help="Columna WKT (solo CSV)")
    parser.add_argument("--version-label", help="Por defecto geometria-<published-at o fecha del archivo>")
    parser.add_argument("--published-at", type=date.fromisoformat, help="Fecha de publicación del dataset (AAAA-MM-DD)")
    parser.add_argument("--simplify-m", type=float, default=0.05,
                        help="Tolerancia de simplificación en metros (0 = sin simplificar). Por defecto 0.05")
    parser.add_argument("--source-version-id", type=int,
                        help="Versión existente de 'parcelas' (si el archivo es la misma publicación que cargó parcels)")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--database-url")
    target.add_argument("--use-env-database-url", action="store_true", help="DATABASE_URL desde .env")
    parser.add_argument("--confirm-production", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="Leer, validar y vincular sin escribir")
    args = parser.parse_args()

    if not args.file.is_file():
        raise SystemExit(f"No existe el archivo {args.file}")
    if args.use_env_database_url:
        args.database_url = settings.require_database_url()
    print(f"Destino: {urlparse(args.database_url).hostname}")  # nunca la URL completa (contiene la clave)
    check_target(args.database_url, args.confirm_production)

    started = time.monotonic()
    frame = read_frame(args.file, args.layer, args.smp_field, args.wkt_field)
    read_count = len(frame)
    frame = clean_geometries(frame, args.simplify_m)
    without_polygon = read_count - len(frame)
    frame = frame.assign(smp=[canonical_or_none(v) for v in frame["smp_raw"]])
    invalid_smp = int(frame["smp"].isna().sum())
    frame = frame[frame["smp"].notna()]
    counts = Counter(frame["smp"])
    duplicated = {smp for smp, n in counts.items() if n > 1}
    frame = frame[~frame["smp"].isin(duplicated)]
    print(f"Leídas {read_count} filas · sin polígono {without_polygon} · SMP inválido {invalid_smp}"
          f" · SMP repetidos omitidos {len(duplicated)} ({sum(counts[s] for s in duplicated)} filas)"
          f" · {time.monotonic() - started:.0f} s")

    with psycopg.connect(args.database_url) as conn, conn.cursor() as cur:
        cur.execute("SELECT id, smp FROM public.parcels WHERE smp IS NOT NULL")
        parcel_ids: dict[str, int] = {}
        for parcel_id, smp in cur.fetchall():
            key = canonical_or_none(smp)
            if key:
                parcel_ids[key] = parcel_id
        frame = frame.assign(parcel_id=[parcel_ids.get(s) for s in frame["smp"]])
        unmatched = frame[frame["parcel_id"].isna()]
        matched = frame[frame["parcel_id"].notna()]
        coverage = 100 * len(matched) / len(parcel_ids) if parcel_ids else 0
        print(f"Vinculadas {len(matched)} · sin parcela en la base {len(unmatched)}"
              f" · cobertura de parcels {coverage:.1f} % ({len(parcel_ids)} parcelas)")
        if len(unmatched):
            print("  Ejemplos sin parcela:", ", ".join(unmatched["smp"].head(5)))
        wkb = [g.wkb for g in matched.geometry]
        print(f"Tamaño WKB aproximado: {sum(map(len, wkb)) / 1e6:.1f} MB (+ índice GiST)")
        if args.dry_run:
            print("DRY-RUN: no se escribió nada.")
            return 0
        if not len(matched):
            raise SystemExit("Ninguna geometría vinculada: revisar la columna SMP.")

        if args.source_version_id:
            cur.execute(
                """SELECT sv.id, sv.version_label FROM public.source_versions sv
                   JOIN public.sources s ON s.id = sv.source_id
                   WHERE sv.id = %s AND s.code = 'parcelas'""",
                (args.source_version_id,),
            )
            row = cur.fetchone()
            if not row:
                raise SystemExit(f"La versión {args.source_version_id} no existe o no es de la fuente 'parcelas'.")
            version_id, label = row
        else:
            version_id, label = register_version(cur, args)
        write_geometries(cur, matched, wkb, version_id)
        written = cur.rowcount
        conn.commit()
        cur.execute("ANALYZE public.parcel_geometries")
        cur.execute("SELECT count(*), pg_size_pretty(pg_total_relation_size('public.parcel_geometries')) FROM public.parcel_geometries")
        total, size = cur.fetchone()
    print(f"OK: versión {label} (id {version_id}) · {written} filas nuevas o actualizadas · "
          f"{total} geometrías en la base · tabla + índice {size} · {time.monotonic() - started:.0f} s")
    return 0


def register_version(cur, args) -> tuple[int, str]:
    label = args.version_label or f"geometria-{(args.published_at or date.fromtimestamp(args.file.stat().st_mtime)).isoformat()}"
    cur.execute("SELECT id FROM public.sources WHERE code = 'parcelas'")
    row = cur.fetchone()
    if not row:
        raise SystemExit("No existe la fuente 'parcelas' en sources.")
    cur.execute(
        """
        INSERT INTO public.source_versions (source_id, version_label, checksum_sha256, published_at, status)
        VALUES (%s, %s, %s, %s, 'ingested')
        ON CONFLICT (source_id, version_label) DO UPDATE SET checksum_sha256 = EXCLUDED.checksum_sha256
        RETURNING id
        """,
        (row[0], label, file_sha256(args.file), args.published_at),
    )
    return cur.fetchone()[0], label


def write_geometries(cur, matched, wkb: list[bytes], version_id: int) -> None:
    cur.execute("CREATE TEMP TABLE _parcel_geoms (parcel_id bigint, wkb bytea, checksum text) ON COMMIT DROP")
    with cur.copy("COPY _parcel_geoms (parcel_id, wkb, checksum) FROM STDIN") as copy:
        for parcel_id, data in zip(matched["parcel_id"], wkb, strict=True):
            copy.write_row((int(parcel_id), data, hashlib.sha256(data).hexdigest()))
    cur.execute(
        """
        INSERT INTO public.parcel_geometries (parcel_id, geom, source_version_id, checksum_sha256, loaded_at)
        SELECT parcel_id, ST_Multi(ST_SetSRID(ST_GeomFromWKB(wkb), 4326)), %s, checksum, NOW()
        FROM _parcel_geoms
        ON CONFLICT (parcel_id) DO UPDATE
           SET geom = EXCLUDED.geom, source_version_id = EXCLUDED.source_version_id,
               checksum_sha256 = EXCLUDED.checksum_sha256, loaded_at = NOW()
           WHERE parcel_geometries.checksum_sha256 IS DISTINCT FROM EXCLUDED.checksum_sha256
              OR parcel_geometries.source_version_id IS DISTINCT FROM EXCLUDED.source_version_id
        """,
        (version_id,),
    )


if __name__ == "__main__":
    raise SystemExit(main())
