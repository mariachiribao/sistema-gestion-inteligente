/**
 * Contrato del backend para el caso (POST /api/v1/chat chat-1.1 y /territory 1.3).
 * Ver BACKEND/docs/api/CHAT.md y API.md. Solo los campos que usa el frontend.
 *
 * Reglas de fidelidad que aplican los helpers de este archivo:
 *  - `partial` / `insufficient_data` / datos faltantes nunca se muestran como "no permitido".
 *  - `compatible` / `no_blocking_condition_found` nunca se muestran como garantía.
 *  - Un costo sin dato se muestra como "consultá la fuente oficial", nunca inventado.
 */

export type ReplyKind =
  | "clarification"
  | "case_result"
  | "answer"
  | "no_evidence"
  | "out_of_scope"
  | "message"
  | "unavailable"

export type MissingField = "address" | "activity" | "activity_choice" | "surface_m2"

export type FieldOrigin = "chat" | "form" | "document" | "system"

export interface Citation {
  n: number | "caso"
  source_code: string
  title: string
  section?: string | null
  fragment?: string | null
  url?: string | null
  official: boolean
  label?: string | null
  official_sources?: { source_code: string; title: string; url: string | null }[]
  sources?: string[]
}

export interface ChatReply {
  kind: ReplyKind
  text: string
  notices: { code: string; text: string }[]
  citations: Citation[]
  retry_after_seconds?: number
}

export interface CaseFieldValue {
  value: string | number | boolean
  origin: FieldOrigin
}

export interface FieldChange {
  field: string
  before: unknown
  after: unknown
  origin: FieldOrigin
}

export interface EligibilityCheck {
  condition: string
  status: "met" | "not_met" | "unknown" | "needs_review" | "self_check"
  detail: string
  origin?: "declared"
  field?: string
  limit_m2?: number
}

export interface ProcedureVariant {
  code: string
  name: string
  description?: string | null
  source_version_id?: number | null
  cost?: { kind: "free" | "fee"; label: string; basis?: string; source_version_id?: number | null } | null
  eligibility?: {
    status: "not_eligible" | "needs_review" | "no_blocking_condition_found"
    checks: EligibilityCheck[]
  }
}

export interface ProcedureItem {
  code: string
  name: string
  pasos?: { order: number; title: string; description?: string | null; source_version_id?: number | null }[]
  variantes?: ProcedureVariant[]
}

export interface RequirementItem {
  kind: "requisito" | "documento" | "condicion"
  code: string
  title: string
  description?: string | null
  status: "required" | "conditional" | "met" | "not_met" | "missing_data" | "needs_review" | "self_check" | "unknown"
  source_version_id?: number | null
  is_document?: boolean
  detail?: string | null
  unlocked_by?: string
  origin?: "declared"
}

export interface CaseRequirements {
  procedures: { code: string; name: string; variant_code?: string | null; variant_name?: string | null; eligibility_status?: string | null }[]
  required: RequirementItem[]
  conditional: RequirementItem[]
  self_check: RequirementItem[]
  pending: { field: string; unlocks: string[] }[]
  cost: ProcedureVariant["cost"]
}

export interface CaseSource {
  source_version_id: number
  code: string
  name: string
  publisher?: string | null
  version?: string | null
  url?: string | null
  published_at?: string | null
}

/** Respuesta de /territory 1.3 (también llega como `case` en /chat). */
export interface CaseData {
  contract_version?: string
  status: "resolved" | "partial" | "needs_activity" | "needs_activity_confirmation" | "needs_address"
  activity?: {
    code?: string | null
    name?: string | null
    status?: "ambiguous" | "not_found" | string
    candidates?: { code: string; name: string }[]
  } | null
  location?: {
    address_input?: string | null
    address_normalized?: string | null
    latitude: number
    longitude: number
    smp?: string | null
    usig_map_url?: string | null
  } | null
  territory?: {
    parcel?: { smp?: string | null; geometry?: unknown; geometry_status?: string | null; partida_ma?: number | null } | null
    administrative?: { barrio?: { name: string } | null; comuna?: { name: string } | null }
    urbanism?: {
      status: string
      mixturas: number[]
      special_districts: { special_code?: string; group_code?: string }[]
      indicators?: Record<string, unknown>
    }
  }
  compatibility?: {
    status: "compatible" | "conditional" | "council_review" | "not_compatible" | "insufficient_data"
    selected_mixtura?: number | null
    notes?: string[]
  } | null
  procedure_type_mapping?: { procedure_type_code?: string | null; procedure_type_label?: string | null } | null
  procedures?: { status: string; items: ProcedureItem[] }
  case_requirements?: CaseRequirements | null
  query?: { parameters?: { surface_m2?: number | null } }
  sources?: CaseSource[]
  warnings?: string[]
  next_action?: string | null
  trace?: { query_run_id?: string | null }
}

