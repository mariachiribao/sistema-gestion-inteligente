"use client"

import React, { useEffect, useRef, useState } from "react"
import { useConsulta } from "../consulta/use-consulta"
import { CitasRespuesta } from "./CitasRespuesta"

export interface PreguntaFrecuenteItem {
  id: string
  pregunta: string
}

interface AsistenteTadiaProps {
  tituloHeader?: string
  titulo?: string
  subtitulo?: string
  etiquetaFaq?: string
  placeholder?: string
  preguntasFrecuentes?: PreguntaFrecuenteItem[]
  /** Etapa de la simulación, si el chat está dentro del expediente (se antepone a la pregunta). */
  etapa?: string
}

const FAQS_DEFAULT: PreguntaFrecuenteItem[] = [
  { id: "cumple-local", pregunta: "¿Cómo sé si mi local cumple las condiciones de la vía exprés?" },
  { id: "que-trámite", pregunta: "¿Qué trámite tengo que hacer y dónde lo inicio?" },
  { id: "que-hago-despues", pregunta: "¿Qué tengo que hacer después de que me autoricen?" },
]

/**
 * Asistente TADiA. Usa la MISMA conversación que el cuadro principal (POST /api/v1/chat con el
 * mismo conversation_id, COMUNICADO §12): si la persona dice "en realidad son 250 m²", el caso
 * se reevalúa y el panel cambia.
 */
