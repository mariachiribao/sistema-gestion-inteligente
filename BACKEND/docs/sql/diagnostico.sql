-- =============================================================================
-- SGI — Diagnóstico de datos del flujo territorial (SOLO LECTURA)
--
-- Uso: Supabase SQL Editor o psql, contra el entorno a revisar (local o
-- producción). No modifica datos. Cada sección se puede ejecutar por separado.
-- Complementa `python scripts/check_db.py` (esquema/capacidades) con consultas
-- sobre el contenido. Validado contra Supabase local el 17/11/2026.
--
-- Secciones:
--   A. Inventario e integridad general del flujo
--   B. Caso piloto completo (parcela, actividad, trámite, geometría, RUS)
--   C. Códigos de trámite: Anexo II vs. variantes cargadas
--
-- Parámetros de ejemplo: SMP '013-098-006B' (Corrientes 2880) y actividad 1.5.
-- Reemplazarlos por el caso a revisar (p. ej. '009-028-010B' = Corrientes 2500).
-- =============================================================================

-- #############################################################################
-- A. INVENTARIO E INTEGRIDAD GENERAL
-- #############################################################################
-- 1) Inventario de volumen de las tablas usadas por el flujo.
SELECT 'sources' AS tabla, COUNT(*) AS filas FROM public.sources
UNION ALL SELECT 'source_versions', COUNT(*) FROM public.source_versions
UNION ALL SELECT 'source_resources', COUNT(*) FROM public.source_resources
UNION ALL SELECT 'parcels', COUNT(*) FROM public.parcels
UNION ALL SELECT 'parcel_geometries', COUNT(*) FROM public.parcel_geometries
UNION ALL SELECT 'urban_parcel_rules', COUNT(*) FROM public.urban_parcel_rules
UNION ALL SELECT 'parcel_special_districts', COUNT(*) FROM public.parcel_special_districts
UNION ALL SELECT 'activities', COUNT(*) FROM public.activities
UNION ALL SELECT 'activity_aliases', COUNT(*) FROM public.activity_aliases
UNION ALL SELECT 'activity_use_rules', COUNT(*) FROM public.activity_use_rules
UNION ALL SELECT 'activity_tramite_mappings', COUNT(*) FROM public.activity_tramite_mappings
UNION ALL SELECT 'procedures', COUNT(*) FROM public.procedures
UNION ALL SELECT 'procedure_variants', COUNT(*) FROM public.procedure_variants
UNION ALL SELECT 'activity_procedures', COUNT(*) FROM public.activity_procedures
UNION ALL SELECT 'procedure_rules', COUNT(*) FROM public.procedure_rules
UNION ALL SELECT 'procedure_requirements', COUNT(*) FROM public.procedure_requirements
UNION ALL SELECT 'procedure_documents', COUNT(*) FROM public.procedure_documents
UNION ALL SELECT 'procedure_steps', COUNT(*) FROM public.procedure_steps
UNION ALL SELECT 'geocoding_cache', COUNT(*) FROM public.geocoding_cache
UNION ALL SELECT 'documents', COUNT(*) FROM public.documents
UNION ALL SELECT 'document_chunks', COUNT(*) FROM public.document_chunks
UNION ALL SELECT 'query_runs', COUNT(*) FROM public.query_runs
ORDER BY tabla;

-- 2) Fuentes y versiones que el backend considera vigentes.
SELECT s.code, s.name, sv.id AS source_version_id, sv.version_label, sv.status,
       sv.published_at, sv.effective_from, sv.effective_to
FROM public.sources s
JOIN public.source_versions sv ON sv.source_id = s.id
WHERE sv.status IN ('active', 'ingested')
ORDER BY s.code, sv.effective_from DESC NULLS LAST, sv.id DESC;

-- 3) Formatos de SMP que realmente están guardados (dos/tres dígitos de sección).
SELECT CASE
         WHEN split_part(smp, '-', 1) ~ '^\d{2}$' THEN 'seccion_2_digitos'
         WHEN split_part(smp, '-', 1) ~ '^\d{3}$' THEN 'seccion_3_digitos'
         ELSE 'otro_formato'
       END AS formato,
       COUNT(*) AS parcelas,
       MIN(smp) AS ejemplo_minimo,
       MAX(smp) AS ejemplo_maximo