export interface ChatResponse {
  contract_version: string
  conversation_id: string
  turn_id: string | null
  state: "collecting" | "case_ready"
  reply: ChatReply
  quick_replies: { option_id: string; label: string }[]
  missing: MissingField[]
  pending_checks?: string[]
  address_not_found?: boolean
  case_fields?: Record<string, CaseFieldValue>
  changes?: FieldChange[]
  case_changed: boolean
  case: CaseData | null
  warnings: string[]
  execution: { ai_used: boolean; models: string[]; fallback: string | null }
  trace: { query_run_id: string | null; latency_ms: number }
}

export interface BackendError {
  code: string
  message: string
  status: number
  requestId?: string
  retryAfterSeconds?: number
}

/** Resultado de una server action: los errores viajan como datos (Next oculta los `throw` en producción). */
export type ActionResult<T> =
  | { ok: true; data: T; error?: undefined }
  | { ok: false; error: BackendError; data?: undefined }

// ---------------------------------------------------------------------------
// Etiquetas
// ---------------------------------------------------------------------------

export const FIELD_LABELS: Record<string, string> = {
  address: "Dirección",
  activity_code: "Rubro",
  surface_m2: "Superficie",
  street_width_m: "Ancho de calle",
  frontage_m: "Frente",
  has_mezzanine: "Entrepiso",
  location_type: "Ubicación del local",
  accessibility_compliant: "Accesibilidad",
  sells_excluded_products: "Productos excluidos",
  requires_specific_regime: "Régimen específico",
  is_ph: "Propiedad horizontal (PH)",
}

export const ORIGIN_LABELS: Record<FieldOrigin, string> = {
  chat: "Lo dijiste en el chat",
  form: "Del formulario",
  document: "De un documento",
  system: "Del sistema",
}

const LOCATION_LABELS: Record<string, string> = {
  ninguna: "A la calle (no excluida)",
  galeria: "En galería",
  centro_comercial: "En centro comercial",
  paseo_compras: "En paseo de compras",
  mercado: "En mercado",
  patio_gastronomico: "En patio gastronómico",
  estacion_subte: "En estación de subte",
  estacion_tren: "En estación de tren",
  aeropuerto: "En aeropuerto",
  complejo_comercial: "En complejo comercial",
}

export function formatFieldValue(field: string, value: unknown): string {
  if (value === null || value === undefined || value === "") return "Sin dato"
  if (field === "surface_m2") return `${value} m²`
  if (field === "location_type") return LOCATION_LABELS[String(value)] ?? String(value)
  if (field === "has_mezzanine") return value ? "Tiene entrepiso" : "Sin entrepiso"
  if (field === "accessibility_compliant") return value ? "Cumple" : "No cumple"
  if (typeof value === "boolean") return value ? "Sí" : "No"
  return String(value)
}

// ---------------------------------------------------------------------------
// Vía exprés: lectura fiel de la elegibilidad
// ---------------------------------------------------------------------------

export type ViaTone = "ok" | "review" | "block" | "pending"

export interface ViaResumen {
  code: string | null
  label: string
  tone: ViaTone
  estado: string
  detalle: string | null
  bloqueos: EligibilityCheck[]
  pendientes: EligibilityCheck[]
  costo: ProcedureVariant["cost"] | null
  sourceVersionId: number | null
}

export function selectedVariant(caso: CaseData | null): ProcedureVariant | null {
  const code = caso?.procedure_type_mapping?.procedure_type_code
  for (const item of caso?.procedures?.items ?? []) {
    for (const variant of item.variantes ?? []) {
      if (!code || variant.code === code) return variant
    }
  }
  return null
}

