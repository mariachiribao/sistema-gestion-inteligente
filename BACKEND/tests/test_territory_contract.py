"""Protege contratos estructurales importantes de las migraciones."""

import re
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "db" / "migrations"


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


def test_rag_reference_key_uses_stable_chunk_index():
    rag_path = Path(__file__).resolve().parents[1] / "app" / "repositories" / "rag.py"
    source = rag_path.read_text(encoding="utf-8")
    assert 'f"{row[2]}#chunk-{row[1]}"' in source


def test_urban_simplification_migration_preserves_raw_and_curated_fields():
    path = MIGRATIONS_DIR / "005_simplify_urban_parcel_rules.sql"
    sql = path.read_text(encoding="utf-8")
    assert "COALESCE(raw, '{}'::jsonb)" in sql
    for token in (
        "DROP COLUMN IF EXISTS uni_edif_1",
        "DROP COLUMN IF EXISTS dist_1_grp",
        "DROP COLUMN IF EXISTS microcentr",
    ):
        assert token in sql


def test_supabase_runtime_migrations_cover_embedding_claims():
    path = MIGRATIONS_DIR.parents[1] / "supabase" / "migrations" / "20261005094000_004_embedding_claims.sql"
    sql = path.read_text(encoding="utf-8")
    for token in ("embedding_status", "embedding_claim_token", "embedding_attempts", "embedding_error"):
        assert token in sql



def test_urban_ingestion_declares_curated_columns_only():
    from pathlib import Path

    source = (Path(__file__).resolve().parents[1] / "scripts" / "ingest_csv.py").read_text(encoding="utf-8")
    for token in ("uso_1", "uso_2", "uso_3", "zona_1", "zona_2", "cpu_base", "cpu_obs"):
        assert f'"{token}"' in source
    assert '"uni_edif_1"' not in source
    assert '"dist_1_grp"' not in source
