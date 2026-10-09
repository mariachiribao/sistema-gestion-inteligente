"""Protege el contrato territorial y su alineación con el schema definitivo."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = (ROOT / "SGI_SCHEMA_MVP_FINAL.sql").read_text(encoding="utf-8")


def test_territory_repository_uses_parcel_id_relations():
    source = (ROOT / "app/repositories/territory.py").read_text(encoding="utf-8")
    assert "upr.parcel_id = %s" in source
    assert "lu.parcel_id = %s" in source
    assert "seccion" not in source
    assert "manzana" not in source
    assert "raw" not in source


def test_territory_schema_does_not_duplicate_cadastral_parts():
    parcels_body = SCHEMA.split("CREATE TABLE parcels (", 1)[1].split("CREATE INDEX ix_parcels_geometry", 1)[0]
    urban_body = SCHEMA.split("CREATE TABLE urban_parcel_rules (", 1)[1].split("CREATE TABLE parcel_special_districts", 1)[0]
    assert "seccion" not in parcels_body.lower()
    assert "manzana" not in parcels_body.lower()
    assert "parcela" not in urban_body.lower()


def test_territory_schema_keeps_special_districts_separately():
    assert "CREATE TABLE parcel_special_districts" in SCHEMA
    assert "dist_1_grp" not in SCHEMA
    assert "dist_4_esp" not in SCHEMA


def test_postgis_check_is_implemented():
    source = (ROOT / "app/repositories/territory.py").read_text(encoding="utf-8")
    assert "async def postgis_point_check" in source
    assert "ST_Covers" in source


def test_final_ingestion_targets_only_final_columns():
    source = (ROOT / "scripts" / "ingest_csv.py").read_text(encoding="utf-8")
    assert "raw" not in source
    assert "zona_1" not in source
    assert "cpu_base" not in source
    urban = (ROOT / "ingestion" / "ingest_codigo_urbanistico.py").read_text(encoding="utf-8")
    assert "INSERT INTO parcels(smp, partida_ma, barrio_id, geometry, source_version_id)" not in urban
    assert "INSERT INTO urban_parcel_rules" in urban


def test_rag_and_pdf_ingestion_do_not_store_chunk_metadata_duplicates():
    rag = (ROOT / "app/repositories/rag.py").read_text(encoding="utf-8")
    pdf = (ROOT / "ingestion/ingest_pdf.py").read_text(encoding="utf-8")
    assert "dc.metadata" not in rag
    assert "metadata =" not in pdf
    assert "metadata)" not in pdf
    assert "content_tsv" not in rag
