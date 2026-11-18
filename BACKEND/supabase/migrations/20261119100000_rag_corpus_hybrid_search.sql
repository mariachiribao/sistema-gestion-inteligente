-- =============================================================================
-- SGI — RAG: corpus normativo, búsqueda híbrida y auditoría del asistente (v0.4.0)
--
-- 1. f_unaccent(): envoltorio IMMUTABLE de unaccent (necesario para indexar).
-- 2. document_chunks: metadata jsonb, content_hash (re-ingesta idempotente) y
--    columna fts generada (español, sin acentos, incluye la ruta de encabezados).
-- 3. sources: display_code (etiqueta visible, p. ej. "F-03") y related_source_id
--    (relación con una fuente ya integrada, para no mostrar la misma norma dos veces).
-- 4. query_runs.parent_query_run_id: cada pregunta al asistente es una corrida
--    hija de la consulta territorial (trazabilidad de la conversación).
-- 5. match_document_chunks(): búsqueda híbrida vector (HNSW) + texto (GIN) con fusión RRF.
--    Devuelve también la similitud coseno: el umbral de "sin evidencia" se aplica
--    sobre ella (el puntaje RRF depende solo del ranking y no mide relevancia).
--
-- No modifica ni borra datos existentes. Los fragmentos del corpus se cargan con
-- scripts/ingest_corpus.py (datos, no esquema).
-- =============================================================================

SET search_path = public, extensions;

-- 1. unaccent inmutable --------------------------------------------------------
CREATE OR REPLACE FUNCTION public.f_unaccent(text)
RETURNS text
LANGUAGE sql
IMMUTABLE PARALLEL SAFE STRICT
SET search_path = public, extensions
AS $$ SELECT extensions.unaccent('extensions.unaccent'::regdictionary, $1) $$;

COMMENT ON FUNCTION public.f_unaccent(text) IS
    'unaccent() inmutable para índices y columnas generadas (diccionario fijo extensions.unaccent).';

-- 2. document_chunks -------------------------------------------------------------
ALTER TABLE public.document_chunks
    ADD COLUMN IF NOT EXISTS metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN IF NOT EXISTS content_hash text,
    ADD COLUMN IF NOT EXISTS fts tsvector GENERATED ALWAYS AS (
        to_tsvector('spanish'::regconfig, public.f_unaccent(coalesce(heading_path, '') || ' ' || content))
    ) STORED;

COMMENT ON COLUMN public.document_chunks.metadata IS
    'Metadatos del fragmento: source_code, display_code, layer (guia|fuente), article, step, url, cited_sources.';
COMMENT ON COLUMN public.document_chunks.content_hash IS
    'sha256 del texto embebido (título + contenido): permite re-ingestar solo lo que cambió.';

CREATE INDEX IF NOT EXISTS ix_document_chunks_fts
    ON public.document_chunks USING gin (fts);
CREATE INDEX IF NOT EXISTS ix_document_chunks_metadata
    ON public.document_chunks USING gin (metadata jsonb_path_ops);
CREATE INDEX IF NOT EXISTS ix_document_chunks_document_hash
    ON public.document_chunks (document_id, content_hash);

-- Reemplazado por fts (sin acentos e incluyendo heading_path).
DROP INDEX IF EXISTS public.ix_document_chunks_tsv;

-- 3. sources -------------------------------------------------------------------------
ALTER TABLE public.sources
    ADD COLUMN IF NOT EXISTS display_code text,
    ADD COLUMN IF NOT EXISTS related_source_id bigint REFERENCES public.sources (id);

CREATE UNIQUE INDEX IF NOT EXISTS uq_sources_display_code
    ON public.sources (display_code) WHERE display_code IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_sources_related_source
    ON public.sources (related_source_id) WHERE related_source_id IS NOT NULL;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_sources_not_self_related') THEN
        ALTER TABLE public.sources
            ADD CONSTRAINT ck_sources_not_self_related CHECK (related_source_id IS NULL OR related_source_id <> id);
    END IF;
END
$$;

COMMENT ON COLUMN public.sources.display_code IS 'Etiqueta visible de la fuente en citas (p. ej. "F-03").';
COMMENT ON COLUMN public.sources.related_source_id IS
    'Fuente ya integrada que representa la misma norma o trámite (p. ej. corpus F-01 ↔ codigo_urbanistico).';

-- 4. query_runs: conversación del asistente ------------------------------------------
ALTER TABLE public.query_runs
    ADD COLUMN IF NOT EXISTS parent_query_run_id uuid REFERENCES public.query_runs (id) ON DELETE CASCADE;

CREATE INDEX IF NOT EXISTS ix_query_runs_parent
    ON public.query_runs (parent_query_run_id) WHERE parent_query_run_id IS NOT NULL;

COMMENT ON COLUMN public.query_runs.parent_query_run_id IS
    'Para execution_mode=ai_assisted: consulta territorial sobre la que se hizo la pregunta.';

