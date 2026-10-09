#!/usr/bin/env python3
"""
SGI - Carga/sincroniza los 48 barrios oficiales de CABA y su comuna.

Fuente oficial:
https://data.buenosaires.gob.ar/dataset/barrios

Acepta barrios.shp o el ZIP oficial.
No elimina barrios existentes ni toca parcels directamente.
Después de ejecutarlo, volver a ejecutar la ingesta de parcelas para resolver
parcels.barrio_id sobre el catálogo completo.
"""
from __future__ import annotations

import argparse
import re
import sys
import tempfile
import unicodedata
import zipfile
from pathlib import Path

import geopandas as gpd
from app.core.database import close_sync_pool, open_sync_pool, sync_connection


def norm(value: object) -> str:
    text = "" if value is None else str(value)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.strip().casefold()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def clean(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def extract_shp(path: Path, tmp: Path) -> Path:
    if path.suffix.lower() == ".shp":
        return path
    with zipfile.ZipFile(path) as zf:
        members = [n for n in zf.namelist() if n.lower().endswith(".shp")]
        if len(members) != 1:
            raise RuntimeError(f"ZIP barrios: se esperaba 1 SHP y hay {len(members)}")
        zf.extractall(tmp)
        return tmp / members[0]


def resolve(fields: list[str], *candidates: str) -> str:
    by_norm = {norm(f): f for f in fields}
    for c in candidates:
        if norm(c) in by_norm:
            return by_norm[norm(c)]
    raise RuntimeError(f"No se encontró {candidates}; campos={fields}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("input_path", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="sgi_barrios_") as tmp_name:
        shp = extract_shp(args.input_path, Path(tmp_name))
        gdf = gpd.read_file(shp)
        if gdf.empty:
            raise RuntimeError("La capa de barrios está vacía")

        fields = list(gdf.columns)
        name_field = resolve(fields, "nombre", "barrio", "name")
        comuna_field = resolve(fields, "comuna", "comuna_id")

        rows = []
        seen = set()
        for _, row in gdf.iterrows():
            name = clean(row[name_field])
            comuna = row[comuna_field]
            if not name or comuna is None:
                continue
            comuna_id = int(float(comuna))
            key = norm(name)
            if key in seen:
                raise RuntimeError(f"Barrio duplicado: {name}")
            seen.add(key)
            rows.append((name, comuna_id))

        if len(rows) < 40:
            raise RuntimeError(f"Se esperaban los 48 barrios oficiales; se encontraron {len(rows)}")

        print(f"Barrios leídos: {len(rows)}")
        print(f"Comunas detectadas: {sorted({r[1] for r in rows})}")

        open_sync_pool()
        try:
            with sync_connection() as conn:
                with conn.cursor() as cur:
                    # Catálogo oficial de comunas. No tocamos geometrías porque la tabla final no las necesita.
                    for comuna_id in sorted({r[1] for r in rows}):
                        cur.execute(
                            """
                            INSERT INTO public.comunas(id, name)
                            VALUES (%s, %s)
                            ON CONFLICT (id)
                            DO UPDATE SET name = EXCLUDED.name
                            """,
                            (comuna_id, f"Comuna {comuna_id}"),
                        )

                    # Reconciliación por nombre normalizado. Conserva los IDs internos existentes.
                    cur.execute("SELECT id, name FROM public.barrios")
                    existing = {norm(name): barrio_id for barrio_id, name in cur.fetchall()}

                    inserted = 0
                    updated = 0
                    for name, comuna_id in rows:
                        hit = existing.get(norm(name))
                        if hit is None:
                            cur.execute(
                                """
                                INSERT INTO public.barrios(name, comuna_id)
                                VALUES (%s, %s)
                                RETURNING id
                                """,
                                (name, comuna_id),
                            )
                            existing[norm(name)] = cur.fetchone()[0]
                            inserted += 1
                        else:
                            cur.execute(
                                "UPDATE public.barrios SET name=%s, comuna_id=%s WHERE id=%s",
                                (name, comuna_id, hit),
                            )
                            updated += 1

                    cur.execute("SELECT COUNT(*) FROM public.barrios")
                    total = cur.fetchone()[0]
                    print(f"Barrios en DB: {total}")

                    if total < 48:
                        raise RuntimeError(f"La DB sigue teniendo solo {total} barrios")

                    if args.dry_run:
                        conn.rollback()
                        print("DRY-RUN: no se modificó la DB")
                        return 0

            conn.commit()
            print(f"OK: insertados={inserted}, actualizados={updated}")
            print("Ahora volver a ejecutar la ingesta de parcelas para completar barrio_id.")
        except Exception:
            raise
        finally:
            close_sync_pool()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
