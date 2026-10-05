"""Protege contratos estructurales importantes de las migraciones y el runtime."""

import re
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "db" / "migrations"
SUPABASE_DIR = Path(__file__).resolve().parents[1] / "supabase" / "migrations"


def test_migrations_have_unique_monotonic_versions():
    versions = []
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        match = re.match(r"^(\d+)_", path.name)
        assert match, f"Nombre de migración inválido: {path.name}"
        versions.append(int(match.group(1)))
    assert versions == sorted(set(versions))
    assert versions and versions[0] == 1


def test_initial_migration_contains_required_extensions():
    sql = (MIGRATIONS_DIR / "001_initial.sql").read_text(encoding="utf-8")
    for extension in ("postgis", "vector", "pg_trgm", "pgcrypto", "unaccent"):
        assert f"CREATE EXTENSION IF NOT EXISTS {extension}" in sql


def test_embedding_migration_contains_lease_contract():
    sql = (MIGRATIONS_DIR / "002_embedding_claims.sql").read_text(encoding="utf-8")
    for token in ("embedding_claim_token", "embedding_claimed_at", "embedding_status"):
        assert token in sql


def test_provenance_migration_preserves_history():
    sql = (MIGRATIONS_DIR / "003_provenance_and_audit.sql").read_text(encoding="utf-8")
    assert "ON DELETE SET NULL" in sql
    assert "uq_parcels_source_smp" in sql


def test_runtime_hardening_migration_adds_cache_provenance_and_cleanup_index():
    sql = (MIGRATIONS_DIR / "004_runtime_hardening.sql").read_text(encoding="utf-8")
    assert "source_version_id" in sql
    assert "ix_geocoding_cache_expires_at" in sql


def test_supabase_migration_contract_contains_runtime_columns():
    sql = "\n".join(path.read_text(encoding="utf-8") for path in SUPABASE_DIR.glob("*.sql"))
    for token in (
        "source_version_id",
        "embedding_status",
        "embedding_claim_token",
        "zona_1",
        "cpu_base",
    ):
        assert token in sql


def test_rag_reference_key_uses_stable_chunk_index():
    rag_path = Path(__file__).resolve().parents[1] / "app" / "repositories" / "rag.py"
    source = rag_path.read_text(encoding="utf-8")
    assert '"reference_key": f"{row[2]}#chunk-{row[1]}"' in source
