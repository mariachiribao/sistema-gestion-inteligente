/** Contrato del expediente simulado (BACKEND/docs/api/EXPEDIENTE.md). Solo lo que usa la UI. */

export type Nivel = "ok" | "review" | "block" | "missing"

export interface FuenteRef {
  code: string
  ref: string
  title?: string | null
}

export interface PasoFlujo {
  id: string
  stage: "A" | "B" | "C"
  corpus_steps: number[]
  mode: "simulated" | "system" | "informative" | "checklist"
  title: string
  description: string
  sources: FuenteRef[]
  url?: string | null
  fields: string[]
  documents: string[]
  rules: string[]
}

export interface Flujo {
  id: string
  version: number
  title: string
  activity_code: string
  procedure_type_code: string
  tad_tramite: number
  real_procedure_url: string
  simulation_notice: string
  documents_notice: string
  verification_notice: string
  cost: { kind: string; label: string; basis: string; source: FuenteRef }
  sources: Record<string, { title: string; version: string }>
  stages: { id: string; title: string }[]
  steps: PasoFlujo[]
  documents: Record<string, { title: string; required: boolean; required_when?: string | null; step: string }>
  declarations: { code: string; text: string; source: FuenteRef; required_when?: string | null }[]
  derivations: { code: string; when: string; title: string; text: string; url: string; source: FuenteRef }[]
}

export interface Observacion {
  rule_id: string
  level: Nivel
  reason: string
  action?: string | null
  field?: string | null
  document?: string | null
  origin: string
  source: FuenteRef
  cita?: string | null
}

export type EstadoPaso = "ok" | "review" | "block" | "pending" | "to_confirm" | "info" | "done"

export interface DocumentoVista {
  title: string
  kit_item_id?: string | null
  read_by_ai: Record<string, unknown>
  legible?: boolean | null
  unreadable_fields: string[]
  corrections: Record<string, unknown>
  confirmed: boolean
  address_check?: { status: string; smp?: string; normalized?: string } | null
  model?: string | null
  cached?: boolean
}

export interface Expediente {
  conversation_id: string
  flow: Flujo
  state: "A_in_progress" | "B_in_progress" | "ready_to_submit" | "C_in_progress" | "completed" | "derived"
  notices: { simulation: string; documents: string; verification: string }
  cost: Flujo["cost"]
  holder: { kind?: "humana" | "juridica"; nombre?: string; apellido?: string; dni?: string; cuit?: string }
  case_fields: Record<string, unknown>
  case: {
    activity?: { code?: string; name?: string } | null
    location?: { address_normalized?: string; smp?: string } | null
    compatibility?: { status?: string; selected_mixtura?: number } | null
    procedure_type_mapping?: { procedure_type_label?: string } | null
  }
  documents: Record<string, DocumentoVista>
  declarations: Record<string, { text: string; source: FuenteRef; required: boolean; accepted_at?: string | null }>
  stage_acks: Record<string, string>
  review: {
    observations: Observacion[]
    steps: Record<string, { status: EstadoPaso; rules: string[]; documents_to_confirm: string[] }>
    ready_to_submit: boolean
    blocking: number
    missing: number
    review: number
    unconfirmed_documents: string[]
    derived: boolean
  }
  derivation: Flujo["derivations"][number] | null
  submission: null | {
    number: string
    submitted_at: string
    notice: string
    certificates: {
      caa: { title: string; number: string; notice: string }
      autorizacion: { title: string; number: string; notice: string }
      oblea_qr_payload: string
    }
  }
  kit: {
    items: { id: string; file: string; slot: string; description: string; has_intentional_error: boolean }[]
    persona: { nombre?: string; apellido?: string; dni?: string; cuit?: string }
    kit_only: boolean
  }
  expires_in_hours: number
  token?: string
}

export interface ExpedienteUpdate {
  holder?: Partial<Expediente["holder"]>
  premises?: Record<string, unknown>
  surface_m2?: number
  declarations?: Record<string, boolean>
  stage_acks?: Record<string, boolean>
  documents?: Record<string, { corrections?: Record<string, unknown>; confirm?: boolean }>
}
