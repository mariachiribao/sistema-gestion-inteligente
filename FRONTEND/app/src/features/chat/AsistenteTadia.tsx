"use client"

import React, { useEffect, useRef, useState } from "react"
import { useConsulta } from "../consulta/use-consulta" // ajustá la ruta según tu carpeta
import { preguntarAlAsistente } from "../main/actions" // ajustá la ruta según tu carpeta

export interface PreguntaFrecuenteItem {
  id: string
  pregunta: string
  respuestaDefault: string
}

interface MensajeChat {
  id: string
  rol: "usuario" | "ia"
  texto: string
  animar?: boolean
}

interface AsistenteTadiaProps {
  tituloHeader?: string
  titulo?: string
  subtitulo?: string
  etiquetaFaq?: string
  placeholder?: string
  preguntasFrecuentes?: PreguntaFrecuenteItem[]
  /** Velocidad del efecto letra por letra en ms (default: 18ms) */
  velocidadEscrituraMs?: number
}

const FAQS_DEFAULT: PreguntaFrecuenteItem[] = [
  {
    id: "cumple-local",
    pregunta: "¿Cómo sé si mi local cumple?",
    respuestaDefault: "Desconocido",
  },
  {
    id: "verificar-ubicacion",
    pregunta: "¿Qué necesito para verificar la ubicación?",
    respuestaDefault: "Desconocido",
  },
  {
    id: "que-hago-despues",
    pregunta: "¿Qué hago después?",
    respuestaDefault: "Desconocido",
  },
]

function TextoTypewriter({
  texto,
  velocidadMs = 18,
  onTick,
}: {
  texto: string
  velocidadMs?: number
  onTick?: () => void
}) {
  const [mostrado, setMostrado] = useState("")
  const [terminado, setTerminado] = useState(false)

  useEffect(() => {
    setMostrado("")
    setTerminado(false)
    let indice = 0

    const interval = setInterval(() => {
      indice += 1
      setMostrado(texto.slice(0, indice))
      onTick?.()

      if (indice >= texto.length) {
        clearInterval(interval)
        setTerminado(true)
      }
    }, velocidadMs)

    return () => clearInterval(interval)
  }, [texto, velocidadMs])

  return (
    <span className="break-words whitespace-pre-line">
      {mostrado}
      {!terminado && (
        <span
          aria-hidden="true"
          className="ml-0.5 inline-block h-3.5 w-1.5 animate-pulse bg-[#7DD3FC] align-middle"
        />
      )}
    </span>
  )
}

function limpiarTextoAsistente(texto: string): string {
  return texto
    .replace(/\[caso\]/gi, " ")
    .replace(/\[\d+\]/g, "")
    .replace(/\s+([.,;:!?])/g, "$1")
    .replace(/[ \t]{2,}/g, " ")
    .replace(/(?:^|\s+)(\d+\.\s+)/g, (_match, num, offset) =>
      offset === 0 ? num : `\n\n${num}`
    )
    .replace(/\n{3,}/g, "\n\n")
    .trim()
}

function extraerTextoRespuestaAssistant(data: unknown): string {
  if (!data) return ""
  if (typeof data === "string") return limpiarTextoAsistente(data)

  if (typeof data === "object") {
    const obj = data as Record<string, any>
    const candidatos = [
      obj.answer,
      obj.reply?.text,
      obj.reply,
      obj.response,
      obj.message,
      obj.text,
      obj.data?.answer,
      obj.data?.reply?.text,
      obj.data?.message,
    ]

    for (const c of candidatos) {
      if (typeof c === "string" && c.trim()) {
        return limpiarTextoAsistente(c)
      }
    }
  }

  return ""
}

function extraerMensajeErrorBackend(err: unknown): string {
  if (!err) {
    return "Desconocido"
  }
  if (typeof err === "string") {
    return limpiarTextoAsistente(err) || "Desconocido"
  }
  if (typeof err === "object") {
    const obj = err as Record<string, any>
    if (typeof obj.message === "string" && obj.message.trim()) {
      return limpiarTextoAsistente(obj.message) || "Desconocido"
    }
    if (typeof obj.detail === "string" && obj.detail.trim()) {
      return limpiarTextoAsistente(obj.detail) || "Desconocido"
    }
    if (typeof obj.error === "string" && obj.error.trim()) {
      return limpiarTextoAsistente(obj.error) || "Desconocido"
    }
  }
  return "Desconocido"
}

