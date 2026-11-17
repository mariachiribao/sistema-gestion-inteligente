BEGIN;
-- ============================================================
-- FASE 3 / CÓDIGO URBANÍSTICO: eliminar metadato de registro
-- redundante. El recurso actual no expone un ID de fila estable
-- adicional al SMP; la trazabilidad queda determinada por
-- (source_version_id, smp).
-- ============================================================

DO $$
DECLARE
    row_count BIGINT;
BEGIN
    SELECT COUNT(*) INTO row_count
    FROM public.urban_parcel_rules;

    IF row_count > 0 THEN
        RAISE EXCEPTION
            'Migración 009 abortada: public.urban_parcel_rules no está vacía (% filas). Revisar antes de quitar source_record_id.',
            row_count;
    END IF;
END $$;
DROP INDEX IF EXISTS public.uq_urban_source_record;
ALTER TABLE public.urban_parcel_rules
    DROP COLUMN IF EXISTS source_record_id;
COMMIT;
