"use client"

import React, { useEffect, useRef, useState } from "react"
import {
  simularRespuestaChat,
  type ChatClarificationOption,
  type ChatMessageItem,
  type SimulatedScenario,
} from "../chat-mock"

const STORAGE_KEY = "innova_sim_conversation_id"

function formatHora() {
  return new Date().toLocaleTimeString("es-AR", {
    hour: "2-digit",
    minute: "2-digit",
  })
}

export function ChatSimulado() {
  const [abierto, setAbierto] = useState(false)

  const [conversationId, setConversationId] = useState<string | null>(() => {
    if (typeof window === "undefined") return null
    try {
      return window.sessionStorage.getItem(STORAGE_KEY)
    } catch {
      return null
    }
  })

  const [messages, setMessages] = useState<ChatMessageItem[]>([
    {
      id: "welcome-1",
      role: "assistant",
      text: "Contame qué actividad querés desarrollar y en qué dirección de CABA.",
      notices: [
        {
          code: "CASE_ACTIVITY_NOT_CHOSEN",
          text: "Todavía no elegiste el rubro.",
        },
      ],
      citations: [],
      clarification: null,
      timestamp: formatHora(),
    },
  ])

  const [input, setInput] = useState(
    "quiero abrir una cafetería en av corrientes 2500"
  )
  const [escribiendo, setEscribiendo] = useState(false)
  const [scenario] = useState<SimulatedScenario>("auto")
  const [delaySeconds, setDelaySeconds] = useState<number>(6)

  const bottomRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    if (typeof window === "undefined") return
    try {
      if (conversationId) {
        window.sessionStorage.setItem(STORAGE_KEY, conversationId)
      } else {
        window.sessionStorage.removeItem(STORAGE_KEY)
      }
    } catch {
      // ignorar si sessionStorage no está disponible
    }
  }, [conversationId])

  useEffect(() => {
    if (!abierto) return
    bottomRef.current?.scrollIntoView({ behavior: "smooth" })
  }, [messages, escribiendo, abierto])

  useEffect(() => {
    if (!abierto) return
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setAbierto(false)
      }
    }
    window.addEventListener("keydown", onKeyDown)
    return () => window.removeEventListener("keydown", onKeyDown)
  }, [abierto])

  async function ejecutarTurno(params: {
    textoUsuarioVisible: string
    messagePayload: string
    choicePayload: { option_id: string } | null
    opcionElegida?: ChatClarificationOption
    forzarEscenario?: SimulatedScenario
  }) {
    if (escribiendo) return

    const userMsg: ChatMessageItem = {
      id: `user-${Date.now()}`,
      role: "user",
      text: params.textoUsuarioVisible,
      selectedChoice: params.opcionElegida
        ? {
            option_id: params.opcionElegida.option_id,
            label: params.opcionElegida.label,
          }
        : null,
      timestamp: formatHora(),
    }

    setMessages((prev) => [...prev, userMsg])
    setEscribiendo(true)

    try {
      const res = await simularRespuestaChat({
        conversationId,
        message: params.messagePayload,
        choice: params.choicePayload,
        scenario: params.forzarEscenario ?? scenario,
        delayMs: delaySeconds * 1000,
      })

      if (res.conversation_id) {
        setConversationId(res.conversation_id)
      }

      const assistantMsg: ChatMessageItem = {
        id: `assistant-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        role: "assistant",
        text: res.reply.text,
        notices: res.reply.notices,
        citations: res.reply.citations,
        clarification: res.clarification,
        errorKind: res.errorKind,
        timestamp: formatHora(),
      }

      setMessages((prev) => [...prev, assistantMsg])
    } finally {
      setEscribiendo(false)
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    const limpio = input.trim()
    if (!limpio || escribiendo) return

    setInput("")
    await ejecutarTurno({
      textoUsuarioVisible: limpio,
      messagePayload: limpio,
      choicePayload: null,
    })
  }

  // Al tocar un botón de respuesta rápida, se envía la elección estructurada { option_id }, NO el label como mensaje libre
  async function handleQuickChoice(opcion: ChatClarificationOption) {
    if (escribiendo) return
    await ejecutarTurno({
      textoUsuarioVisible: opcion.label,
      messagePayload: "",
      choicePayload: { option_id: opcion.option_id },
      opcionElegida: opcion,
    })
  }

  async function dispararErrorSimulado(tipo: "429" | "503" | "address_not_found") {
    const etiquetas: Record<typeof tipo, string> = {
      "429": "Probar límite de consultas (429)",
      "503": "Probar servicio caído (503)",
      address_not_found: "Probar dirección no encontrada en Av. Falsa 9999",
    }
    await ejecutarTurno({
      textoUsuarioVisible: etiquetas[tipo],
      messagePayload:
        tipo === "address_not_found"
          ? "quiero abrir un local en av falsa 9999"
          : input.trim() || "consulta de prueba",
      choicePayload: null,
      forzarEscenario: tipo,
    })
  }

  function handleNuevaConversacion() {
    setConversationId(null)
    setMessages([
      {
        id: `welcome-${Date.now()}`,
        role: "assistant",
        text: "Nueva conversación iniciada. Contame qué actividad querés hacer y en qué dirección.",
        notices: [
          {
            code: "CASE_ACTIVITY_NOT_CHOSEN",
            text: "Todavía no elegiste el rubro.",
          },
        ],
        citations: [],
        clarification: null,
        timestamp: formatHora(),
      },
    ])
  }

  return (
    <div className="fixed bottom-5 right-5 z-50 flex flex-col items-end gap-3">
      {abierto && (
        <div
          role="dialog"
          aria-label="Chat de orientación (simulado)"
          className="flex max-h-[84vh] w-[calc(100vw-2.5rem)] max-w-[450px] flex-col gap-3 rounded-3xl border border-white/20 bg-gradient-to-br from-[#0B1736] via-[#15255E] to-[#2B3D94] p-4 text-white shadow-2xl sm:p-5"
        >
          {/* Encabezado estilo imagen */}
          <header className="flex items-center justify-between gap-2 border-b border-white/15 pb-3">
            <div className="flex min-w-0 items-center gap-2.5">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-white/15 bg-white/10 text-base text-[#7DD3FC]">
                ✦
              </div>
              <div className="min-w-0">
                <h2 className="truncate text-xs font-bold uppercase tracking-[0.14em] text-white/95">
                  ASISTENTE TADIA
                </h2>
                <p className="truncate text-[11px] text-slate-300">
                  Sesión:{" "}
                  <span className="font-mono text-[#7DD3FC]">
                    {conversationId ?? "nueva"}
                  </span>
                </p>
              </div>
            </div>

            <div className="flex shrink-0 items-center gap-1.5">
              <label className="flex items-center gap-1 text-xs text-slate-200">
                <span className="sr-only sm:not-sr-only text-[11px] text-slate-300">
                  Demora:
                </span>
                <select
                  value={delaySeconds}
                  onChange={(e) => setDelaySeconds(Number(e.target.value))}
                  className="rounded-lg border border-white/20 bg-[#0E1B42] px-1.5 py-1 text-xs text-white focus:border-[#7DD3FC] focus:outline-none"
                >
                  <option value={6}>6 s</option>
                  <option value={1}>1 s</option>
                  <option value={0}>0 s</option>
                </select>
              </label>

              <button
                type="button"
                onClick={handleNuevaConversacion}
                className="cursor-pointer rounded-lg border border-white/20 bg-white/10 px-2 py-1 text-xs font-medium text-white transition-colors hover:bg-white/20"
              >
                Reiniciar
              </button>

              <button
                type="button"
                onClick={() => setAbierto(false)}
                aria-label="Cerrar chat"
                className="flex h-7 w-7 cursor-pointer items-center justify-center rounded-lg border border-white/20 bg-white/10 text-sm font-bold text-white/90 transition-colors hover:bg-white/20"
              >
                ×
              </button>
            </div>
          </header>

          {/* Atajos rápidos para probar estados de error */}
          <div className="flex flex-wrap items-center gap-1.5 rounded-2xl border border-white/10 bg-[#09122B]/60 p-2 text-xs">
            <span className="mr-0.5 text-[10px] font-bold uppercase tracking-wider text-[#7DD3FC]">
              Simular:
            </span>
            <button
              type="button"
              disabled={escribiendo}
              onClick={() => dispararErrorSimulado("429")}
              className="cursor-pointer rounded-lg border border-amber-300/35 bg-amber-400/15 px-2 py-1 text-[11px] font-medium text-amber-200 transition-colors hover:bg-amber-400/25 disabled:opacity-50"
            >
              429
            </button>
            <button
              type="button"
              disabled={escribiendo}
              onClick={() => dispararErrorSimulado("503")}
              className="cursor-pointer rounded-lg border border-rose-300/35 bg-rose-500/20 px-2 py-1 text-[11px] font-medium text-rose-200 transition-colors hover:bg-rose-500/30 disabled:opacity-50"
            >
              503
            </button>
            <button
              type="button"
              disabled={escribiendo}
              onClick={() => dispararErrorSimulado("address_not_found")}
              className="cursor-pointer rounded-lg border border-sky-300/35 bg-sky-400/15 px-2 py-1 text-[11px] font-medium text-sky-200 transition-colors hover:bg-sky-400/25 disabled:opacity-50"
            >
              Dirección inválida
            </button>
          </div>

          {/* Lista de mensajes */}
          <div className="flex min-h-[240px] flex-1 flex-col gap-3 overflow-y-auto rounded-2xl border border-white/10 bg-[#081026]/55 p-3">
            {messages.map((msg, idx) => {
              const esUltimoAsistente =
                msg.role === "assistant" && idx === messages.length - 1

              if (msg.role === "user") {
                return (
                  <div key={msg.id} className="flex flex-col items-end gap-1">
                    <div className="max-w-[85%] rounded-2xl rounded-br-sm border border-[#7DD3FC]/35 bg-gradient-to-r from-[#2646A8] to-[#3B59C9] px-3.5 py-2.5 text-sm text-white shadow-md">
                      <p>{msg.text}</p>
                      {msg.selectedChoice && (
                        <p className="mt-1 font-mono text-[11px] text-[#BAE6FD]">
                          choice:{" "}
                          {`{ option_id: "${msg.selectedChoice.option_id}" }`}
                        </p>
                      )}
                    </div>
                    <span className="text-[11px] text-slate-300/75">
                      {msg.timestamp}
                    </span>
                  </div>
                )
              }

              const estiloError =
                msg.errorKind === "429"
                  ? "border-amber-300/45 bg-amber-950/55"
                  : msg.errorKind === "503"
                    ? "border-rose-400/45 bg-rose-950/60"
                    : msg.errorKind === "address_not_found"
                      ? "border-sky-300/45 bg-sky-950/55"
                      : "border-white/20 bg-white/10 backdrop-blur-xs"

              return (
                <div key={msg.id} className="flex flex-col items-start gap-1">
                  <div
                    className={`w-full max-w-[94%] rounded-2xl rounded-bl-sm border p-3.5 text-sm text-white ${estiloError}`}
                  >
                    {msg.errorKind && (
                      <p className="mb-1 text-[11px] font-bold uppercase tracking-wider text-amber-300">
                        {msg.errorKind === "429" &&
                          "Error 429 — Límite de consultas"}
                        {msg.errorKind === "503" &&
                          "Error 503 — Servicio no disponible"}
                        {msg.errorKind === "address_not_found" &&
                          "Dirección no encontrada"}
                      </p>
                    )}

                    <p className="leading-relaxed text-white/95">{msg.text}</p>

                    {/* Avisos destacados */}
                    {msg.notices && msg.notices.length > 0 && (
                      <div className="mt-2.5 flex flex-col gap-1.5">
                        {msg.notices.map((notice) => (
                          <div
                            key={notice.code}
                            role="status"
                            className="rounded-xl border border-amber-300/35 bg-amber-400/15 px-3 py-1.5 text-xs font-medium text-amber-100"
                          >
                            Aviso: {notice.text}
                          </div>
                        ))}
                      </div>
                    )}

                    {/* Botones de respuesta rápida (envían choice.option_id estructurado) */}
                    {msg.clarification &&
                      msg.clarification.options.length > 0 &&
                      esUltimoAsistente &&
                      !escribiendo && (
                        <div className="mt-3 flex flex-wrap gap-2">
                          {msg.clarification.options.map((op) => (
                            <button
                              key={op.option_id}
                              type="button"
                              onClick={() => handleQuickChoice(op)}
                              className="cursor-pointer rounded-xl border border-white/25 bg-white/10 px-3 py-1.5 text-xs font-semibold text-white transition-colors hover:border-[#7DD3FC] hover:bg-white/20"
                            >
                              {op.label}{" "}
                              <span className="ml-1 font-mono text-[10px] text-[#7DD3FC]">
                                [{op.option_id}]
                              </span>
                            </button>
                          ))}
                        </div>
                      )}

                    {/* Fuentes citadas debajo de cada respuesta */}
                    {msg.citations && msg.citations.length > 0 && (
                      <div className="mt-3 border-t border-white/15 pt-2">
                        <p className="text-[11px] font-semibold uppercase tracking-wider text-[#7DD3FC]">
                          Fuentes citadas
                        </p>
                        <ul className="mt-1 flex flex-col gap-1">
                          {msg.citations.map((cit) => (
                            <li
                              key={cit.n}
                              className="flex items-center gap-1.5 text-xs text-slate-200"
                            >
                              <span className="inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-white/15 text-[10px] font-bold text-[#7DD3FC]">
                                {cit.n}
                              </span>
                              {cit.url ? (
                                <a
                                  href={cit.url}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="underline decoration-white/40 hover:text-[#7DD3FC]"
                                >
                                  {cit.title}
                                </a>
                              ) : (
                                <span>{cit.title}</span>
                              )}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                  <span className="text-[11px] text-slate-300/75">
                    {msg.timestamp}
                  </span>
                </div>
              )
            })}

            {/* Indicador de "escribiendo…" */}
            {escribiendo && (
              <div className="flex items-center gap-2 self-start rounded-2xl rounded-bl-sm border border-white/20 bg-white/10 px-3.5 py-2.5 text-xs text-slate-200">
                <span className="flex gap-1">
                  <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#7DD3FC] [animation-delay:-0.2s]" />
                  <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#7DD3FC] [animation-delay:-0.1s]" />
                  <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#7DD3FC]" />
                </span>
                <span>Escribiendo…</span>
              </div>
            )}

            <div ref={bottomRef} />
          </div>

          {/* Barra inferior blanca con botón degradado estilo imagen */}
          <form
            onSubmit={handleSubmit}
            className="flex items-center gap-2 rounded-2xl bg-white p-1.5 pl-3.5 shadow-lg"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={escribiendo}
              placeholder="Escribí tu pregunta..."
              className="flex-1 bg-transparent py-1.5 text-sm text-[#102A3A] placeholder:text-slate-400 focus:outline-none disabled:opacity-60"
            />
            <button
              type="submit"
              disabled={escribiendo || !input.trim()}
              className="cursor-pointer rounded-xl bg-gradient-to-r from-[#253B8E] to-[#3A56C4] px-3.5 py-2 text-xs font-semibold text-white transition-opacity hover:opacity-95 disabled:opacity-50"
            >
              {escribiendo ? "Enviando…" : "Enviar"}
            </button>
          </form>
        </div>
      )}

      {/* Botón flotante con la misma paleta */}
      <button
        type="button"
        onClick={() => setAbierto((prev) => !prev)}
        aria-expanded={abierto}
        className="flex cursor-pointer items-center gap-2.5 rounded-full border border-white/20 bg-gradient-to-r from-[#132257] to-[#2B3E99] px-4 py-3 text-sm font-semibold text-white shadow-xl transition-transform hover:scale-[1.02] active:scale-[0.99]"
      >
        <span className="text-base leading-none text-[#7DD3FC]">✦</span>
        <span>{abierto ? "Ocultar chat" : "Chat de orientación"}</span>
        {!abierto && messages.length > 1 && (
          <span className="rounded-full bg-white/15 px-2 py-0.5 font-mono text-xs text-[#BAE6FD]">
            {messages.length}
          </span>
        )}
      </button>
    </div>
  )
}