export function AsistenteTadia({
  tituloHeader = "ASISTENTE TADIA",
  titulo = "¿Tenés dudas sobre los pasos presentados?",
  subtitulo = "Consultá sobre los requisitos, pasos y dudas generales del trámite.",
  etiquetaFaq = "PREGUNTAS FRECUENTES",
  placeholder = "Escribí tu pregunta...",
  preguntasFrecuentes = FAQS_DEFAULT,
  velocidadEscrituraMs = 18,
}: AsistenteTadiaProps) {
  const ctx = useConsulta() as any
  const { consultaConfirmada, pendiente, conversationId } = ctx ?? {}

  const [input, setInput] = useState("")
  const [mensajes, setMensajes] = useState<MensajeChat[]>([])
  const [cargando, setCargando] = useState(false)
  const chatEndRef = useRef<HTMLDivElement | null>(null)

  const consultaActiva = consultaConfirmada ?? pendiente
  const queryRunId: string | undefined =
    consultaActiva?.trace?.query_run_id ??
    consultaActiva?.query_run_id ??
    consultaActiva?.query_id

  const scrollAlFinal = () => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" })
  }

  useEffect(() => {
    if (mensajes.length > 0 || cargando) {
      scrollAlFinal()
    }
  }, [mensajes, cargando])

  const consultarAssistant = async (pregunta: string): Promise<string> => {
    const idConsulta = queryRunId ?? conversationId ?? ""
    const res = await preguntarAlAsistente(idConsulta, pregunta)

    const texto = extraerTextoRespuestaAssistant(res)
    if (texto) return texto

    return "Desconocido"
  }

  const notificarConsultaPasos = (pregunta: string, respuesta: string) => {
    const payload = { pregunta, respuesta }
    ctx?.registrarConsultaAsistente?.(payload)
    if (typeof window !== "undefined") {
      window.dispatchEvent(
        new CustomEvent("tadia:consulta-asistente", { detail: payload })
      )
    }
  }

  const enviarPregunta = async (textoPregunta: string) => {
    const limpia = textoPregunta.trim()
    if (!limpia || cargando) return

    const idUsuario = `u-${Date.now()}`
    setMensajes((prev) => [
      ...prev,
      { id: idUsuario, rol: "usuario", texto: limpia },
    ])
    setInput("")
    setCargando(true)

    try {
      const respuesta = await consultarAssistant(limpia)

      setMensajes((prev) => [
        ...prev,
        {
          id: `ia-${Date.now()}`,
          rol: "ia",
          texto: respuesta,
          animar: true,
        },
      ])

      notificarConsultaPasos(limpia, respuesta)
    } catch (err) {
      const mensajeError = extraerMensajeErrorBackend(err)
      setMensajes((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          rol: "ia",
          texto: mensajeError,
          animar: true,
        },
      ])
    } finally {
      setCargando(false)
    }
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    void enviarPregunta(input)
  }

  return (
    <section
      style={{
        background:
          "linear-gradient(90deg, #0C203B 0%, #1A3263 54%, #2C428E 100%)",
      }}
      className="w-full max-w-full min-w-0 rounded-2xl p-4 text-white shadow-md sm:p-7"
    >
      {/* Cabecera superior con ícono chispa y nombre */}
      <div className="flex items-center gap-3 border-b border-white/15 pb-3.5 sm:pb-4">
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-white/15 bg-white/10">
          <svg
            aria-hidden="true"
            viewBox="0 0 24 24"
            className="h-4 w-4 text-[#7DD3FC]"
            fill="currentColor"
          >
            <path d="M12 2L14.4 9.6L22 12L14.4 14.4L12 22L9.6 14.4L2 12L9.6 9.6L12 2Z" />
          </svg>
        </div>
        <div className="flex min-w-0 flex-1 items-center justify-between gap-2">
          <span className="truncate text-[11px] font-bold uppercase tracking-[0.12em] text-[#93C5FD]">
            {tituloHeader}
          </span>
          {conversationId ? (
            <span
              title={`Conversación activa: ${conversationId}`}
              className="max-w-[7.5rem] shrink-0 truncate rounded-full border border-white/15 bg-white/10 px-2.5 py-0.5 font-mono text-[10px] text-slate-200 sm:max-w-none"
            >
              {conversationId.slice(0, 12)}
            </span>
          ) : (
            <span className="shrink-0 rounded-full border border-white/15 bg-white/10 px-2.5 py-0.5 font-mono text-[10px] text-slate-300">
              Desconocido
            </span>
          )}
        </div>
      </div>

      {/* Título y subtítulo */}
      <div className="mt-4 min-w-0 sm:mt-5">
        <h2 className="break-words text-lg font-bold tracking-tight text-white sm:text-2xl">
          {titulo}
        </h2>
        <p className="mt-1.5 break-words text-xs leading-relaxed text-slate-300 sm:text-sm">
          {subtitulo}
        </p>
      </div>

      {/* Preguntas frecuentes */}
      <div className="mt-5 sm:mt-6">
        <p className="text-[10px] font-bold uppercase tracking-[0.12em] text-[#7DD3FC]">
          {etiquetaFaq}
        </p>

        <div className="mt-3 grid grid-cols-1 gap-2.5 sm:grid-cols-2 sm:gap-3 xl:grid-cols-3">
          {preguntasFrecuentes.map((item) => (
            <button
              key={item.id}
              type="button"
              disabled={cargando}
              onClick={() => void enviarPregunta(item.pregunta)}
              className="flex min-h-12 min-w-0 cursor-pointer items-center rounded-xl border border-white/20 bg-white/[0.07] p-3 text-left text-xs font-medium leading-relaxed text-white/95 transition-all hover:border-[#7DD3FC]/60 hover:bg-white/[0.13] disabled:cursor-not-allowed disabled:opacity-60 sm:min-h-[4.75rem] sm:items-start sm:p-3.5 sm:text-[13px]"
            >
              <span className="break-words">{item.pregunta}</span>
            </button>
          ))}
        </div>
      </div>

      {/* Área de conversación / respuestas con efecto letra por letra */}
      {(mensajes.length > 0 || cargando) && (
        <div
          style={{
            scrollbarWidth: "thin",
            scrollbarColor: "rgba(147, 197, 253, 0.35) transparent",
          }}
          className="mt-4 max-h-56 space-y-3 overflow-y-auto rounded-xl border border-white/15 bg-[#081529]/55 p-3.5 pr-2.5 sm:mt-5 sm:max-h-64 sm:p-4 [&::-webkit-scrollbar-button]:hidden [&::-webkit-scrollbar]:w-1.5 [&::-webkit-scrollbar-track]:bg-transparent [&::-webkit-scrollbar-thumb]:rounded-full [&::-webkit-scrollbar-thumb]:bg-white/20 hover:[&::-webkit-scrollbar-thumb]:bg-[#7DD3FC]/55"
        >
          {mensajes.map((msg) => (
            <div
              key={msg.id}
              className={`flex min-w-0 flex-col ${
                msg.rol === "usuario" ? "items-end" : "items-start"
              }`}
            >
              <span className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                {msg.rol === "usuario" ? "Vos" : "Asistente TADIA"}
              </span>
              <div
                className={`max-w-[92%] break-words whitespace-pre-line rounded-xl px-3.5 py-2.5 text-xs leading-relaxed sm:max-w-[90%] sm:text-sm ${
                  msg.rol === "usuario"
                    ? "bg-[#2C428E] text-white"
                    : "border border-white/10 bg-white/[0.08] text-slate-100"
                }`}
              >
                {msg.rol === "ia" && msg.animar ? (
                  <TextoTypewriter
                    texto={msg.texto}
                    velocidadMs={velocidadEscrituraMs}
                    onTick={scrollAlFinal}
                  />
                ) : (
                  msg.texto
                )}
              </div>
            </div>
          ))}

          {cargando && (
            <div className="flex items-center gap-2 text-xs text-[#93C5FD]">
              <span className="inline-flex gap-1">
                <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#7DD3FC] [animation-delay:-0.3s]" />
                <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#7DD3FC] [animation-delay:-0.15s]" />
                <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#7DD3FC]" />
              </span>
              <span>Escribiendo respuesta...</span>
            </div>
          )}

          <div ref={chatEndRef} />
        </div>
      )}

      {/* Input inferior blanco con botón degradado */}
      <form onSubmit={handleSubmit} className="mt-4 sm:mt-5">
        <div className="flex items-center gap-2 rounded-2xl bg-white p-1.5 pl-3.5 shadow-sm sm:p-2 sm:pl-4">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={placeholder}
            disabled={cargando}
            className="min-w-0 flex-1 bg-transparent text-sm text-slate-800 placeholder:text-slate-400 focus:outline-none disabled:opacity-60"
          />
          <button
            type="submit"
            disabled={cargando || !input.trim()}
            aria-label="Enviar pregunta"
            style={{
              background:
                "linear-gradient(135deg, #136F8A 0%, #2B4C9B 100%)",
            }}
            className="flex h-10 w-10 shrink-0 cursor-pointer items-center justify-center rounded-xl text-white transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <svg
              aria-hidden="true"
              viewBox="0 0 24 24"
              className="h-4 w-4"
              fill="none"
              stroke="currentColor"
              strokeWidth="2.2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M5 12h14" />
              <path d="m12 5 7 7-7 7" />
            </svg>
          </button>
        </div>
      </form>
    </section>
  )
}