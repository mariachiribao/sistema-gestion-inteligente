BEGIN;
-- ============================================================
-- FASE 3 / INTEGRIDAD RELACIONAL + ÍNDICES DE FK
--
-- Reglas:
-- * las tablas territoriales se relacionan entre sí por SMP como
--   clave de negocio, pero mantienen source_version_id independiente;
-- * la tabla puente activity_procedures es la autoridad de la
--   relación actividad -> procedimiento;
-- * cuando procedure_rules se limita a una actividad concreta,
--   se exige que esa combinación exista en activity_procedures.
-- ============================================================

-- ------------------------------------------------------------
-- 1. activity_procedures: índices para las FK inversas
-- ------------------------------------------------------------
CREATE INDEX IF NOT EXISTS ix_activity_procedures_procedure
    ON public.activity_procedures(procedure_id);
CREATE INDEX IF NOT EXISTS ix_activity_procedures_source_version
    ON public.activity_procedures(source_version_id);
ALTER TABLE public.activity_procedures
    DROP CONSTRAINT IF EXISTS activity_procedures_decision_ready_check;
ALTER TABLE public.activity_procedures
    ADD CONSTRAINT activity_procedures_decision_ready_check
    CHECK (NOT decision_ready OR mapping_status = 'official');
CREATE INDEX IF NOT EXISTS ix_activities_source_version
    ON public.activities(source_version_id)
    WHERE source_version_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_activity_aliases_source_version
    ON public.activity_aliases(source_version_id)
    WHERE source_version_id IS NOT NULL;
-- ------------------------------------------------------------
-- 2. source_versions: FK hacia sources
-- ------------------------------------------------------------
CREATE INDEX IF NOT EXISTS ix_source_versions_source
    ON public.source_versions(source_id);
-- ------------------------------------------------------------
-- 3. procedures y relaciones dependientes
-- ------------------------------------------------------------
CREATE INDEX IF NOT EXISTS ix_procedures_source_version
    ON public.procedures(source_version_id)
    WHERE source_version_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_procedure_rules_source_version
    ON public.procedure_rules(source_version_id);
CREATE INDEX IF NOT EXISTS ix_procedure_requirements_procedure
    ON public.procedure_requirements(procedure_id);
CREATE INDEX IF NOT EXISTS ix_procedure_documents_procedure
    ON public.procedure_documents(procedure_id);
CREATE INDEX IF NOT EXISTS ix_procedure_steps_procedure
    ON public.procedure_steps(procedure_id);
-- ------------------------------------------------------------
-- 4. Integridad actividad -> procedimiento -> regla
--
-- activity_id es nullable porque una regla puede aplicar al
-- procedimiento independientemente de la actividad. Si se informa,
-- la combinación completa debe existir en activity_procedures.
-- ------------------------------------------------------------
ALTER TABLE public.procedure_rules
    DROP CONSTRAINT IF EXISTS procedure_rules_activity_procedure_fkey;
ALTER TABLE public.procedure_rules
    ADD CONSTRAINT procedure_rules_activity_procedure_fkey
    FOREIGN KEY (activity_id, procedure_id, source_version_id)
    REFERENCES public.activity_procedures(
        activity_id,
        procedure_id,
        source_version_id
    )
    ON DELETE CASCADE;
-- ------------------------------------------------------------
-- 5. Evidencia: acelerar FK hacia document_chunks
-- ------------------------------------------------------------
CREATE INDEX IF NOT EXISTS ix_query_evidence_document_chunk
    ON public.query_evidence(document_chunk_id)
    WHERE document_chunk_id IS NOT NULL;
-- ------------------------------------------------------------
-- 6. Documentos hijos: evitar autorreferencia inmediata
-- ------------------------------------------------------------
ALTER TABLE public.documents
    DROP CONSTRAINT IF EXISTS documents_parent_not_self_check;
ALTER TABLE public.documents
    ADD CONSTRAINT documents_parent_not_self_check
    CHECK (parent_document_id IS NULL OR parent_document_id <> id);
-- ------------------------------------------------------------
-- 7. Requisitos/documentos/pasos: toda fila publicada debe tener
-- una versión de origen explícita.
-- ------------------------------------------------------------
DO $$
DECLARE
    table_name TEXT;
    null_count BIGINT;
BEGIN
    FOREACH table_name IN ARRAY ARRAY[
        'procedure_requirements',
        'procedure_documents',
        'procedure_steps'
    ] LOOP
        EXECUTE format(
            'SELECT COUNT(*) FROM public.%I WHERE source_version_id IS NULL',
            table_name
        ) INTO null_count;

        IF null_count > 0 THEN
            RAISE EXCEPTION
                'No se puede endurecer source_version_id en %: % filas sin proveniencia.',
                table_name,
                null_count;
        END IF;
    END LOOP;
END $$;
ALTER TABLE public.procedure_requirements
    ALTER COLUMN source_version_id SET NOT NULL;
ALTER TABLE public.procedure_documents
    ALTER COLUMN source_version_id SET NOT NULL;
ALTER TABLE public.procedure_steps
    ALTER COLUMN source_version_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_procedure_requirements_source_version
    ON public.procedure_requirements(source_version_id);
CREATE INDEX IF NOT EXISTS ix_procedure_documents_source_version
    ON public.procedure_documents(source_version_id);
CREATE INDEX IF NOT EXISTS ix_procedure_steps_source_version
    ON public.procedure_steps(source_version_id);
-- ------------------------------------------------------------
-- 8. Limpieza de índices redundantes / exactos
-- ------------------------------------------------------------
-- El índice UNIQUE (source_version_id, source_record_id) ya cubre
-- las búsquedas por source_version_id en las tablas territoriales.
-- No crear duplicados innecesarios.

COMMIT;
