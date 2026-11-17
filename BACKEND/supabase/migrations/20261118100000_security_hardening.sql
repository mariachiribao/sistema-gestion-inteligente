-- =============================================================================
-- SGI — Endurecimiento de privilegios e índices de FK (v0.4.0)
--
-- Contexto (docs/AUDITORIA_BD.md §1):
--   * RLS ya está habilitado en todas las tablas de `public`, sin políticas: el
--     backend se conecta como `postgres` y no se ve afectado.
--   * `anon` y `authenticated` conservaban TRUNCATE/REFERENCES/TRIGGER/MAINTAIN
--     en todas las tablas. TRUNCATE no está sujeto a RLS.
--   * Los default privileges del rol `postgres` en `public` otorgaban esos mismos
--     privilegios a `anon`/`authenticated` en cada tabla nueva.
--
-- Esta migración:
--   1. Revoca todo privilegio de `anon`/`authenticated` sobre tablas, secuencias y
--      funciones de `public` (la API REST de Supabase no se usa: el frontend
--      consume solo el backend FastAPI).
--   2. Revoca los default privileges equivalentes del rol `postgres`.
--   3. Re-asegura RLS (idempotente) en las tablas propias de `public`.
--   4. Agrega índices para FKs consultadas por el flujo (auditoría y RAG).
--
-- No toca `service_role` (rol administrativo de Supabase, fuera del alcance) ni
-- los default privileges de `supabase_admin` (no modificables desde `postgres`;
-- ver recomendación de quitar `public` de "Exposed schemas" en el panel).
-- No modifica ni borra datos.
-- =============================================================================

-- 1. Privilegios actuales ------------------------------------------------------
REVOKE ALL ON ALL TABLES    IN SCHEMA public FROM anon, authenticated;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM anon, authenticated;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM anon, authenticated;

-- 2. Privilegios por defecto de objetos futuros creados por `postgres` -----------
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public REVOKE ALL ON TABLES    FROM anon, authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public REVOKE ALL ON SEQUENCES FROM anon, authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public REVOKE ALL ON FUNCTIONS FROM anon, authenticated;

-- 3. RLS en todas las tablas propias de `public` (no toca tablas de extensiones) --
DO $$
DECLARE
    t record;
BEGIN
    FOR t IN
        SELECT c.relname
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public'
          AND c.relkind IN ('r', 'p')
          AND NOT c.relrowsecurity
          AND pg_get_userbyid(c.relowner) = current_user
          AND NOT EXISTS (
              SELECT 1 FROM pg_depend d
              WHERE d.objid = c.oid AND d.deptype = 'e'
          )
    LOOP
        EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t.relname);
    END LOOP;
END
$$;

-- 4. Índices de FK usados por auditoría y RAG ------------------------------------
-- (tablas chicas: CREATE INDEX es instantáneo y no requiere CONCURRENTLY)
CREATE INDEX IF NOT EXISTS ix_query_evidence_document_chunk
    ON public.query_evidence (document_chunk_id)
    WHERE document_chunk_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS ix_query_runs_activity
    ON public.query_runs (activity_id)
    WHERE activity_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS ix_document_chunks_embedding_model
    ON public.document_chunks (embedding_model_id)
    WHERE embedding_model_id IS NOT NULL;

COMMENT ON TABLE public.activity_aliases IS
    'Alias de actividades. source_version_id NULL = alias definido por el equipo (p. ej. "Cafetería" provisional), sin respaldo en una fuente oficial; nunca se presenta como equivalencia normativa.';
