"""Aplica el baseline del schema MVP definitivo a una base vacía.

No mantiene una tabla interna de migraciones: Supabase/los archivos de migración
son la fuente de verdad del versionado estructural.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from psycopg import connect

from app.core.config import settings

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "SGI_SCHEMA_MVP_FINAL.sql"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Permite aplicar el baseline destructivo sobre tablas del modelo SGI.",
    )
    args = parser.parse_args()

    sql = SCHEMA.read_text(encoding="utf-8")

    with connect(settings.database_url) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT to_regclass('public.sources')")
            exists = cur.fetchone()[0] is not None
            if exists and not args.reset:
                raise SystemExit(
                    "El schema SGI ya existe. No se ejecuta el baseline destructivo; "
                    "usa --reset solo sobre una base reconstruible."
                )
            cur.execute(sql)
        conn.commit()

    print(f"Schema MVP definitivo aplicado desde {SCHEMA.name}.")


if __name__ == "__main__":
    main()
