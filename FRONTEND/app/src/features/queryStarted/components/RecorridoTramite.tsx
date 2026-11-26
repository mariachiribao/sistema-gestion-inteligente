"use client"

import Link from "next/link"
import { useEffect, useState } from "react"
import { useConsulta } from "../../consulta/use-consulta"
import { resumenVia } from "../../caso/contract"
import { obtenerFlujo } from "../../tramite/actions"
import type { Flujo } from "../../tramite/types"
import { Boton } from "../../../components/Boton"
import { useTarjetasConsulta } from "../use-tarjetas-consulta"
import { SlideAcordeon } from "./SlideAcordeon"

const SECCION_ID = "sec-recorrido"

// Etapa de cada paso de la guía del corpus (§1.2): 1–5 antes, 6–12 trámite exprés, 13–18 después.
// Un paso del simulador que reutiliza un paso de otra etapa (A4 usa el paso 10) no se repite acá.
function etapaDeLaGuia(n: number): string {
  return n <= 5 ? "A" : n <= 12 ? "B" : "C"
}

/**
- "01 El recorrido de la vía Exprés": los 18 pasos de la guía del corpus (§1) con su fuente, servidos
- por el backend (flujo versionado). El costo sale del mismo flujo (F-05). Si la vía no aplica al
- caso, se dice y se deriva; nunca se presenta como garantía.
 */
