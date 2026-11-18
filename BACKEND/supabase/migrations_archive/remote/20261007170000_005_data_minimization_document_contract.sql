BEGIN;
-- ============================================================
-- FASE 3 / DATA MINIMIZATION + DOCUMENT CONTRACT
--
-- Esta migración se aplica antes de cargar los datasets reales.
-- Si alguna de las tablas territoriales ya tiene datos, aborta para
-- evitar pérdida accidental al quitar columnas heredadas/RAW.
-- ============================================================

DO $$
DECLARE
    table_name TEXT;
    row_count BIGINT;
BEGIN
    FOREACH table_name IN ARRAY ARRAY[
        'parcels',
        'urban_parcel_rules',
        'land_use_observations'
    ] LOOP
        EXECUTE format('SELECT COUNT(*) FROM public.%I', table_name) INTO row_count;
        IF row_count > 0 THEN
            RAISE EXCEPTION
                'Migración 005 abortada: public.% no está vacía (% filas). Revisar antes de quitar columnas legacy.',
                table_name,
                row_count;
        END IF;
    END LOOP;
END $$;
-- ------------------------------------------------------------
-- 1. FUENTES / VERSIONES: invariantes de proveniencia
-- ------------------------------------------------------------

CREATE UNIQUE INDEX IF NOT EXISTS uq_source_resources_version_uri
    ON public.source_resources(source_version_id, uri);
CREATE UNIQUE INDEX IF NOT EXISTS uq_source_versions_one_active
    ON public.source_versions(source_id)
    WHERE status = 'active';
ALTER TABLE public.source_versions
    DROP CONSTRAINT IF EXISTS source_versions_dates_check;
ALTER TABLE public.source_versions
    ADD CONSTRAINT source_versions_dates_check
    CHECK (
        effective_to IS NULL
        OR effective_from IS NULL
        OR effective_to >= effective_from
    );
-- ------------------------------------------------------------
-- 2. PARCELAS: modelo publicado mínimo
-- ------------------------------------------------------------

ALTER TABLE public.parcels
    ADD COLUMN IF NOT EXISTS source_record_id BIGINT;
ALTER TABLE public.parcels
    DROP COLUMN IF EXISTS attributes;
ALTER TABLE public.parcels
    ALTER COLUMN partida_ma TYPE BIGINT
    USING NULLIF(BTRIM(partida_ma::TEXT), '')::BIGINT;
UPDATE public.parcels
SET source_version_id = source_version_id
WHERE source_version_id IS NOT NULL;
ALTER TABLE public.parcels
    ALTER COLUMN source_record_id SET NOT NULL,
    ALTER COLUMN source_version_id SET NOT NULL,
    ALTER COLUMN geometry SET NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uq_parcels_source_record
    ON public.parcels(source_version_id, source_record_id);
DROP INDEX IF EXISTS ix_parcels_partida_ma;
CREATE INDEX IF NOT EXISTS ix_parcels_partida_ma
    ON public.parcels(partida_ma)
    WHERE partida_ma IS NOT NULL;
-- El índice espacial y la clave SMP se conservan desde migraciones anteriores.

-- ------------------------------------------------------------
-- 3. CÓDIGO URBANÍSTICO: sólo atributos territoriales vigentes del recurso
-- ------------------------------------------------------------

ALTER TABLE public.urban_parcel_rules
    ADD COLUMN IF NOT EXISTS source_record_id TEXT;
-- El dataset actual usa smp1 como identificador de parcela; se publica como smp.
-- La ingesta se encarga del mapeo antes de llegar aquí.

