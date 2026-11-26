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
  /** Si arranca abierto o minimizado como botón flotante. */
  abiertoInicial?: boolean
}

const FAQS_DEFAULT: PreguntaFrecuenteItem[] = [
  { id: "cumple-local", pregunta: "¿Cómo sé si mi local cumple las condiciones de la vía exprés?" },
  { id: "que-trámite", pregunta: "¿Qué trámite tengo que hacer y dónde lo inicio?" },
  { id: "que-hago-despues", pregunta: "¿Qué tengo que hacer después de que me autoricen?" },
]

/**
- Asistente TADiA flotante y responsivo. Usa la MISMA conversación que el cuadro principal
- (POST /api/v1/chat con el mismo conversation_id, COMUNICADO §12).
 */
export function AsistenteTadia({
  tituloHeader = "ASISTENTE TADY",
  titulo = "¿Tenés dudas sobre tu caso?",
  subtitulo = "Preguntá lo que necesites o contá un dato nuevo del local: el panel se actualiza con lo que digas.",
  etiquetaFaq = "PREGUNTAS FRECUENTES",
  placeholder = "Escribí tu pregunta…",
  preguntasFrecuentes = FAQS_DEFAULT,
  etapa,
  abiertoInicial = false,
}: AsistenteTadiaProps) {
  const { mensajes, enviarMensaje, cargando, chat, reintentarEn, seleccionarOpcionActividad, opcionesActividad } = useConsulta()
  const [abierto, setAbierto] = useState(abiertoInicial)
  const [input, setInput] = useState("")
  const chatEndRef = useRef<HTMLDivElement | null>(null)
  const inputRef = useRef<HTMLInputElement | null>(null)

  const bloqueado = cargando || Boolean(reintentarEn)
  const redactado = chat?.warnings?.includes("PERSONAL_DATA_REDACTED")

  useEffect(() => {
    if (!abierto) return
    chatEndRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" })
  }, [mensajes.length, cargando, abierto])

  // Restaura el foco al input cuando termina de cargar / desbloquearse
  useEffect(() => {
    if (!abierto || bloqueado) return
    inputRef.current?.focus({ preventScroll: true })
  }, [abierto, bloqueado])

  async function enviar(texto: string) {
    const limpia = texto.trim()
    if (!limpia || bloqueado) return
    setInput("")
    requestAnimationFrame(() => {
      inputRef.current?.focus({ preventScroll: true })
    })
    const mensaje = etapa ? `Sobre el paso "${etapa}": ${limpia}` : limpia
    await enviarMensaje(mensaje.slice(0, 1000))
  }

  return (
    <div className="fixed inset-x-3 bottom-3 z-50 flex flex-col items-end sm:inset-x-auto sm:bottom-6 sm:right-6">
      {abierto && (
        <section
          style={{ background: "linear-gradient(90deg, #0C203B 0%, #1A3263 54%, #2C428E 100%)" }}
          className="mb-2.5 flex max-h-[calc(100dvh-5.25rem)] w-full flex-col overflow-hidden rounded-2xl text-white shadow-2xl ring-1 ring-white/15 sm:mb-3 sm:max-h-[min(44rem,calc(100dvh-6.5rem))] sm:w-[26rem] md:w-[29rem] lg:w-[32rem]"
          aria-label="Asistente TADiA"
        >
          {/* Cabecera fija */}
          <div className="flex shrink-0 items-center justify-between gap-3 border-b border-white/15 px-4 py-3 sm:px-6 sm:py-3.5">
            <div className="flex min-w-0 items-center gap-2.5 sm:gap-3">
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-white/15 bg-white/10 sm:h-9 sm:w-9">
                <svg aria-hidden="true" viewBox="0 0 24 24" className="h-4 w-4 text-[#7DD3FC]" fill="currentColor">
                  <path d="M12 2L14.4 9.6L22 12L14.4 14.4L12 22L9.6 14.4L2 12L9.6 9.6L12 2Z" />
                </svg>
              </div>
              <span className="truncate text-[11px] font-bold uppercase tracking-[0.12em] text-[#93C5FD]">
                {tituloHeader}
              </span>
            </div>

            <button
              type="button"
              onClick={() => setAbierto(false)}
              aria-label="Minimizar Asistente TADiA"
              className="flex h-8 w-8 shrink-0 cursor-pointer items-center justify-center rounded-lg border border-white/15 bg-white/10 text-slate-200 transition-colors hover:bg-white/20 hover:text-white"
            >
              <svg aria-hidden="true" viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                <path d="m18 15-6-6-6 6" />
              </svg>
            </button>
          </div>

          {/* Cuerpo desplazable */}
          <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 py-3.5 sm:px-6 sm:py-4">
            <div className="min-w-0">
              <h2 className="break-words text-base font-bold tracking-tight text-white sm:text-xl">
                {titulo}
              </h2>
              <p className="mt-1 break-words text-xs leading-relaxed text-slate-300 sm:text-[13px]">
                {subtitulo}
              </p>
            </div>

            <div className="mt-3.5 sm:mt-4">
              <p className="text-[10px] font-bold uppercase tracking-[0.12em] text-[#7DD3FC]">
                {etiquetaFaq}
              </p>
              <div className={`mt-2 grid grid-cols-1 gap-2 ${etapa ? "" : "md:grid-cols-2"}`}>
                {preguntasFrecuentes.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    disabled={bloqueado}
                    onClick={() => void enviar(item.pregunta)}
                    className="flex min-h-10 min-w-0 cursor-pointer items-center rounded-xl border border-white/20 bg-white/[0.07] px-3 py-2 text-left text-xs font-medium leading-snug text-white/95 transition-all hover:border-[#7DD3FC]/60 hover:bg-white/[0.13] disabled:cursor-not-allowed disabled:opacity-60 sm:min-h-11 sm:py-2.5"
                  >
                    <span className="break-words">{item.pregunta}</span>
                  </button>
                ))}
              </div>
            </div>

            {(mensajes.length > 0 || cargando) && (
              <div
                aria-live="polite"
                className="mt-3.5 space-y-3 rounded-xl border border-white/15 bg-[#081529]/55 p-3 sm:mt-4 sm:p-3.5"
              >
                {mensajes.map((msg) => (
                  <div key={msg.id} className={`flex min-w-0 flex-col ${msg.rol === "persona" ? "items-end" : "items-start"}`}>
                    <span className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                      {msg.rol === "persona" ? "Vos" : "Asistente TADiA"}
                    </span>
                    <div
                      className={`max-w-[92%] break-words rounded-xl px-3 py-2 sm:max-w-[90%] sm:px-3.5 sm:py-2.5 ${
                        msg.rol === "persona"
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
                            <p key={a.code} className="mb-2 rounded-md bg-amber-50 p-2 text-xs text-amber-900">
                              {a.text}
                            </p>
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
                    className="cursor-pointer rounded-lg border border-white/30 bg-white/10 px-3 py-1.5 text-xs font-medium text-white hover:bg-white/20"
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
          </div>

          {/* Pie fijo con input y aviso */}
          <div className="shrink-0 border-t border-white/10 bg-[#0C203B]/40 px-4 py-3 sm:px-6 sm:py-3.5">
            <form
              onSubmit={(e) => {
                e.preventDefault()
                void enviar(input)
              }}
            >
              <div className="flex items-center gap-2 rounded-2xl bg-white p-1 pl-3 shadow-sm sm:p-1.5 sm:pl-3.5">
                <input
                  ref={inputRef}
                  type="text"
                  value={input}
                  maxLength={900}
                  onChange={(e) => setInput(e.target.value)}
                  placeholder={reintentarEn ? `Esperá ${reintentarEn} s para volver a preguntar` : placeholder}
                  disabled={cargando}
                  aria-label="Pregunta para el asistente"
                  className="min-w-0 flex-1 bg-transparent text-base text-slate-800 placeholder:text-slate-400 focus:outline-none disabled:opacity-60 sm:text-sm"
                />
                <button
                  type="submit"
                  disabled={bloqueado || !input.trim()}
                  aria-label="Enviar pregunta"
                  style={{ background: "linear-gradient(135deg, #136F8A 0%, #2B4C9B 100%)" }}
                  className="flex h-9 w-9 shrink-0 cursor-pointer items-center justify-center rounded-xl text-white transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50 sm:h-10 sm:w-10"
                >
                  <svg aria-hidden="true" viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M5 12h14" />
                    <path d="m12 5 7 7-7 7" />
                  </svg>
                </button>
              </div>
            </form>

            <p className="mt-2 text-[10px] leading-snug text-slate-300 sm:mt-2.5 sm:text-[11px]">
              Respuestas orientativas generadas con IA a partir de fuentes oficiales. No reemplazan la normativa ni la evaluación de la AGC.
            </p>
          </div>
        </section>
      )}

      {/* Botón flotante */}
      <button
        type="button"
        onClick={() => setAbierto((prev) => !prev)}
        aria-expanded={abierto}
        style={{ background: "linear-gradient(90deg, #0C203B 0%, #1A3263 54%, #2C428E 100%)" }}
        className="inline-flex max-w-full cursor-pointer items-center gap-2 rounded-full border border-white/20 px-3.5 py-2.5 text-white shadow-xl transition-transform hover:scale-[1.02] active:scale-[0.99] sm:gap-2.5 sm:px-4 sm:py-3"
      >
        <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-white/10 sm:h-7 sm:w-7">
          <svg aria-hidden="true" viewBox="0 0 24 24" className="h-3.5 w-3.5 text-[#7DD3FC] sm:h-4 sm:w-4" fill="currentColor">
            <path d="M12 2L14.4 9.6L22 12L14.4 14.4L12 22L9.6 14.4L2 12L9.6 9.6L12 2Z" />
          </svg>
        </span>
        <span className="truncate text-[11px] font-bold tracking-[0.08em] text-white sm:text-xs">
          {tituloHeader}
        </span>
        {mensajes.length > 0 && (
          <span className="shrink-0 rounded-full bg-[#7DD3FC]/20 px-2 py-0.5 text-[11px] font-semibold text-[#7DD3FC]">
            {mensajes.length}
          </span>
        )}
      </button>
    </div>
  )
}