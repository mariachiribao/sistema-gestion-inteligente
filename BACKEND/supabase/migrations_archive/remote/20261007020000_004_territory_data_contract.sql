BEGIN;
-- ============================================================
-- GESTIÓN INTELIGENTE — FASE 3 / CONTRATO TERRITORIAL
--
-- Prepara la persistencia para el vertical slice:
-- dirección -> coordenadas -> parcela -> SMP ->
-- Código Urbanístico + Usos del Suelo.
-- ============================================================

-- ------------------------------------------------------------
-- 1. PARCELAS: conservar atributos estructurados mínimos
-- ------------------------------------------------------------
ALTER TABLE public.parcels
    ADD COLUMN IF NOT EXISTS seccion TEXT,
    ADD COLUMN IF NOT EXISTS manzana TEXT,
    ADD COLUMN IF NOT EXISTS parcela TEXT,
    ADD COLUMN IF NOT EXISTS partida_ma TEXT,
    ADD COLUMN IF NOT EXISTS barrio TEXT,
    ADD COLUMN IF NOT EXISTS comuna INTEGER;
CREATE INDEX IF NOT EXISTS ix_parcels_partida_ma
    ON public.parcels(partida_ma)
    WHERE partida_ma IS NOT NULL;
-- ------------------------------------------------------------
-- 2. USOS DEL SUELO: conservar clasificación CLANAE y dirección
-- ------------------------------------------------------------
ALTER TABLE public.land_use_observations
    ADD COLUMN IF NOT EXISTS direccion TEXT,
    ADD COLUMN IF NOT EXISTS clanae_d21 TEXT,
    ADD COLUMN IF NOT EXISTS clanae_d31 TEXT,
    ADD COLUMN IF NOT EXISTS clanae_d41 TEXT,
    ADD COLUMN IF NOT EXISTS clanae_d51 TEXT,
    ADD COLUMN IF NOT EXISTS rama TEXT,
    ADD COLUMN IF NOT EXISTS subrama TEXT,
    ADD COLUMN IF NOT EXISTS ss_rama TEXT;
CREATE INDEX IF NOT EXISTS ix_land_use_observations_source_smp
    ON public.land_use_observations(source_version_id, smp);
-- ------------------------------------------------------------
-- 3. CATÁLOGO DE FUENTES: incorporar Parcelas al contrato
-- ------------------------------------------------------------
INSERT INTO public.sources(
    code,
    name,
    publisher,
    canonical_url,
    description
)
VALUES (
    'parcelas',
    'BA Data — Parcelas',
    'Gobierno de la Ciudad de Buenos Aires',
    'https://data.buenosaires.gob.ar/dataset/parcelas',
    'Polígonos catastrales y atributos básicos de parcelas de CABA.'
)
ON CONFLICT (code) DO UPDATE SET
    name = EXCLUDED.name,
    publisher = EXCLUDED.publisher,
    canonical_url = EXCLUDED.canonical_url,
    description = EXCLUDED.description;
COMMIT;
