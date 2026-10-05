BEGIN;

-- Repara entradas de caché antiguas que ya tenían la parcela obtenida por
-- reverse geocoding, pero no habían persistido el SMP.
UPDATE public.geocoding_cache
SET smp = reverse_geocoding->>'parcela'
WHERE smp IS NULL
  AND jsonb_typeof(reverse_geocoding) = 'object'
  AND reverse_geocoding ? 'parcela'
  AND reverse_geocoding->>'parcela' ~ '^[0-9]{2,3}-[^-]+-[^-]+$';

COMMIT;
