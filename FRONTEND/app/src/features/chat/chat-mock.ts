export type ChatRole = "user" | "assistant"

export type ChatNotice = {
  code: string
  text: string
}

export type ChatCitation = {
  n: number
  title: string
  url?: string
}

export type ChatClarificationOption = {
  option_id: string
  label: string
}

export type ChatClarification = {
  field: string
  options: ChatClarificationOption[]
  allow_free_text?: boolean
}

export type ChatErrorKind = "429" | "503" | "address_not_found"

export type ChatState =
  | "collecting"
  | "needs_clarification"
  | "case_ready"
  | "out_of_scope"
  | "error"

export type MockChatResponse = {
  contract_version: "chat-1.0"
  conversation_id: string
  state: ChatState
  reply: {
    text: string
    notices: ChatNotice[]
    citations: ChatCitation[]
  }
  clarification: ChatClarification | null
  case: Record<string, unknown> | null
  case_changed: boolean
  errorKind?: ChatErrorKind
}

export type ChatMessageItem = {
  id: string
  role: ChatRole
  text: string
  notices?: ChatNotice[]
  citations?: ChatCitation[]
  clarification?: ChatClarification | null
  selectedChoice?: { option_id: string; label?: string } | null
  errorKind?: ChatErrorKind
  timestamp: string
}

export type SimulatedScenario =
  | "auto"
  | "needs_clarification"
  | "case_ready"
  | "429"
  | "503"
  | "address_not_found"

const DEFAULT_CONVERSATION_ID = "conv-sim-001"

function esperar(ms: number) {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

export async function simularRespuestaChat(params: {
  conversationId: string | null
  message: string
  choice: { option_id: string } | null
  scenario?: SimulatedScenario
  delayMs?: number
}): Promise<MockChatResponse> {
  const convId = params.conversationId || DEFAULT_CONVERSATION_ID
  const delay = params.delayMs ?? 6000 // ~6 s como /territory hoy

  await esperar(delay)

  // Escenarios forzados desde el selector de pruebas
  if (params.scenario === "429") {
    return {
      contract_version: "chat-1.0",
      conversation_id: convId,
      state: "error",
      reply: {
        text: "Alcanzaste el límite temporal de consultas (429). Esperá unos segundos y volvé a intentar.",
        notices: [
          {
            code: "RATE_LIMIT_EXCEEDED",
            text: "Límite de consultas superado (HTTP 429)",
          },
        ],
        citations: [],
      },
      clarification: null,
      case: null,
      case_changed: false,
      errorKind: "429",
    }
  }

  if (params.scenario === "503") {
    return {
      contract_version: "chat-1.0",
      conversation_id: convId,
      state: "error",
      reply: {
        text: "El servicio de orientación territorial no está disponible en este momento (503). Intentá nuevamente más tarde.",
        notices: [
          {
            code: "SERVICE_UNAVAILABLE",
            text: "Servicio temporalmente caído (HTTP 503)",
          },
        ],
        citations: [],
      },
      clarification: null,
      case: null,
      case_changed: false,
      errorKind: "503",
    }
  }

  if (params.scenario === "address_not_found") {
    return {
      contract_version: "chat-1.0",
      conversation_id: convId,
      state: "collecting",
      reply: {
        text: "No pude ubicar la dirección indicada dentro de CABA. Revisá la calle y la altura o indicá una intersección.",
        notices: [
          {
            code: "ADDRESS_NOT_FOUND",
            text: "Dirección no encontrada en el padrón territorial",
          },
        ],
        citations: [
          {
            n: 1,
            title: "USIG — Geocodificador Oficial CABA",
            url: "https://usig.buenosaires.gob.ar/apis/",
          },
        ],
      },
      clarification: null,
      case: null,
      case_changed: false,
      errorKind: "address_not_found",
    }
  }

  // Si el usuario eligió una opción estructurada (choice.option_id)
  if (params.choice?.option_id) {
    const esParaLlevar = params.choice.option_id === "1.5.3"
    return {
      contract_version: "chat-1.0",
      conversation_id: convId,
      state: "case_ready",
      reply: {
        text: esParaLlevar
          ? "Listo: registré Cafetería (para llevar) en Av. Corrientes 2500 (Balvanera, Comuna 3). La parcela y el mix de usos permiten evaluar el encuadre."
          : "Listo: registré Cafetería (con mesas / consumo en el local) en Av. Corrientes 2500 (Balvanera, Comuna 3). Revisá los requisitos de superficie y sanitarios.",
        notices: [],
        citations: [
          {
            n: 1,
            title: "Código Urbanístico CABA — Cuadro de Usos",
            url: "https://data.buenosaires.gob.ar/dataset/codigo-urbanistico",
          },
          {
            n: 2,
            title: "Catastro Parcelario CABA (SMP 009-028-010B)",
            url: "https://data.buenosaires.gob.ar/dataset/parcelas",
          },
        ],
      },
      clarification: null,
      case: {
        smp: "009-028-010B",
        address: "CORRIENTES AV. 2500",
        option_id: params.choice.option_id,
      },
      case_changed: true,
    }
  }

  const textoLower = params.message.toLowerCase()

  if (
    params.scenario === "needs_clarification" ||
    textoLower.includes("cafeter") ||
    textoLower.includes("local") ||
    textoLower.includes("abrir")
  ) {
    return {
      contract_version: "chat-1.0",
      conversation_id: convId,
      state: "needs_clarification",
      reply: {
        text: "Ya ubiqué el local en Av. Corrientes 2500 (Balvanera). ¿La cafetería va a tener mesas o es para llevar?",
        notices: [
          {
            code: "CASE_ACTIVITY_NOT_CHOSEN",
            text: "Todavía no elegiste el rubro específico para cerrar el encuadre.",
          },
        ],
        citations: [
          {
            n: 1,
            title: "USIG — Servicios de geocodificación CABA",
            url: "https://usig.buenosaires.gob.ar/apis/",
          },
        ],
      },
      clarification: {
        field: "activity",
        options: [
          { option_id: "1.5", label: "Con mesas / consumo en el local" },
          { option_id: "1.5.3", label: "Para llevar" },
        ],
        allow_free_text: true,
      },
      case: {
        smp: "009-028-010B",
        address: "CORRIENTES AV. 2500",
      },
      case_changed: true,
    }
  }

  return {
    contract_version: "chat-1.0",
    conversation_id: convId,
    state: "case_ready",
    reply: {
      text: `Analicé tu consulta "${params.message.trim()}" en CABA. Podés avanzar con la verificación de rubro y parcela.`,
      notices: [],
      citations: [
        {
          n: 1,
          title: "Código Urbanístico — GCBA",
          url: "https://data.buenosaires.gob.ar/dataset/codigo-urbanistico",
        },
      ],
    },
    clarification: null,
    case: { resolved: true },
    case_changed: true,
  }
}