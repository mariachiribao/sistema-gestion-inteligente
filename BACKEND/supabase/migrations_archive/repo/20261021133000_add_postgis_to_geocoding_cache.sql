BEGIN;

-- 1. Asegurar la extensión PostGIS en el servidor de Supabase
CREATE EXTENSION IF NOT EXISTS postgis;

-- 2. Alterar la tabla existente para agregar las columnas faltantes del contrato de negocio
ALTER TABLE public.geocoding_cache 
ADD COLUMN IF NOT EXISTS provider VARCHAR(50) NOT NULL DEFAULT 'usig',
ADD COLUMN IF NOT EXISTS gkba_x DOUBLE PRECISION,
ADD COLUMN IF NOT EXISTS gkba_y DOUBLE PRECISION,
ADD COLUMN IF NOT EXISTS status VARCHAR(50) NOT NULL DEFAULT 'FOUND' CHECK (status IN ('FOUND', 'NOT_FOUND', 'ERROR'));

-- 3. Agregar la columna de geometría para cruces espaciales PostGIS
ALTER TABLE public.geocoding_cache 
ADD COLUMN IF NOT EXISTS geom geometry(Point, 4326);

-- 4. Modificar restricciones: Asegurar el constraint único compuesto para multicliente
ALTER TABLE public.geocoding_cache DROP CONSTRAINT IF EXISTS geocoding_cache_query_key_provider_key;
ALTER TABLE public.geocoding_cache ADD CONSTRAINT geocoding_cache_query_key_provider_key UNIQUE (query_key, provider);

-- 5. Crear el índice espacial GiST de alta velocidad sobre el campo geométrico
CREATE INDEX IF NOT EXISTS idx_geocoding_cache_geom 
ON public.geocoding_cache USING gist(geom);

COMMIT;