FROM public.parcels
GROUP BY 1
ORDER BY 1;

-- 4) Integridad parcelaria: parcela sin regla urbanística, geometría o datos administrativos.
SELECT COUNT(*) AS total_parcelas,
       COUNT(*) FILTER (WHERE upr.parcel_id IS NULL) AS sin_regla_urbanistica,
       COUNT(*) FILTER (WHERE pg.parcel_id IS NULL) AS sin_geometria,
       COUNT(*) FILTER (WHERE b.id IS NULL) AS sin_barrio_resoluble,
       COUNT(*) FILTER (WHERE c.id IS NULL) AS sin_comuna_resoluble
FROM public.parcels p
LEFT JOIN public.urban_parcel_rules upr ON upr.parcel_id = p.id
LEFT JOIN public.parcel_geometries pg ON pg.parcel_id = p.id
LEFT JOIN public.barrios b ON b.id = p.barrio_id
LEFT JOIN public.comunas c ON c.id = COALESCE(p.comuna_id, b.comuna_id);

-- 5) Catálogo de actividades relacionadas con cafetería/café/bar (no selecciona automáticamente).
SELECT a.id, a.code, a.name, a.category, a.mapping_status, a.source_version_id,
       aa.alias, aa.status AS alias_status
FROM public.activities a
LEFT JOIN public.activity_aliases aa ON aa.activity_id = a.id
WHERE lower(a.name) LIKE '%caf%'
   OR lower(COALESCE(a.category, '')) LIKE '%caf%'
   OR lower(COALESCE(aa.alias, '')) LIKE '%caf%'
   OR lower(a.name) LIKE '%bar%'
ORDER BY a.name, aa.alias
LIMIT 100;

-- 6) Reglas de uso/mixtura para actividades encontradas en la consulta anterior.
SELECT a.code AS activity_code, a.name AS activity_name,
       aur.mixtura, aur.raw_value, aur.status, aur.min_surface_m2,
       aur.max_surface_m2, aur.exceeds_max_requires_council,
       aur.special_condition, aur.source_version_id
FROM public.activity_use_rules aur
JOIN public.activities a ON a.id = aur.activity_id
WHERE lower(a.name) LIKE '%caf%'
   OR lower(a.name) LIKE '%bar%'
ORDER BY a.name, aur.mixtura, aur.id
LIMIT 200;

-- 7) Relación actividad -> tipo de trámite (Anexo II), con trazabilidad del origen.
SELECT a.id AS activity_id, a.code, a.name,
       atm.mapping_status, atm.mapping_method, atm.annex_ii_activity_name_verified,
       atm.procedure_type_code, atm.procedure_type_label,
       atm.possible_procedure_type_codes, atm.source_annex_id,
       atm.annex_ii_page, sv.version_label, sv.status AS source_status
FROM public.activities a
LEFT JOIN public.activity_tramite_mappings atm ON atm.activity_id = a.id
LEFT JOIN public.source_versions sv ON sv.id = atm.source_version_id
WHERE lower(a.name) LIKE '%caf%'
   OR lower(a.name) LIKE '%bar%'
ORDER BY a.name, atm.id;

-- 8) Estado de los vínculos y detalle del catálogo de trámites.
SELECT (SELECT COUNT(*) FROM public.activity_procedures) AS activity_procedure_rows,
       (SELECT COUNT(*) FROM public.procedures) AS procedure_rows,
       (SELECT COUNT(*) FROM public.procedure_variants) AS procedure_variant_rows,
       (SELECT COUNT(*) FROM public.procedure_requirements) AS requirement_rows,
       (SELECT COUNT(*) FROM public.procedure_documents) AS document_rows,
       (SELECT COUNT(*) FROM public.procedure_steps) AS step_rows,
       (SELECT COUNT(*) FROM public.procedure_rules) AS procedure_rule_rows;

