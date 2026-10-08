"""Aplica migraciones SQL pendientes en orden, evitando ejecuciones concurrentes."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import psycopg
from psycopg.rows import tuple_row

from app.core.config import settings

MIGRATION_RE = re.compile(r"^(?P<version>\d+)_.*\.sql$")
MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "db" / "migrations"
LOCK_KEY = 741_230_451


def migration_files() -> list[tuple[int, Path]]:
    result: list[tuple[int, Path]] = []
    for path in MIGRATIONS_DIR.glob("*.sql"):
        match = MIGRATION_RE.match(path.name)
        if not match:
            raise ValueError(f"Nombre de migración inválido: {path.name}")
        result.append((int(match.group("version")), path))

    result.sort(key=lambda item: item[0])
    versions = [version for version, _ in result]
    if len(versions) != len(set(versions)):
        raise ValueError("Hay dos migraciones con la misma versión.")
    return result


def applied_versions(conn: psycopg.Connection) -> set[int]:
    try:
        rows = conn.execute("SELECT version FROM schema_migrations", binary=False).fetchall()
    except psycopg.errors.UndefinedTable:
        conn.rollback()
        return set()
    return {int(version) for (version,) in rows}


def checksum(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    files = migration_files()
    database_url = settings.require_database_url()

    with psycopg.connect(database_url, row_factory=tuple_row, autocommit=True) as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", (LOCK_KEY,))
        try:
            applied = applied_versions(conn)
            pending = [(version, path) for version, path in files if version not in applied]

            if not pending:
                print("Base de datos actualizada. No hay migraciones pendientes.")
                return

            for version, path in pending:
                print(f"Aplicando {path.name}...")
                conn.execute(path.read_text(encoding="utf-8"))
                print(f"OK: migración {version} aplicada.")

            final = applied_versions(conn)
            missing = [version for version, _ in files if version not in final]
            if missing:
                raise RuntimeError(f"La base quedó con migraciones pendientes: {missing}")
        finally:
            conn.execute("SELECT pg_advisory_unlock(%s)", (LOCK_KEY,))

    print("Migraciones completadas.")


if __name__ == "__main__":
    main()