ALTER TABLE public.urban_parcel_rules
    DROP COLUMN IF EXISTS seccion,
    DROP COLUMN IF EXISTS manzana,
    DROP COLUMN IF EXISTS parcela,
    DROP COLUMN IF EXISTS ci_digital,
    DROP COLUMN IF EXISTS zona_1,
    DROP COLUMN IF EXISTS zona_2,
    DROP COLUMN IF EXISTS ci_digital_old,
    DROP COLUMN IF EXISTS barrio,
    DROP COLUMN IF EXISTS comuna,
    DROP COLUMN IF EXISTS tipo_mza,
    DROP COLUMN IF EXISTS plano_l,
    DROP COLUMN IF EXISTS plano_l_ob,
    DROP COLUMN IF EXISTS dist_cpu_1,
    DROP COLUMN IF EXISTS dist_cpu_2,
    DROP COLUMN IF EXISTS dist_cpu_3,
    DROP COLUMN IF EXISTS dist_cpu_4,
    DROP COLUMN IF EXISTS fot_1,
    DROP COLUMN IF EXISTS fot_2,
    DROP COLUMN IF EXISTS fot_3,
    DROP COLUMN IF EXISTS fot_em_1,
    DROP COLUMN IF EXISTS fot_em_2,
    DROP COLUMN IF EXISTS fot_pl_1,
    DROP COLUMN IF EXISTS fot_pl_2,
    DROP COLUMN IF EXISTS fot_sl_1,
    DROP COLUMN IF EXISTS fot_sl_2,
    DROP COLUMN IF EXISTS causa_fot,
    DROP COLUMN IF EXISTS ae,
    DROP COLUMN IF EXISTS cpu_base,
    DROP COLUMN IF EXISTS ae_fot_bas,
    DROP COLUMN IF EXISTS cpu_obs,
    DROP COLUMN IF EXISTS alicuota,
    DROP COLUMN IF EXISTS inc_uva_21,
    DROP COLUMN IF EXISTS incid_uva,
    DROP COLUMN IF EXISTS sm,
    DROP COLUMN IF EXISTS adps,
    DROP COLUMN IF EXISTS memo,
    DROP COLUMN IF EXISTS microcentr,
    DROP COLUMN IF EXISTS raw;
-- Las siguientes columnas no forman parte del modelo mínimo vigente de Fase 3.
-- Se conservan solamente: edificabilidad, mixturas, distritos especiales y afectaciones.
ALTER TABLE public.urban_parcel_rules
    ALTER COLUMN source_record_id SET NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uq_urban_source_record
    ON public.urban_parcel_rules(source_version_id, source_record_id);
DROP INDEX IF EXISTS ix_urban_parcel_rules_smp;
CREATE INDEX IF NOT EXISTS ix_urban_parcel_rules_smp
    ON public.urban_parcel_rules(smp, source_version_id);
-- ------------------------------------------------------------
-- 4. USOS DEL SUELO: observación tabular mínima por SMP
-- ------------------------------------------------------------

ALTER TABLE public.land_use_observations
    ADD COLUMN IF NOT EXISTS source_record_id BIGINT;
ALTER TABLE public.land_use_observations
    ADD COLUMN IF NOT EXISTS d21 INTEGER,
    ADD COLUMN IF NOT EXISTS d31 INTEGER,
    ADD COLUMN IF NOT EXISTS d41 INTEGER,
    ADD COLUMN IF NOT EXISTS d51 INTEGER;
ALTER TABLE public.land_use_observations
    DROP COLUMN IF EXISTS objectid,
    DROP COLUMN IF EXISTS barrio,
    DROP COLUMN IF EXISTS estado,
    DROP COLUMN IF EXISTS pisos,
    DROP COLUMN IF EXISTS gp_q,
    DROP COLUMN IF EXISTS obs,
    DROP COLUMN IF EXISTS calle,
    DROP COLUMN IF EXISTS puerta,
    DROP COLUMN IF EXISTS unificado,
    DROP COLUMN IF EXISTS smp_idem,
    DROP COLUMN IF EXISTS anio,
    DROP COLUMN IF EXISTS direccion,
    DROP COLUMN IF EXISTS geometry,
    DROP COLUMN IF EXISTS raw;