-- 5. Búsqueda híbrida ------------------------------------------------------------------
-- Cada rama va directo a su índice (HNSW para el vector, GIN para el texto); el filtro
-- de versión vigente se aplica al final sobre pocos candidatos (se piden match_count × 4).
-- El índice HNSW devuelve hasta hnsw.ef_search (40 por defecto) candidatos: con RAG_TOP_K > 10
-- (match_count × 4 > 40) habría que subir ef_search (requiere configurarlo en la base; ver docs/IA.md).
CREATE OR REPLACE FUNCTION public.match_document_chunks(
    query_embedding extensions.halfvec(1024),
    query_text      text,
    p_model_id      bigint,
    match_count     integer DEFAULT 8,
    p_filter        jsonb   DEFAULT '{}'::jsonb,
    rrf_k           integer DEFAULT 50
)
RETURNS TABLE (
    chunk_id          bigint,
    document_id       bigint,
    chunk_index       integer,
    heading_path      text,
    content           text,
    metadata          jsonb,
    source_version_id bigint,
    source_code       text,
    display_code      text,
    source_name       text,
    source_url        text,
    authority_level   text,
    vector_rank       integer,
    text_rank         integer,
    similarity        double precision,
    score             double precision
)
LANGUAGE sql
STABLE
SECURITY INVOKER
SET search_path = public, extensions
AS $$
    WITH sem AS (
        -- Patrón de pgvector: la subconsulta interna solo ordena por distancia con el mismo
        -- predicado del índice parcial HNSW (embedding IS NOT NULL), así el planner usa el
        -- índice en tablas grandes. Los filtros de modelo y metadata se aplican después,
        -- sobre esos candidatos (todos los fragmentos suelen ser del mismo modelo).
        SELECT c.id, row_number() OVER (ORDER BY c.dist) AS r
        FROM (
            SELECT d.id, d.embedding <=> query_embedding AS dist, d.embedding_model_id, d.metadata
            FROM public.document_chunks d
            WHERE d.embedding IS NOT NULL
            ORDER BY d.embedding <=> query_embedding
            LIMIT match_count * 4  -- ≤ hnsw.ef_search (40) con match_count = 8
        ) c
        WHERE c.embedding_model_id = p_model_id
          AND c.metadata @> p_filter
        ORDER BY c.dist
        LIMIT match_count * 4
    ),
    lex AS (
        SELECT hit.id, row_number() OVER (ORDER BY hit.rank DESC, hit.id) AS r
        FROM (
            SELECT d.id, ts_rank_cd(d.fts, q) AS rank
            FROM public.document_chunks d,
                 websearch_to_tsquery('spanish'::regconfig, public.f_unaccent(query_text)) AS q
            WHERE d.fts @@ q
              AND d.metadata @> p_filter
            ORDER BY rank DESC
            LIMIT match_count * 4
        ) hit
    ),
    fused AS (
        SELECT coalesce(sem.id, lex.id) AS id, sem.r AS vr, lex.r AS tr,
               coalesce(1.0 / (rrf_k + sem.r), 0) + coalesce(1.0 / (rrf_k + lex.r), 0) AS score
        FROM sem
        FULL OUTER JOIN lex ON lex.id = sem.id
    )
    SELECT dc.id, dc.document_id, dc.chunk_index, dc.heading_path, dc.content, dc.metadata,
           sv.id, s.code, s.display_code, s.name, coalesce(sr.uri, s.canonical_url), d.authority_level,
           f.vr::integer, f.tr::integer,
           -- Similitud coseno para todos (también los que llegaron solo por la vía léxica).
           CASE WHEN dc.embedding IS NOT NULL AND dc.embedding_model_id = p_model_id
                THEN (1 - (dc.embedding <=> query_embedding))::double precision END,
           f.score::double precision
    FROM fused f
    JOIN public.document_chunks dc  ON dc.id = f.id
    JOIN public.documents d         ON d.id = dc.document_id
    JOIN public.source_resources sr ON sr.id = d.source_resource_id
    JOIN public.source_versions sv  ON sv.id = sr.source_version_id
    JOIN public.sources s           ON s.id = sv.source_id
    WHERE sv.status IN ('active', 'ingested')
    ORDER BY f.score DESC, dc.id
    LIMIT match_count;
$$;

COMMENT ON FUNCTION public.match_document_chunks(extensions.halfvec, text, bigint, integer, jsonb, integer) IS
    'Búsqueda híbrida (pgvector + full-text sin acentos) con Reciprocal Rank Fusion. Filtra por modelo de embedding y metadata.';

-- Nada de la API REST de Supabase: solo el backend (rol postgres) ejecuta estas funciones.
REVOKE ALL ON FUNCTION public.f_unaccent(text) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.match_document_chunks(extensions.halfvec, text, bigint, integer, jsonb, integer)
    FROM PUBLIC, anon, authenticated;