export function RecorridoTramite() {
  const { caso } = useConsulta()
  const { tarjetaExpandida, seccionAnimada, direccionScroll, alternarTarjeta } =
    useTarjetasConsulta()
  const [flujo, setFlujo] = useState<Flujo | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [abierto, setAbierto] = useState<string | null>(null)
  const [expandido, setExpandido] = useState(false)

  useEffect(() => {
    if (tarjetaExpandida === null) return
    setExpandido(tarjetaExpandida === SECCION_ID)
  }, [tarjetaExpandida])

  const handleToggle = () => {
    setExpandido((prev) => {
      const siguiente = !prev
      if (siguiente) {
        alternarTarjeta(SECCION_ID)
      } else if (tarjetaExpandida === SECCION_ID) {
        alternarTarjeta(SECCION_ID)
      }
      return siguiente
    })
  }

  const claseAnimacion =
    seccionAnimada === SECCION_ID
      ? direccionScroll === "subir"
        ? "animate-slide-subida"
        : "animate-slide-bajada"
      : ""

  useEffect(() => {
    let activo = true
    void obtenerFlujo().then((res) => {
      if (!activo) return
      if (res.ok) setFlujo(res.data)
      else setError(res.error.message)
    })
    return () => {
      activo = false
    }
  }, [])

  const via = resumenVia(caso)
  const esExpres = caso?.procedure_type_mapping?.procedure_type_code === "DDRR_E" && caso?.activity?.code === flujo?.activity_code

  return (
    <section
      id={SECCION_ID}
      className={`w-full relative scroll-mt-24 rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm sm:p-7 ${claseAnimacion}`}
      aria-labelledby="titulo-recorrido"
    >
      <div
        aria-hidden="true"
        style={{
          background: "linear-gradient(90deg, #3D69DB 0%, #CBDCF8 100%)",
        }}
        className="pointer-events-none absolute inset-x-0 top-0 h-[3px]"
      />

      {/* Cabecera siempre visible con botón de plegado */}
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-3">
            <div
              className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl font-mono text-sm font-bold text-[#4F46E5]"
              style={{
                background: "linear-gradient(66.89deg, #A6CCFF 13.08%, #DCEBFF 106.54%)",
                border: "1px solid #7552C62E",
              }}
            >
              <p className="type-label-eyebrow uppercase tracking-[0.12em] text-[#035C80]">01</p>
            </div>
            <h2 id="titulo-recorrido" className="mt-1 type-heading-card text-[#0F172A]">
              El recorrido de la vía Exprés
            </h2>
          </div>
        </div>

        <Boton
          type="button"
          variante="secundario"
          tamanio="compacto"
          onClick={handleToggle}
          aria-expanded={expandido}
          className="shrink-0"
        >
          <svg
            className={`h-4 w-4 text-slate-500 transition-transform duration-200 ${expandido ? "rotate-180" : ""}`}
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            strokeWidth={2}
            aria-hidden="true"
          >
            <path strokeLinecap="round" strokeLinejoin="round" d="M19 9l-7 7-7-7" />
          </svg>
        </Boton>
      </div>

      {/* Contenido plegable con SlideAcordeon */}
      <SlideAcordeon abierto={expandido}>
        <div className="pt-1">
          {!esExpres && caso?.activity?.code && (
            <p className="mt-2 rounded-xl border border-amber-200 bg-amber-50 p-3 type-body-secondary text-amber-900">
              Este recorrido es el de la vía exprés para 1.5.3 (para llevar). Para tu caso ({caso.activity.code}) corresponde{" "}
              {caso.procedure_type_mapping?.procedure_type_label ?? "otra vía"}: consultá la guía oficial.
            </p>
          )}
          {esExpres && via.tone === "block" && (
            <p className="mt-2 rounded-xl border border-red-200 bg-red-50 p-3 type-body-secondary text-red-900">{via.detalle}</p>
          )}

          {error && <p className="mt-3 type-body-secondary text-slate-600">No pudimos cargar el recorrido: {error}</p>}
          {!flujo && !error && <p className="mt-3 type-body-secondary text-slate-500">Cargando el recorrido…</p>}

          {flujo && (
            <>
              <div className="mt-4 flex flex-col gap-5">
                {flujo.stages.map((etapa) => (
                  <div key={etapa.id}>
                    <h3 className="type-label-field uppercase tracking-[0.08em] text-[#526071]">{etapa.id}. {etapa.title}</h3>
                    <ol className="mt-2 flex flex-col gap-2">
                      {flujo.steps.filter((s) => s.stage === etapa.id && s.corpus_steps.some((n) => etapaDeLaGuia(n) === s.stage)).map((s) => {
                        const pasoAbierto = abierto === s.id
                        return (
                          <li key={s.id} className="rounded-xl border border-slate-200">
                            <button
                              type="button"
                              aria-expanded={pasoAbierto}
                              onClick={() => setAbierto(pasoAbierto ? null : s.id)}
                              className="flex w-full items-center justify-between gap-3 px-3.5 py-3 text-left cursor-pointer"
                            >
                              <span className="type-body-primary font-semibold text-slate-900">
                                <span className="mr-2 font-mono type-body-caption text-slate-500">{s.corpus_steps.map((n) => String(n).padStart(2, "0")).join("–")}</span>
                                {s.title}
                              </span>
                              <span aria-hidden className="text-slate-400">{pasoAbierto ? "−" : "+"}</span>
                            </button>
                            <SlideAcordeon abierto={pasoAbierto} duracionMs={220}>
                              <div className="border-t border-slate-100 px-3.5 py-3">
                                <p className="type-body-secondary text-slate-700">{s.description}</p>
                                <p className="mt-1.5 type-body-caption text-slate-500">
                                  Fuentes: {s.sources.map((f) => `${f.code} (${f.ref})`).join("; ")}
                                </p>
                                {s.url && <a className="mt-1 inline-block type-body-caption font-semibold text-[#2F4894] underline" href={s.url} target="_blank" rel="noreferrer">Sitio oficial</a>}
                              </div>
                            </SlideAcordeon>
                          </li>
                        )
                      })}
                    </ol>
                  </div>
                ))}
              </div>

              <div className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3.5">
                  <p className="type-label-field uppercase tracking-[0.08em] text-emerald-800">Costo oficial</p>
                  <p className="mt-1 type-heading-section text-emerald-900">{flujo.cost.label}</p>
                  <p className="type-body-caption text-emerald-900">{flujo.cost.basis} Fuente: {flujo.cost.source.code} ({flujo.sources[flujo.cost.source.code]?.title}).</p>
                </div>
                <div className="rounded-xl border border-[#C7D2FE] bg-[#EEF2FF] p-3.5">
                  <p className="type-label-field uppercase tracking-[0.08em] text-[#3B5BDB]">Tramitación asistida</p>
                  <p className="mt-1 type-body-secondary text-slate-800">Ensayá el trámite con documentos de muestra: la IA los lee y las reglas te dicen qué corregir antes de ir a TAD.</p>
                  {esExpres ? (
                    <Link href="/tramite" className="mt-2 inline-block">
                      <Boton type="button" variante="primario" tamanio="compacto">
                        Simular el trámite
                      </Boton>
                    </Link>
                  ) : (
                    <p className="mt-2 type-body-caption text-slate-600">
                      La simulación cubre solo la vía exprés del rubro 1.5.3.
                    </p>
                  )}
                </div>
              </div>
              <p className="mt-3 type-body-caption text-slate-500">
                Guía del equipo basada en fuentes oficiales; no es texto normativo. El trámite real se inicia en{" "}
                <a href={flujo.real_procedure_url} target="_blank" rel="noreferrer" className="underline">TAD (N° {flujo.tad_tramite})</a>.
              </p>
            </>
          )}
        </div>
      </SlideAcordeon>
    </section>
  )
}