ALTER TABLE public.land_use_observations
    ALTER COLUMN source_record_id SET NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uq_land_use_source_record
    ON public.land_use_observations(source_version_id, source_record_id);
DROP INDEX IF EXISTS ix_land_use_observations_geometry;
DROP INDEX IF EXISTS ix_land_use_observations_source_smp;
CREATE INDEX IF NOT EXISTS ix_land_use_observations_smp
    ON public.land_use_observations(smp, source_version_id);
-- ------------------------------------------------------------
-- 5. USIG CACHE: proveedor canónico + provenance completa
-- ------------------------------------------------------------

UPDATE public.geocoding_cache
SET provider = lower(provider);
ALTER TABLE public.geocoding_cache
    ADD COLUMN IF NOT EXISTS source_version_id BIGINT
        REFERENCES public.source_versions(id);
UPDATE public.geocoding_cache gc
SET source_version_id = sv.id
FROM public.source_versions sv
JOIN public.sources s ON s.id = sv.source_id
WHERE s.code = 'usig'
  AND sv.status = 'active'
  AND gc.provider = 'usig'
  AND gc.source_version_id IS NULL;
ALTER TABLE public.geocoding_cache
    DROP CONSTRAINT IF EXISTS geocoding_cache_provider_lower_check,
    DROP CONSTRAINT IF EXISTS geocoding_cache_coordinates_pair_check,
    DROP CONSTRAINT IF EXISTS geocoding_cache_expiration_check;
ALTER TABLE public.geocoding_cache
    ADD CONSTRAINT geocoding_cache_provider_lower_check
        CHECK (provider = lower(provider)),
    ADD CONSTRAINT geocoding_cache_coordinates_pair_check
        CHECK ((latitude IS NULL) = (longitude IS NULL)),
    ADD CONSTRAINT geocoding_cache_expiration_check
        CHECK (expires_at IS NULL OR expires_at >= fetched_at);
ALTER TABLE public.geocoding_cache
    ALTER COLUMN source_version_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_geocoding_cache_source_version
    ON public.geocoding_cache(source_version_id);
-- ------------------------------------------------------------
-- 6. MODELOS IA: validación mínima
-- ------------------------------------------------------------

ALTER TABLE public.ai_models
    DROP CONSTRAINT IF EXISTS ai_models_dimension_check;
ALTER TABLE public.ai_models
    ADD CONSTRAINT ai_models_dimension_check
    CHECK (dimension IS NULL OR dimension > 0);
-- Registrar la página oficial del trámite como fuente documental.
INSERT INTO public.sources(code, name, publisher, canonical_url, description)
VALUES (
    'tramite_habilitacion_actividad_economica',
    'GCBA — Habilitación de actividad económica',
    'Gobierno de la Ciudad de Buenos Aires',
    'https://buenosaires.gob.ar/tramites/habilitacion-de-actividad-economica',
    'Requisitos, tipos de autorización, pasos y enlaces oficiales del trámite.'
)
ON CONFLICT (code) DO UPDATE SET
    name = EXCLUDED.name,
    publisher = EXCLUDED.publisher,
    canonical_url = EXCLUDED.canonical_url,
    description = EXCLUDED.description;
-- ------------------------------------------------------------
-- 7. DOCUMENTOS: contrato documental
-- ------------------------------------------------------------

ALTER TABLE public.documents
    ADD COLUMN IF NOT EXISTS document_type TEXT NOT NULL DEFAULT 'other',
    ADD COLUMN IF NOT EXISTS authority_level TEXT NOT NULL DEFAULT 'unknown',
    ADD COLUMN IF NOT EXISTS snapshot_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    ADD COLUMN IF NOT EXISTS effective_from DATE,
    ADD COLUMN IF NOT EXISTS effective_to DATE,
    ADD COLUMN IF NOT EXISTS parent_document_id BIGINT
        REFERENCES public.documents(id) ON DELETE SET NULL;
