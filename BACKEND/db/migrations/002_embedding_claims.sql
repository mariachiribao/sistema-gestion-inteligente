BEGIN;


ALTER TABLE document_chunks
    ADD COLUMN IF NOT EXISTS embedding_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (embedding_status IN ('pending', 'processing', 'completed', 'failed'));
ALTER TABLE document_chunks
    ADD COLUMN IF NOT EXISTS embedding_claimed_at TIMESTAMPTZ;
ALTER TABLE document_chunks
    ADD COLUMN IF NOT EXISTS embedding_claim_token UUID;
ALTER TABLE document_chunks
    ADD COLUMN IF NOT EXISTS embedding_attempts INTEGER NOT NULL DEFAULT 0;
ALTER TABLE document_chunks
    ADD COLUMN IF NOT EXISTS embedding_error TEXT;

UPDATE document_chunks
SET embedding_status = CASE WHEN embedding IS NULL THEN 'pending' ELSE 'completed' END
WHERE embedding_status = 'pending';

CREATE INDEX IF NOT EXISTS ix_query_runs_request_id ON query_runs(request_id);

CREATE INDEX IF NOT EXISTS ix_chunks_embedding_pending
    ON document_chunks (id)
    WHERE embedding IS NULL AND embedding_status IN ('pending', 'failed');

CREATE INDEX IF NOT EXISTS ix_activity_alias_normalized ON activity_aliases(normalized_alias);

CREATE INDEX IF NOT EXISTS ix_chunks_embedding_claimed
    ON document_chunks (embedding_claimed_at)
    WHERE embedding_status = 'processing';

INSERT INTO schema_migrations(version) VALUES (2) ON CONFLICT DO NOTHING;
COMMIT;