export function AsistenteTadia({
  tituloHeader = "ASISTENTE TADIA",
  titulo = "¿Tenés dudas sobre tu caso?",
  subtitulo = "Preguntá lo que necesites o contá un dato nuevo del local: el panel se actualiza con lo que digas.",
  etiquetaFaq = "PREGUNTAS FRECUENTES",
  placeholder = "Escribí tu pregunta…",
  preguntasFrecuentes = FAQS_DEFAULT,
  etapa,
}: AsistenteTadiaProps) {
  const { mensajes, enviarMensaje, cargando, chat, reintentarEn, seleccionarOpcionActividad, opcionesActividad } = useConsulta()
  const [input, setInput] = useState("")
  const chatEndRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" })
  }, [mensajes.length, cargando])

  const bloqueado = cargando || Boolean(reintentarEn)
  const redactado = chat?.warnings?.includes("PERSONAL_DATA_REDACTED")

  async function enviar(texto: string) {
    const limpia = texto.trim()
    if (!limpia || bloqueado) return
    setInput("")
    // Contexto de la etapa sin datos personales: solo el nombre del paso (máx. 1000 caracteres).
    const mensaje = etapa ? `Sobre el paso "${etapa}": ${limpia}` : limpia
    await enviarMensaje(mensaje.slice(0, 1000))
  }

  return (
    <section
      style={{ background: "linear-gradient(90deg, #0C203B 0%, #1A3263 54%, #2C428E 100%)" }}
      className="w-full max-w-full min-w-0 rounded-2xl p-4 text-white shadow-md sm:p-7"
      aria-label="Asistente TADiA"
    >
      <div className="flex items-center gap-3 border-b border-white/15 pb-3.5 sm:pb-4">
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-white/15 bg-white/10">
          <svg aria-hidden="true" viewBox="0 0 24 24" className="h-4 w-4 text-[#7DD3FC]" fill="currentColor">
            <path d="M12 2L14.4 9.6L22 12L14.4 14.4L12 22L9.6 14.4L2 12L9.6 9.6L12 2Z" />
          </svg>
        </div>
        <span className="truncate text-[11px] font-bold uppercase tracking-[0.12em] text-[#93C5FD]">{tituloHeader}</span>
      </div>

      <div className="mt-4 min-w-0 sm:mt-5">
        <h2 className="break-words text-lg font-bold tracking-tight text-white sm:text-2xl">{titulo}</h2>
        <p className="mt-1.5 break-words text-xs leading-relaxed text-slate-300 sm:text-sm">{subtitulo}</p>
      </div>

      <div className="mt-5 sm:mt-6">
        <p className="text-[10px] font-bold uppercase tracking-[0.12em] text-[#7DD3FC]">{etiquetaFaq}</p>
        <div className={`mt-3 grid grid-cols-1 gap-2.5 ${etapa ? "" : "sm:grid-cols-2 sm:gap-3 xl:grid-cols-3"}`}>
          {preguntasFrecuentes.map((item) => (
            <button
              key={item.id}
              type="button"
              disabled={bloqueado}
              onClick={() => void enviar(item.pregunta)}
              className="flex min-h-12 min-w-0 cursor-pointer items-center rounded-xl border border-white/20 bg-white/[0.07] p-3 text-left text-xs font-medium leading-relaxed text-white/95 transition-all hover:border-[#7DD3FC]/60 hover:bg-white/[0.13] disabled:cursor-not-allowed disabled:opacity-60 sm:min-h-[4.75rem] sm:items-start sm:p-3.5 sm:text-[13px]"
            >
              <span className="break-words">{item.pregunta}</span>
            </button>
          ))}
        </div>
      </div>

      {(mensajes.length > 0 || cargando) && (
        <div
          aria-live="polite"
          className="mt-4 max-h-72 space-y-3 overflow-y-auto rounded-xl border border-white/15 bg-[#081529]/55 p-3.5 pr-2.5 sm:mt-5 sm:max-h-80 sm:p-4"
        >
          {mensajes.map((msg) => (
            <div key={msg.id} className={`flex min-w-0 flex-col ${msg.rol === "persona" ? "items-end" : "items-start"}`}>
              <span className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                {msg.rol === "persona" ? "Vos" : "Asistente TADiA"}
              </span>
              <div
                className={`max-w-[92%] break-words rounded-xl px-3.5 py-2.5 sm:max-w-[90%] ${msg.rol === "persona"
                  ? "bg-[#2C428E] text-white text-xs sm:text-sm whitespace-pre-line"
                  : msg.error
                    ? "border border-red-300/40 bg-red-500/10 text-red-100 text-xs sm:text-sm"
                    : "border border-white/10 bg-white text-slate-800"
                  }`}
              >
                {msg.rol === "persona" || msg.error ? (
                  msg.texto
                ) : (
                  <>
                    {msg.avisos?.map((a) => (
                      <p key={a.code} className="mb-2 rounded-md bg-amber-50 p-2 text-xs text-amber-900">{a.text}</p>
                    ))}
                    <CitasRespuesta texto={msg.texto} citas={msg.citas ?? []} />
                  </>
                )}
              </div>
            </div>
          ))}

          {cargando && (
            <div className="flex items-center gap-2 text-xs text-[#93C5FD]">
              <span className="inline-flex gap-1" aria-hidden>
                <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#7DD3FC] [animation-delay:-0.3s]" />
                <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#7DD3FC] [animation-delay:-0.15s]" />
                <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#7DD3FC]" />
              </span>
              <span>Consultando las fuentes…</span>
            </div>
          )}
          <div ref={chatEndRef} />
        </div>
      )}

      {!cargando && opcionesActividad.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-2">
          {opcionesActividad.map((o) => (
            <button
              key={o.optionId}
              type="button"
              disabled={bloqueado}
              onClick={() => void seleccionarOpcionActividad(o)}
              className="rounded-lg border border-white/30 bg-white/10 px-3 py-1.5 text-xs font-medium text-white hover:bg-white/20 cursor-pointer"
            >
              {o.label}
            </button>
          ))}
        </div>
      )}

      {redactado && (
        <p className="mt-3 text-[11px] text-amber-200">
          Quitamos datos personales de tu consulta (DNI, teléfonos, correos). No hace falta incluirlos.
        </p>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault()
          void enviar(input)
        }}
        className="mt-4 sm:mt-5"
      >
        <div className="flex items-center gap-2 rounded-2xl bg-white p-1.5 pl-3.5 shadow-sm sm:p-2 sm:pl-4">
          <input
            type="text"
            value={input}
            maxLength={900}
            onChange={(e) => setInput(e.target.value)}
            placeholder={reintentarEn ? `Esperá ${reintentarEn} s para volver a preguntar` : placeholder}
            disabled={cargando}
            aria-label="Pregunta para el asistente"
            className="min-w-0 flex-1 bg-transparent text-sm text-slate-800 placeholder:text-slate-400 focus:outline-none disabled:opacity-60"
          />
          <button
            type="submit"
            disabled={bloqueado || !input.trim()}
            aria-label="Enviar pregunta"
            style={{ background: "linear-gradient(135deg, #136F8A 0%, #2B4C9B 100%)" }}
            className="flex h-10 w-10 shrink-0 cursor-pointer items-center justify-center rounded-xl text-white transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <svg aria-hidden="true" viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M5 12h14" />
              <path d="m12 5 7 7-7 7" />
            </svg>
          </button>
        </div>
      </form>

      <p className="mt-3 text-[11px] leading-snug text-slate-300">
        Respuestas orientativas generadas con IA a partir de fuentes oficiales. No reemplazan la normativa ni la evaluación de la AGC.
      </p>
    </section>
  )
}