ALTER TABLE public.documents
    DROP CONSTRAINT IF EXISTS documents_document_type_check,
    DROP CONSTRAINT IF EXISTS documents_authority_level_check,
    DROP CONSTRAINT IF EXISTS documents_authority_dates_check;
ALTER TABLE public.documents
    ADD CONSTRAINT documents_document_type_check
    CHECK (document_type IN ('normative','procedure','guide','form','annex','other')),
    ADD CONSTRAINT documents_authority_level_check
    CHECK (authority_level IN ('primary_normative','official_procedure','official_guidance','contextual','unknown')),
    ADD CONSTRAINT documents_authority_dates_check
    CHECK (effective_to IS NULL OR effective_from IS NULL OR effective_to >= effective_from);
CREATE INDEX IF NOT EXISTS ix_documents_source_version
    ON public.documents(source_version_id);
CREATE INDEX IF NOT EXISTS ix_documents_parent
    ON public.documents(parent_document_id);
ALTER TABLE public.document_chunks
    ADD COLUMN IF NOT EXISTS activity_code TEXT;
UPDATE public.document_chunks
SET activity_code = metadata->>'activity_code'
WHERE activity_code IS NULL
  AND jsonb_typeof(metadata) = 'object'
  AND metadata ? 'activity_code';
CREATE INDEX IF NOT EXISTS ix_chunks_activity_code
    ON public.document_chunks(activity_code)
    WHERE activity_code IS NOT NULL;
-- No mantener HNSW vacío durante la etapa estructurada. Se crea cuando haya embeddings.
DROP INDEX IF EXISTS ix_chunks_embedding;
DROP INDEX IF EXISTS ix_chunks_metadata;
ALTER TABLE public.document_chunks
    DROP CONSTRAINT IF EXISTS document_chunks_embedding_attempts_check,
    DROP CONSTRAINT IF EXISTS document_chunks_page_range_check;
ALTER TABLE public.document_chunks
    ADD CONSTRAINT document_chunks_embedding_attempts_check
        CHECK (embedding_attempts >= 0),
    ADD CONSTRAINT document_chunks_page_range_check
        CHECK (
            (page_from IS NULL OR page_from >= 1)
            AND (page_to IS NULL OR page_to >= 1)
            AND (page_from IS NULL OR page_to IS NULL OR page_to >= page_from)
        );
-- ------------------------------------------------------------
-- 8. ACTIVIDAD → PROCEDIMIENTO: evitar usar asociaciones provisionales
-- ------------------------------------------------------------
ALTER TABLE public.activity_procedures
    ADD COLUMN IF NOT EXISTS mapping_status TEXT NOT NULL DEFAULT 'provisional',
    ADD COLUMN IF NOT EXISTS decision_ready BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE public.activity_procedures
    DROP CONSTRAINT IF EXISTS activity_procedures_mapping_status_check;
ALTER TABLE public.activity_procedures
    ADD CONSTRAINT activity_procedures_mapping_status_check
    CHECK (mapping_status IN ('official', 'provisional', 'deprecated'));
CREATE INDEX IF NOT EXISTS ix_activity_procedures_source_version
    ON public.activity_procedures(source_version_id);
-- ------------------------------------------------------------
-- 9. PROCEDURE RULES: eliminar duplicación de procedimiento
-- ------------------------------------------------------------

ALTER TABLE public.procedure_rules
    ADD COLUMN IF NOT EXISTS activity_id BIGINT
        REFERENCES public.activities(id) ON DELETE CASCADE;
UPDATE public.procedure_rules pr
SET procedure_id = ap.procedure_id,
    activity_id = ap.activity_id
FROM public.activity_procedures ap
WHERE pr.activity_procedure_id = ap.id
  AND (pr.procedure_id IS NULL OR pr.activity_id IS NULL);
ALTER TABLE public.procedure_rules
    DROP CONSTRAINT IF EXISTS procedure_rules_activity_procedure_id_fkey;
ALTER TABLE public.procedure_rules
    DROP COLUMN IF EXISTS activity_procedure_id;