-- 9) Mapeos activos sin detalle equivalente en procedure_variants.
SELECT atm.id AS mapping_id, a.code AS activity_code, a.name AS activity_name,
       atm.mapping_status, atm.procedure_type_code, atm.possible_procedure_type_codes,
       COUNT(pv.id) AS matching_variants
FROM public.activity_tramite_mappings atm
JOIN public.activities a ON a.id = atm.activity_id
JOIN public.source_versions sv ON sv.id = atm.source_version_id
LEFT JOIN public.procedure_variants pv
  ON pv.code = atm.procedure_type_code
  OR pv.code = ANY(atm.possible_procedure_type_codes)
WHERE sv.status IN ('active', 'ingested')
GROUP BY atm.id, a.code, a.name, atm.mapping_status,
         atm.procedure_type_code, atm.possible_procedure_type_codes
HAVING COUNT(pv.id) = 0
ORDER BY a.name
LIMIT 200;

-- 10) Caché USIG para Corrientes 2500 y parcela enlazada (si la fila existe).
SELECT gc.input_address, gc.normalized_street, gc.height, gc.latitude, gc.longitude,
       gc.smp AS cached_smp, gc.resolved_parcel_id, p.smp AS parcel_smp,
       gc.fetched_at, gc.expires_at, gc.source_version_id
FROM public.geocoding_cache gc
LEFT JOIN public.parcels p
  ON p.id = gc.resolved_parcel_id OR p.smp = gc.smp
WHERE lower(gc.input_address) LIKE '%corrientes%'
  AND (gc.height = 2500 OR lower(gc.input_address) LIKE '%2500%')
ORDER BY gc.fetched_at DESC
LIMIT 20;

-- 11) Distribución de estados del mapeo del Anexo II.
SELECT mapping_status, procedure_type_code, COUNT(*) AS filas
FROM public.activity_tramite_mappings
GROUP BY mapping_status, procedure_type_code
ORDER BY mapping_status, procedure_type_code;

-- 12) Índices relevantes para las consultas del flujo.
SELECT tablename, indexname, indexdef
FROM pg_indexes
WHERE schemaname = 'public'
  AND tablename IN (
    'parcels', 'parcel_geometries', 'urban_parcel_rules',
    'activity_use_rules', 'activity_tramite_mappings', 'activity_aliases',
    'geocoding_cache', 'activity_procedures', 'procedure_variants'
  )
ORDER BY tablename, indexname;


-- 13) Columnas reales de auditoría. Permite comparar la base remota con la versión
-- del backend sin asumir que la migración opcional de auditoría estructurada ya se aplicó.
SELECT table_name, column_name, data_type, is_nullable, column_default
FROM information_schema.columns
WHERE table_schema = 'public'
  AND table_name IN ('query_runs', 'query_evidence')
ORDER BY table_name, ordinal_position;


-- #############################################################################
-- B. CASO PILOTO COMPLETO
-- #############################################################################
-- 1. Integridad real para la parcela de ejemplo. No usar FROM parcels, urban_parcel_rules sin JOIN.
SELECT p.id AS parcel_id, p.smp, p.partida_ma, b.name AS barrio, c.name AS comuna,
       upr.id AS urban_rule_id, upr.mixturas, upr.catalogado, upr.rh,
       upr.ensanche, upr.apertura, upr.lep, upr.ci_digital, upr.anac,
       upr.source_version_id AS urban_rule_source_version_id
FROM public.parcels p
LEFT JOIN public.barrios b ON b.id = p.barrio_id
LEFT JOIN public.comunas c ON c.id = p.comuna_id
LEFT JOIN public.urban_parcel_rules upr ON upr.parcel_id = p.id
WHERE p.smp = '013-098-006B';

-- 2. Duplicados de reglas por parcela: debería devolver 0 filas por el índice unique.
SELECT parcel_id, COUNT(*) AS rows_per_parcel
FROM public.urban_parcel_rules GROUP BY parcel_id HAVING COUNT(*) > 1 LIMIT 100;

-- 3. Actividad, alias y tipo de trámite para cafetería / actividad 1.5.
SELECT a.id, a.code, a.name, a.mapping_status, a.source_version_id AS activity_source_version_id,
       aa.alias, aa.normalized_alias, aa.status AS alias_status, aa.source_version_id AS alias_source_version_id,
       sv.status AS alias_source_status, atm.mapping_status AS tramite_mapping_status,
       atm.procedure_type_code, atm.procedure_type_label, atm.source_version_id AS mapping_source_version_id
