BEGIN;

ALTER TABLE geocoding_cache
    ADD COLUMN IF NOT EXISTS source_version_id BIGINT REFERENCES source_versions(id);

UPDATE geocoding_cache gc
SET source_version_id = sv.id
FROM source_versions sv
JOIN sources s ON s.id = sv.source_id
WHERE s.code = 'usig'
  AND sv.status = 'active'
  AND gc.provider = 'USIG'
  AND gc.source_version_id IS NULL;

CREATE INDEX IF NOT EXISTS ix_geocoding_cache_expires_at
    ON geocoding_cache(expires_at)
    WHERE expires_at IS NOT NULL;

CREATE INDEX IF NOT EXISTS ix_query_evidence_source_version
    ON query_evidence(source_version_id);

INSERT INTO schema_migrations(version) VALUES(4) ON CONFLICT DO NOTHING;
COMMIT;
