"""Protege el contrato estructural del schema MVP definitivo."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "SGI_SCHEMA_MVP_FINAL.sql"
MIGRATIONS_DIR = ROOT / "db" / "migrations"
SUPABASE_DIR = ROOT / "supabase" / "migrations"


def test_only_final_baseline_migration_exists():
    files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    assert [path.name for path in files] == ["001_schema_mvp_final.sql"]


def test_final_schema_does_not_depend_on_removed_extension_or_tables():
    sql = SCHEMA_PATH.read_text(encoding="utf-8")
    assert "CREATE EXTENSION IF NOT EXISTS pg_trgm" not in sql
    assert "schema_migrations" not in sql
    assert "raw JSONB" not in sql


def test_final_schema_has_canonical_territory_model():
    sql = SCHEMA_PATH.read_text(encoding="utf-8")
    assert "smp TEXT NOT NULL UNIQUE" in sql
    assert "parcel_id BIGINT NOT NULL" in sql
    assert "urban_parcel_rules" in sql
    assert "parcel_special_districts" in sql
    assert "resolved_parcel_id BIGINT" in sql


def test_final_schema_has_minimal_rag_contract():
    sql = SCHEMA_PATH.read_text(encoding="utf-8")
    assert "embedding halfvec(1024)" in sql
    assert "to_tsvector('spanish', content)" in sql
    assert "embedding_claim_token UUID" in sql
    assert "embedding_attempts INTEGER" in sql
    assert "CREATE INDEX ix_document_chunks_embedding_hnsw" in sql


def test_final_schema_seeds_operational_usig_version():
    sql = SCHEMA_PATH.read_text(encoding="utf-8")
    assert "INSERT INTO source_versions(source_id, version_label, status)" in sql
    assert "SELECT id, 'rest', 'active'" in sql
    assert "WHERE code = 'usig'" in sql


def test_supabase_baseline_matches_application_baseline():
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    supabase = (SUPABASE_DIR / "20261008100000_schema_mvp_final.sql").read_text(encoding="utf-8")
    assert supabase == schema


def test_rag_reference_key_uses_stable_chunk_index():
    rag_path = ROOT / "app" / "repositories" / "rag.py"
    source = rag_path.read_text(encoding="utf-8")
    assert 'f"{row[2]}#chunk-{row[1]}"' in source
