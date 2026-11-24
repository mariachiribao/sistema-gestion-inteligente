-- =============================================================================
-- SGI — Alias de "cafetería": consumo en el local (1.5) o para llevar (1.5.3)  (D1)
--
-- Antes: el alias provisional "Cafetería" apuntaba solo a 1.5 "Alimentación en general y
-- gastronomía" (Declaración Responsable Con Plano). Una cafetería para llevar es 1.5.3
-- (Declaración Responsable Exprés), que es el caso del corpus. Elegir uno por el usuario
-- equivoca la mitad de los casos y el trámite cambia mucho: exprés y gratuito, o con plano
-- y profesional responsable.
--
-- Ahora:
--   * "Cafetería" y "Café" apuntan a 1.5 y a 1.5.3. Con dos rubros empatados,
--     ActivityRepository.resolve_from_text devuelve `ambiguous` con ambos candidatos y
--     /territory pide elegir (ACTIVITY_CONFIRMATION_REQUIRED).
--   * Las frases más específicas desempatan solas, porque gana el alias más largo dentro
--     del texto: "cafetería para llevar" → 1.5.3; "cafetería con mesas" → 1.5.
--
-- Todos los alias quedan `provisional` y sin versión de fuente: son vocabulario del equipo,
-- no texto del Anexo II. Para validar con Data. Idempotente: no modifica alias existentes.
-- =============================================================================

INSERT INTO public.activity_aliases (activity_id, alias, normalized_alias, status, source_version_id)
SELECT a.id, v.alias, v.normalized_alias, 'provisional', NULL
FROM (VALUES
    -- Ambiguos: ambos rubros (la persona elige).
    ('1.5',   'Cafetería',                          'cafeteria'),
    ('1.5.3', 'Cafetería',                          'cafeteria'),
    ('1.5',   'Café',                               'cafe'),
    ('1.5.3', 'Café',                               'cafe'),
    -- Para llevar → 1.5.3 (Declaración Responsable Exprés).
    ('1.5.3', 'Cafetería para llevar',              'cafeteria para llevar'),
    ('1.5.3', 'Café para llevar',                   'cafe para llevar'),
    ('1.5.3', 'Cafetería take away',                'cafeteria take away'),
    ('1.5.3', 'Café take away',                     'cafe take away'),
    -- Consumo en el local → 1.5 (Declaración Responsable Con Plano).
    ('1.5',   'Cafetería con mesas',                'cafeteria con mesas'),
    ('1.5',   'Café con mesas',                     'cafe con mesas'),
    ('1.5',   'Cafetería con consumo en el local',  'cafeteria con consumo en el local')
) AS v(code, alias, normalized_alias)
JOIN public.activities a ON a.code = v.code
ON CONFLICT (activity_id, normalized_alias) DO NOTHING;