FROM public.activities a
LEFT JOIN public.activity_aliases aa ON aa.activity_id = a.id AND aa.normalized_alias = 'cafeteria'
LEFT JOIN public.source_versions sv ON sv.id = aa.source_version_id
LEFT JOIN LATERAL (
  SELECT m.* FROM public.activity_tramite_mappings m
  JOIN public.source_versions msv ON msv.id = m.source_version_id
  WHERE m.activity_id = a.id AND msv.status IN ('active','ingested')
  ORDER BY (msv.status='active') DESC, COALESCE(msv.effective_from, msv.published_at) DESC NULLS LAST, msv.id DESC
  LIMIT 1
) atm ON true
WHERE a.code = '1.5';

-- 4. Crosswalk Anexo II -> variantes existentes. Se espera CP -> DDRR_CON_PLANO,
-- SP -> DDRR_SIN_PLANO, E -> DDRR_E y LICENCIA -> LICENCIA.
WITH crosswalk(procedure_type_code, variant_code) AS (
  VALUES ('DDRR_CP','DDRR_CON_PLANO'), ('DDRR_SP','DDRR_SIN_PLANO'),
         ('DDRR_E','DDRR_E'), ('LICENCIA','LICENCIA')
)
SELECT x.procedure_type_code, x.variant_code, pv.id AS variant_id, pv.name AS variant_name,
       pv.active, p.code AS procedure_code, p.name AS procedure_name,
       sv.status AS variant_source_status, sv.id AS variant_source_version_id
FROM crosswalk x
LEFT JOIN public.procedure_variants pv ON pv.code = x.variant_code
LEFT JOIN public.procedures p ON p.id = pv.procedure_id
LEFT JOIN public.source_versions sv ON sv.id = pv.source_version_id
ORDER BY x.procedure_type_code, pv.id;

-- 5. Procedimiento seleccionado por la actividad 1.5 y sus detalles asociados.
SELECT p.code, p.name, pv.code AS variant_code, pv.name AS variant_name,
       (SELECT COUNT(*) FROM public.procedure_requirements pr WHERE pr.procedure_id=p.id) AS requirements,
       (SELECT COUNT(*) FROM public.procedure_documents pd WHERE pd.procedure_id=p.id) AS documents,
       (SELECT COUNT(*) FROM public.procedure_steps ps WHERE ps.procedure_id=p.id) AS steps
FROM public.procedures p
LEFT JOIN public.procedure_variants pv ON pv.procedure_id = p.id AND COALESCE(pv.active, true)
ORDER BY p.code, pv.code;

-- 6. Geometrías cacheadas: la procedencia debe ser sources.code='parcelas', no 'usig',
-- cuando se carga desde el recurso catastral oficial.
SELECT COUNT(*) AS cached_geometries,
       COUNT(DISTINCT pg.parcel_id) AS distinct_parcels,
       COUNT(*) FILTER (WHERE NOT ST_IsEmpty(pg.geom) AND ST_IsValid(pg.geom)) AS valid_geometries,
       COUNT(*) FILTER (WHERE ST_SRID(pg.geom)=4326) AS srid_4326,
       COUNT(*) FILTER (WHERE s.code='parcelas') AS source_parcelas,
       COUNT(*) FILTER (WHERE s.code<>'parcelas' OR s.code IS NULL) AS unexpected_source
FROM public.parcel_geometries pg
LEFT JOIN public.source_versions sv ON sv.id=pg.source_version_id
LEFT JOIN public.sources s ON s.id=sv.source_id;

-- 7. Geometría y versión para la parcela de ejemplo.
SELECT p.id, p.smp, pg.source_version_id, s.code AS geometry_source_code,
       sv.version_label, sv.status, pg.loaded_at, pg.checksum_sha256,
       ST_SRID(pg.geom) AS srid, GeometryType(pg.geom) AS geometry_type,
       ST_IsValid(pg.geom) AS is_valid, ST_IsEmpty(pg.geom) AS is_empty
