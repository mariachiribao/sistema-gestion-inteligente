BEGIN;

-- Conserva distintas versiones de la misma parcela sin perder el historial de origen.
ALTER TABLE parcels
    DROP CONSTRAINT IF EXISTS parcels_smp_key;

CREATE UNIQUE INDEX IF NOT EXISTS uq_parcels_source_smp
    ON parcels(source_version_id, smp);
DROP INDEX IF EXISTS ix_parcels_smp;
CREATE INDEX ix_parcels_smp
    ON parcels(smp, source_version_id DESC);

-- Una reingesta reemplaza chunks de un documento. La evidencia histórica no debe desaparecer
-- ni bloquear la reingesta; conserva reference_key/source_version_id y deja el FK en NULL.
ALTER TABLE query_evidence
    DROP CONSTRAINT IF EXISTS query_evidence_document_chunk_id_fkey;

ALTER TABLE query_evidence
    ADD CONSTRAINT query_evidence_document_chunk_id_fkey
    FOREIGN KEY (document_chunk_id)
    REFERENCES document_chunks(id)
    ON DELETE SET NULL;

INSERT INTO schema_migrations(version) VALUES (3) ON CONFLICT DO NOTHING;
COMMIT;