export function resumenVia(caso: CaseData | null): ViaResumen {
  const label = caso?.procedure_type_mapping?.procedure_type_label ?? "Vía de trámite"
  const variant = selectedVariant(caso)
  const checks = variant?.eligibility?.checks ?? []
  const bloqueos = checks.filter((c) => c.status === "not_met")
  const pendientes = checks.filter((c) => c.status === "unknown" || c.status === "needs_review" || c.status === "self_check")
  const base = {
    code: variant?.code ?? caso?.procedure_type_mapping?.procedure_type_code ?? null,
    label,
    bloqueos,
    pendientes,
    costo: variant?.cost ?? caso?.case_requirements?.cost ?? null,
    sourceVersionId: variant?.source_version_id ?? null,
  }
  if (!caso || !variant) {
    return { ...base, tone: "pending", estado: "Elegibilidad pendiente", detalle: "Todavía no hay una vía de trámite evaluada para tu caso." }
  }
  if (bloqueos.length) {
    return {
      ...base,
      tone: "block",
      estado: "No cumple una condición",
      detalle: `${bloqueos[0].detail} Corresponde otra vía de trámite: consultalo en TAD.`,
    }
  }
  if (pendientes.length) {
    return {
      ...base,
      tone: "review",
      estado: "Falta confirmar datos",
      detalle: `Quedan ${pendientes.length} condición(es) por confirmar. Mientras tanto no se puede asegurar que la vía aplique.`,
    }
  }
  return {
    ...base,
    tone: "ok",
    estado: "Sin condiciones que lo impidan",
    detalle: "Con los datos informados no encontramos condiciones que la excluyan. No es una aprobación.",
  }
}

export function sourceById(caso: CaseData | null, id: number | null | undefined): CaseSource | null {
  if (id == null) return null
  return caso?.sources?.find((s) => s.source_version_id === id) ?? null
}

// ---------------------------------------------------------------------------
// Estado de la pantalla principal (diseño UXUI: hero y 7 estados de respuesta)
// ---------------------------------------------------------------------------

export type ResponseVariant =
  | "datos_incompletos"
  | "actividad_poco_especifica"
  | "campo_vacio"
  | "sin_datos_territoriales"
  | "sin_resultados"
  | "error_temporal"
  | "fuera_de_alcance"

/** Qué tarjeta del diseño corresponde a una respuesta del chat. null = no es un estado de aclaración. */
export function variantFromChat(chat: ChatResponse | null): ResponseVariant | null {
  if (!chat) return null
  if (chat.reply.kind === "out_of_scope") return "fuera_de_alcance"
  if (chat.reply.kind === "unavailable") return "error_temporal"
  if (chat.address_not_found) return "sin_datos_territoriales"
  // Rubro ambiguo ("cafetería"): la persona sí dijo la actividad; alcanza con la pregunta y los botones.
  if (chat.missing.includes("activity_choice")) return null
  if (chat.missing.includes("activity")) {
    return chat.case?.activity?.status === "not_found" ? "sin_resultados" : "actividad_poco_especifica"
  }
  if (chat.missing.includes("surface_m2")) return "datos_incompletos"
  return null
}

export function variantFromError(error: BackendError): ResponseVariant {
  if (error.code === "EMPTY_INPUT") return "campo_vacio"
  if (error.status === 422) return "sin_resultados"
  return "error_temporal"
}

export function formatearDireccion(dir?: string | null): string {
  const limpia = (dir ?? "").trim()
  if (!limpia) return ""

  // Si viene todo en mayúsculas, pasamos a capitalización de palabras
  const base =
    limpia === limpia.toUpperCase()
      ? limpia
          .toLowerCase()
          .replace(/(^|\s|,)\S/g, (l) => l.toUpperCase())
          .replace(/\bCaba\b/g, "CABA")
      : limpia

  // Acomoda "Corrientes Av. 2500" o "Corrientes Av. 2500, CABA" -> "Av. Corrientes 2500..."
  return base.replace(
    /^(.+?)\s+(Av\.?|Avenida|Avda\.?)\s+(\d+[^,]*)(?:,\s*(.+))?$/i,
    (_match, calle, _av, altura, resto) => {
      const avNormalizada = "Av."
      const principal = `${avNormalizada} ${calle.trim()} ${altura.trim()}`
      return resto ? `${principal}, ${resto.trim()}` : principal
    }
  )
}