FROM public.parcels p
LEFT JOIN public.parcel_geometries pg ON pg.parcel_id = p.id
LEFT JOIN public.source_versions sv ON sv.id = pg.source_version_id
LEFT JOIN public.sources s ON s.id = sv.source_id
WHERE p.smp = '013-098-006B';

-- 8. RUS es opcional: estado de carga y porcentaje enlazado a parcelas.
SELECT COUNT(*) AS rus_rows,
       COUNT(*) FILTER (WHERE parcel_id IS NOT NULL) AS linked_rows,
       COUNT(DISTINCT parcel_id) FILTER (WHERE parcel_id IS NOT NULL) AS parcels_with_rus,
       MIN(anio) AS min_year, MAX(anio) AS max_year
FROM public.land_use_observations;

-- 9. Parcelas sin regla territorial (los 152 que pueden quedar sin compatibilidad).
SELECT p.id, p.smp, p.barrio_id, p.comuna_id
FROM public.parcels p
LEFT JOIN public.urban_parcel_rules upr ON upr.parcel_id=p.id
WHERE upr.parcel_id IS NULL
ORDER BY p.smp LIMIT 200;

-- 10. Versiones de fuentes asociadas a los datos estructurados; verificar estado y fechas.
SELECT s.code, s.name, sv.id AS source_version_id, sv.version_label, sv.status,
       sv.published_at, sv.effective_from, sv.effective_to
FROM public.sources s JOIN public.source_versions sv ON sv.source_id=s.id
WHERE s.code IN ('parcelas','codigo_urbanistico','relevamiento_usos_suelo',
                 'resolucion_96_agc_25_anexo_ii','gcba_habilitacion_actividad','gcba_habilitacion_expres')
ORDER BY s.code, sv.id;


-- #############################################################################
-- C. CÓDIGOS DE TRÁMITE: ANEXO II vs. VARIANTES
-- #############################################################################
-- 1. Valores presentes en procedure_variants. Una misma denominación puede aparecer
-- en más de un procedimiento; revisar el procedimiento padre y la procedencia.
SELECT
    p.code AS procedure_code,
    p.name AS procedure_name,
    pv.id AS procedure_variant_id,
    pv.code AS variant_code,
    pv.name AS variant_name,
    pv.procedure_id,
    pv.source_version_id
FROM public.procedure_variants pv
JOIN public.procedures p ON p.id = pv.procedure_id
WHERE pv.code IN (
    'DDRR_CP', 'DDRR_SP', 'DDRR_E', 'DDRR_CON_PLANO', 'DDRR_SIN_PLANO', 'LICENCIA'
)
ORDER BY p.code, pv.code;

-- 2. Comparación entre los códigos que puede producir Anexo II y los códigos de
-- variante que el repositorio espera. Una fila sin count_variant indica posible mismatch.
WITH expected(mapping_code, canonical_variant_code) AS (
    VALUES
        ('DDRR_CP', 'DDRR_CON_PLANO'),
        ('DDRR_SP', 'DDRR_SIN_PLANO'),
        ('DDRR_E', 'DDRR_E'),
        ('LICENCIA', 'LICENCIA')
), variants AS (
    SELECT pv.code, COUNT(*) AS variant_count
    FROM public.procedure_variants pv
    JOIN public.source_versions sv ON sv.id = pv.source_version_id
    WHERE sv.status IN ('active', 'ingested')
    GROUP BY pv.code
)
SELECT e.mapping_code, e.canonical_variant_code,
       COALESCE(v.variant_count, 0) AS active_or_ingested_variant_count
FROM expected e
LEFT JOIN variants v ON v.code = e.canonical_variant_code
ORDER BY e.mapping_code;

-- 3. Volumen de clasificaciones Anexo II que dependen de cada código.
SELECT atm.procedure_type_code, atm.mapping_status, COUNT(*) AS activity_mapping_count
FROM public.activity_tramite_mappings atm
JOIN public.source_versions sv ON sv.id = atm.source_version_id
WHERE sv.status IN ('active', 'ingested')
GROUP BY atm.procedure_type_code, atm.mapping_status
ORDER BY atm.procedure_type_code, atm.mapping_status;

