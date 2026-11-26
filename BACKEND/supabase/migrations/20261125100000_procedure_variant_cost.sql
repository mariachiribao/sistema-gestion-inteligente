-- =============================================================================
-- SGI — Costo estructurado de la vía de trámite (backend 0.6.0)
--
-- procedure_variants.cost  costo del trámite con su fuente, para mostrarlo en el panel sin
--                          inventarlo. NULL = el sistema no tiene el dato (la UI deriva a la
--                          fuente oficial).
--
-- Formato: {"kind": "free" | "fee", "label": text, "basis": text, "source_version_id": int}
--
-- Datos: solo la Declaración Responsable Exprés (DDRR_E). La ficha oficial del trámite
-- (F-05, "Habilitación de actividad económica exprés", la misma fuente de la variante) dice
-- textualmente: "Gratuito. Según la Ley Tarifaria vigente."
--
-- Idempotente.
-- =============================================================================

ALTER TABLE public.procedure_variants
    ADD COLUMN IF NOT EXISTS cost jsonb;

COMMENT ON COLUMN public.procedure_variants.cost IS
    'Costo del trámite con fuente: {kind: free|fee, label, basis, source_version_id}. NULL = sin dato.';

UPDATE public.procedure_variants pv
SET cost = jsonb_build_object(
        'kind', 'free',
        'label', 'Gratuito',
        'basis', 'Según la Ley Tarifaria vigente.',
        'source_version_id', pv.source_version_id
    )
WHERE pv.code = 'DDRR_E'
  AND pv.cost IS NULL;
