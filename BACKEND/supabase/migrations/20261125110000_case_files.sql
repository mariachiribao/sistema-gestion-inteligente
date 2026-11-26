-- =============================================================================
-- SGI — Expediente simulado (tramitación asistida, backend 0.6.0)
--
-- Modelo único del caso: el expediente es la misma conversación del chat (`conversations`),
-- extendida. No hay tabla de expediente aparte.
--
-- conversations.case_file        datos del expediente (titular, documentos confirmados,
--                                 declaraciones, checklist, presentación). NULL = sin simulación.
-- conversations.case_token_hash   sha256 del token de acceso del expediente (el token se entrega
--                                 una sola vez; R10: el conversation_id solo no alcanza).
-- conversations.flow_version      flujo declarativo con el que se creó (p. ej. ddrr_expres_1_5_3@1).
-- conversations.expires_at        vencimiento: 72 h desde la última actividad del expediente.
--
-- document_extractions  lo que la IA leyó de cada documento del kit de muestra, por hash del
--                       contenido. Es el caché (no se repite una extracción) y el contador de
--                       cuota de la IA (una fila = una llamada). Solo se aceptan archivos del kit
--                       (ficticios): no hay datos personales reales. El archivo nunca se guarda.
--
-- Acceso solo desde el backend. Sin acceso para anon/authenticated. Idempotente.
-- =============================================================================

ALTER TABLE public.conversations
    ADD COLUMN IF NOT EXISTS case_file jsonb,
    ADD COLUMN IF NOT EXISTS case_token_hash text,
    ADD COLUMN IF NOT EXISTS flow_version text,
    ADD COLUMN IF NOT EXISTS expires_at timestamptz;

COMMENT ON COLUMN public.conversations.case_file IS
    'Expediente simulado: {holder, documents, declarations, stage_acks, submission}. NULL = sin simulación.';
COMMENT ON COLUMN public.conversations.case_token_hash IS
    'sha256 (hex) del token de acceso del expediente. El token no se guarda.';
COMMENT ON COLUMN public.conversations.expires_at IS
    'Vencimiento del expediente (72 h desde la última actividad). Purga perezosa y scripts/cleanup_cache.py.';

CREATE INDEX IF NOT EXISTS conversations_expires_at_idx
    ON public.conversations (expires_at) WHERE expires_at IS NOT NULL;

CREATE TABLE IF NOT EXISTS public.document_extractions (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at      timestamptz NOT NULL DEFAULT now(),
    sha256          text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    schema_version  text NOT NULL,
    kit_item_id     text NOT NULL,
    doc_type        text NOT NULL CHECK (doc_type IN ('dni', 'constancia', 'contrato', 'reglamento')),
    model           text NOT NULL,
    fields          jsonb NOT NULL,
    latency_ms      integer,
    UNIQUE (sha256, schema_version)
);

COMMENT ON TABLE public.document_extractions IS
    'Extracción (IA) de cada documento del kit de muestra por hash. Caché + conteo de cuota. Sin archivos ni datos reales.';

CREATE INDEX IF NOT EXISTS document_extractions_created_at_idx ON public.document_extractions (created_at);

ALTER TABLE public.document_extractions ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.document_extractions FROM anon, authenticated;
