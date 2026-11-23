-- =============================================================================
-- SGI — Chat conversacional (POST /api/v1/chat), backend 0.5.0
--
-- conversations       estado de cada conversación: datos acumulados del caso (slots),
--                     opciones pendientes de elección y la consulta territorial vigente.
-- conversation_turns  un registro por mensaje: lo que escribió la persona (sin datos
--                     personales), lo que se aceptó de él, la respuesta y su origen
--                     (IA o respaldo determinista). Base de la auditoría y del historial.
-- query_runs.conversation_id  agrupa las consultas territoriales y las preguntas del
--                     asistente hechas dentro de una conversación.
--
-- Acceso solo desde el backend (rol postgres). Sin acceso para anon/authenticated.
-- Idempotente.
-- =============================================================================

CREATE TABLE IF NOT EXISTS public.conversations (
    id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at           timestamptz NOT NULL DEFAULT now(),
    updated_at           timestamptz NOT NULL DEFAULT now(),
    slots                jsonb NOT NULL DEFAULT '{}'::jsonb,
    pending              jsonb NOT NULL DEFAULT '{}'::jsonb,
    current_case_run_id  uuid REFERENCES public.query_runs(id) ON DELETE SET NULL,
    turn_count           integer NOT NULL DEFAULT 0 CHECK (turn_count >= 0)
);

COMMENT ON TABLE public.conversations IS
    'Conversaciones del chat. slots: datos del caso validados (rubro, dirección, m²); pending: opciones de rubro a elegir.';

CREATE TABLE IF NOT EXISTS public.conversation_turns (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id   uuid NOT NULL REFERENCES public.conversations(id) ON DELETE CASCADE,
    turn_index        integer NOT NULL CHECK (turn_index >= 1),
    request_id        uuid,
    created_at        timestamptz NOT NULL DEFAULT now(),
    user_message      text NOT NULL DEFAULT '',
    choice_option_id  text,
    reply_kind        text NOT NULL CHECK (reply_kind IN (
                          'clarification', 'case_result', 'answer', 'no_evidence',
                          'out_of_scope', 'unavailable', 'message')),
    reply_text        text NOT NULL,
    quick_replies     jsonb NOT NULL DEFAULT '[]'::jsonb,
    state             text NOT NULL CHECK (state IN ('collecting', 'case_ready')),
    missing           text[] NOT NULL DEFAULT '{}',
    extraction        jsonb NOT NULL DEFAULT '{}'::jsonb,
    case_run_id       uuid REFERENCES public.query_runs(id) ON DELETE SET NULL,
    assistant_run_id  uuid REFERENCES public.query_runs(id) ON DELETE SET NULL,
    llm_calls         integer NOT NULL DEFAULT 0 CHECK (llm_calls >= 0),
    models            text[] NOT NULL DEFAULT '{}',
    fallback          text,
    latency_ms        integer,
    UNIQUE (conversation_id, turn_index)
);

COMMENT ON TABLE public.conversation_turns IS
    'Turnos del chat. user_message ya sin DNI/CUIT/teléfonos/correos. extraction: datos aceptados y su origen (deterministic | ai | choice).';

CREATE INDEX IF NOT EXISTS conversation_turns_created_at_idx ON public.conversation_turns (created_at);
CREATE INDEX IF NOT EXISTS conversation_turns_case_run_id_idx ON public.conversation_turns (case_run_id);
CREATE INDEX IF NOT EXISTS conversation_turns_assistant_run_id_idx ON public.conversation_turns (assistant_run_id);
CREATE INDEX IF NOT EXISTS conversations_current_case_run_id_idx ON public.conversations (current_case_run_id);

ALTER TABLE public.query_runs
    ADD COLUMN IF NOT EXISTS conversation_id uuid REFERENCES public.conversations(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS query_runs_conversation_id_idx ON public.query_runs (conversation_id);

ALTER TABLE public.conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.conversation_turns ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.conversations, public.conversation_turns FROM anon, authenticated;
