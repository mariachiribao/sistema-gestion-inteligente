"""Inspecciona migraciones locales sin aplicar SQL ni modificar la base.

Desde el 17/11/2026 el historial parte de `*_baseline_production.sql` (ver
docs/sql/AUDITORIA_BD.md §4); las migraciones previas están en
supabase/migrations_archive/ y no deben aplicarse. La alineación con el
historial remoto se verifica con la CLI de Supabase antes de cualquier push.
Este script es un preflight local, no un migrador SQL propio.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "supabase" / "migrations"
VERSION_RE = re.compile(r"^(\d{12,14})_.*\.sql$")
# Sentencias reales al inicio de línea (no GRANT ... TRUNCATE ni comentarios).
DESTRUCTIVE_RE = re.compile(r"^\s*(DROP\s+TABLE|TRUNCATE)\b", re.IGNORECASE | re.MULTILINE)


def main() -> int:
    if not MIGRATIONS.is_dir():
        print(f"ERROR: no existe {MIGRATIONS}")
        return 1

    files = sorted(MIGRATIONS.glob("*.sql"))
    if not files:
        print("ERROR: no hay migraciones SQL en supabase/migrations.")
        return 1

    versions: set[str] = set()
    destructive: list[str] = []
    malformed: list[str] = []
    print("SGI migration preflight — SOLO LECTURA")
    print("Este comando no abre una conexión ni ejecuta sentencias SQL.\n")
    for path in files:
        match = VERSION_RE.match(path.name)
        if not match:
            malformed.append(path.name)
        else:
            version = match.group(1)
            if version in versions:
                print(f"ERROR: versión duplicada {version}: {path.name}")
                return 1
            versions.add(version)
        sql = path.read_text(encoding="utf-8", errors="replace")
        if DESTRUCTIVE_RE.search(sql):
            destructive.append(path.name)
        print(f"  {'DESTRUCTIVA' if path.name in destructive else 'revisada'}  {path.name}")

    if malformed:
        print("\nERROR: nombres no versionados: " + ", ".join(malformed))
        return 1
    print(f"\nMigraciones locales: {len(files)}")
    if destructive:
        print("\nATENCIÓN: contienen DROP TABLE/TRUNCATE y no deben reejecutarse sobre la BD cargada:")
        for filename in destructive:
            print(f"  - {filename}")
    print("\nSiguiente paso manual seguro:")
    print("  1. supabase migration list --linked")
    print("  2. Verificar que cada migración destructiva ya figure aplicada en el historial remoto.")
    print("  3. Solo si el historial coincide, evaluar supabase db push --linked.")
    print("  4. Ejecutar python scripts/check_db.py y revisar errores/advertencias.")
    print("No utilizar un --reset ni ejecutar archivos de migración directamente con psql.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