ALTER TABLE public.procedure_rules
    ALTER COLUMN procedure_id SET NOT NULL;
ALTER TABLE public.procedure_rules
    DROP CONSTRAINT IF EXISTS procedure_rules_surface_check;
ALTER TABLE public.procedure_rules
    ADD CONSTRAINT procedure_rules_surface_check
    CHECK (
        (min_surface_m2 IS NULL OR min_surface_m2 >= 0)
        AND (max_surface_m2 IS NULL OR max_surface_m2 >= 0)
        AND (
            min_surface_m2 IS NULL
            OR max_surface_m2 IS NULL
            OR min_surface_m2 <= max_surface_m2
        )
    );
ALTER TABLE public.procedure_rules
    DROP CONSTRAINT IF EXISTS procedure_rules_priority_check;
ALTER TABLE public.procedure_rules
    ADD CONSTRAINT procedure_rules_priority_check CHECK (priority >= 0);
CREATE INDEX IF NOT EXISTS ix_procedure_rules_procedure_activity
    ON public.procedure_rules(procedure_id, activity_id, source_version_id);
-- Una regla puede tener una evidencia principal de origen documental.
ALTER TABLE public.procedure_rules
    ADD COLUMN IF NOT EXISTS source_document_chunk_id BIGINT
        REFERENCES public.document_chunks(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS ix_procedure_rules_source_chunk
    ON public.procedure_rules(source_document_chunk_id)
    WHERE source_document_chunk_id IS NOT NULL;
-- ------------------------------------------------------------
-- 10. REQUISITOS / DOCUMENTOS / PASOS: trazabilidad documental
-- ------------------------------------------------------------

ALTER TABLE public.procedure_requirements
    ADD COLUMN IF NOT EXISTS source_document_chunk_id BIGINT
        REFERENCES public.document_chunks(id) ON DELETE SET NULL;
ALTER TABLE public.procedure_documents
    ADD COLUMN IF NOT EXISTS source_document_chunk_id BIGINT
        REFERENCES public.document_chunks(id) ON DELETE SET NULL;
ALTER TABLE public.procedure_steps
    ADD COLUMN IF NOT EXISTS source_document_chunk_id BIGINT
        REFERENCES public.document_chunks(id) ON DELETE SET NULL;
ALTER TABLE public.procedure_steps
    DROP CONSTRAINT IF EXISTS procedure_steps_procedure_id_step_order_key;
ALTER TABLE public.procedure_steps
    DROP CONSTRAINT IF EXISTS procedure_steps_order_check;
ALTER TABLE public.procedure_steps
    ADD CONSTRAINT procedure_steps_order_check CHECK (step_order > 0);
CREATE UNIQUE INDEX IF NOT EXISTS uq_procedure_steps_version_order
    ON public.procedure_steps(procedure_id, source_version_id, step_order);
CREATE INDEX IF NOT EXISTS ix_procedure_requirements_source_chunk
    ON public.procedure_requirements(source_document_chunk_id)
    WHERE source_document_chunk_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_procedure_documents_source_chunk
    ON public.procedure_documents(source_document_chunk_id)
    WHERE source_document_chunk_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_procedure_steps_source_chunk
    ON public.procedure_steps(source_document_chunk_id)
    WHERE source_document_chunk_id IS NOT NULL;
-- ------------------------------------------------------------
-- 11. ACTIVIDAD: evitar alias activos ambiguos
-- ------------------------------------------------------------

CREATE UNIQUE INDEX IF NOT EXISTS uq_activity_alias_active_normalized
    ON public.activity_aliases(normalized_alias)
    WHERE status <> 'deprecated';
-- ------------------------------------------------------------
-- 12. EVIDENCIA: indexar la relación de proveniencia
-- ------------------------------------------------------------

CREATE INDEX IF NOT EXISTS ix_query_evidence_source_query
    ON public.query_evidence(source_version_id, query_run_id);
COMMIT;