-- Importante: si el código corto y el canónico existen a la vez, no borrar ni renombrar
-- filas automáticamente. Revisar si son duplicados por procedimiento, source_version_id
-- y condiciones antes de preparar una migración de reparación.


-- #############################################################################
-- D. ASISTENTE (RAG): USO, CALIDAD Y CALIBRACIÓN DEL UMBRAL
-- Requiere la migración 20261119100000. Usar para revisar el umbral
-- RAG_MIN_SIMILARITY con preguntas reales (ver docs/IA.md §4, R3).
-- #############################################################################

-- D1. Estado del corpus: fragmentos vigentes y embebidos por fuente.
SELECT s.display_code, s.code, count(dc.id) AS fragmentos, count(dc.embedding) AS embebidos
FROM public.sources s
JOIN public.source_versions sv ON sv.source_id = s.id AND sv.status IN ('active', 'ingested')
JOIN public.source_resources sr ON sr.source_version_id = sv.id
JOIN public.documents d ON d.source_resource_id = sr.id
LEFT JOIN public.document_chunks dc ON dc.document_id = d.id
WHERE s.code LIKE 'corpus\_%'
GROUP BY 1, 2 ORDER BY 1;

-- D2. Preguntas por día y estado (últimos 14 días) y consumo de LLM frente al tope diario.
SELECT date_trunc('day', started_at AT TIME ZONE 'America/Los_Angeles')::date AS dia_pacifico,
       response_json ->> 'status' AS estado,
       count(*) AS preguntas,
       count(*) FILTER (WHERE chat_model_id IS NOT NULL) AS respuestas_llm,
       round(avg((response_json ->> 'latency_ms')::numeric)) AS latencia_media_ms
FROM public.query_runs
WHERE execution_mode = 'ai_assisted' AND started_at > now() - interval '14 days'
GROUP BY 1, 2 ORDER BY 1 DESC, 2;

-- D3. Distribución de similitud del mejor fragmento por estado (calibración del umbral).
--     Si hay muchos no_evidence con similitud cercana al umbral, revisar esas preguntas.
SELECT response_json ->> 'status' AS estado,
       count(*) AS preguntas,
       round(min((response_json ->> 'top_similarity')::numeric), 3) AS minima,
       round(percentile_cont(0.1) WITHIN GROUP (ORDER BY (response_json ->> 'top_similarity')::numeric)::numeric, 3) AS p10,
       round(percentile_cont(0.5) WITHIN GROUP (ORDER BY (response_json ->> 'top_similarity')::numeric)::numeric, 3) AS mediana,
       round(max((response_json ->> 'top_similarity')::numeric), 3) AS maxima
FROM public.query_runs
WHERE execution_mode = 'ai_assisted' AND response_json ? 'top_similarity'
  AND response_json ->> 'top_similarity' IS NOT NULL
GROUP BY 1 ORDER BY 1;

-- D4. Preguntas sin respuesta cerca del umbral (candidatas a ampliar el corpus o ajustar el umbral).
SELECT started_at, round((response_json ->> 'top_similarity')::numeric, 3) AS similitud, left(question, 120) AS pregunta
FROM public.query_runs
WHERE execution_mode = 'ai_assisted' AND response_json ->> 'status' = 'no_evidence'
  AND (response_json ->> 'top_similarity')::numeric BETWEEN 0.62 AND 0.68
ORDER BY started_at DESC LIMIT 50;

-- D5. Fuentes más citadas (qué partes del corpus se usan).
SELECT s.display_code, count(*) AS citas
FROM public.query_evidence e
JOIN public.document_chunks dc ON dc.id = e.document_chunk_id
JOIN public.documents d ON d.id = dc.document_id
JOIN public.source_resources sr ON sr.id = d.source_resource_id
JOIN public.source_versions sv ON sv.id = sr.source_version_id
JOIN public.sources s ON s.id = sv.source_id
WHERE e.evidence_type = 'document_chunk_cited'
GROUP BY 1 ORDER BY 2 DESC;
