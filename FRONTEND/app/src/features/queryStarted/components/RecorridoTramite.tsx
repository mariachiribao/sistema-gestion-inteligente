"use client"

import Link from "next/link"
import { useEffect, useState } from "react"
import { useConsulta } from "../../consulta/use-consulta"
import { resumenVia } from "../../caso/contract"
import { obtenerFlujo } from "../../tramite/actions"
import type { Flujo } from "../../tramite/types"

// Etapa de cada paso de la guía del corpus (§1.2): 1–5 antes, 6–12 trámite exprés, 13–18 después.
// Un paso del simulador que reutiliza un paso de otra etapa (A4 usa el paso 10) no se repite acá.
function etapaDeLaGuia(n: number): string {
  return n <= 5 ? "A" : n <= 12 ? "B" : "C"
}

/**
 * "01 El recorrido de la vía Exprés": los 18 pasos de la guía del corpus (§1) con su fuente, servidos
 * por el backend (flujo versionado). El costo sale del mismo flujo (F-05). Si la vía no aplica al
 * caso, se dice y se deriva; nunca se presenta como garantía.
 */
export function RecorridoTramite() {
  const { caso } = useConsulta()
  const [flujo, setFlujo] = useState<Flujo | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [abierto, setAbierto] = useState<string | null>(null)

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
    <section className="w-full rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm sm:p-7" aria-labelledby="titulo-recorrido">
      <p className="text-[11px] font-bold uppercase tracking-[0.12em] text-[#3B5BDB]">01</p>
      <h2 id="titulo-recorrido" className="mt-1 text-xl font-bold text-[#0F172A] sm:text-2xl">El recorrido de la vía Exprés</h2>

      {!esExpres && caso?.activity?.code && (
        <p className="mt-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
          Este recorrido es el de la vía exprés para 1.5.3 (para llevar). Para tu caso ({caso.activity.code}) corresponde{" "}
          {caso.procedure_type_mapping?.procedure_type_label ?? "otra vía"}: consultá la guía oficial.
        </p>
      )}
      {esExpres && via.tone === "block" && (
        <p className="mt-2 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-900">{via.detalle}</p>
      )}

      {error && <p className="mt-3 text-sm text-slate-600">No pudimos cargar el recorrido: {error}</p>}
      {!flujo && !error && <p className="mt-3 text-sm text-slate-500">Cargando el recorrido…</p>}

      {flujo && (
        <>
          <div className="mt-4 flex flex-col gap-5">
            {flujo.stages.map((etapa) => (
              <div key={etapa.id}>
                <h3 className="text-xs font-bold uppercase tracking-[0.08em] text-[#526071]">{etapa.id}. {etapa.title}</h3>
                <ol className="mt-2 flex flex-col gap-2">
                  {flujo.steps.filter((s) => s.stage === etapa.id && s.corpus_steps.some((n) => etapaDeLaGuia(n) === s.stage)).map((s) => (
                    <li key={s.id} className="rounded-xl border border-slate-200">
                      <button
                        type="button"
                        aria-expanded={abierto === s.id}
                        onClick={() => setAbierto(abierto === s.id ? null : s.id)}
                        className="flex w-full items-center justify-between gap-3 px-3.5 py-3 text-left cursor-pointer"
                      >
                        <span className="text-sm font-semibold text-slate-900">
                          <span className="mr-2 font-mono text-xs text-slate-500">{s.corpus_steps.map((n) => String(n).padStart(2, "0")).join("–")}</span>
                          {s.title}
                        </span>
                        <span aria-hidden className="text-slate-400">{abierto === s.id ? "−" : "+"}</span>
                      </button>
                      {abierto === s.id && (
                        <div className="border-t border-slate-100 px-3.5 py-3">
                          <p className="text-sm text-slate-700">{s.description}</p>
                          <p className="mt-1.5 text-[11px] text-slate-500">
                            Fuentes: {s.sources.map((f) => `${f.code} (${f.ref})`).join("; ")}
                          </p>
                          {s.url && <a className="mt-1 inline-block text-xs font-semibold text-[#2F4894] underline" href={s.url} target="_blank" rel="noreferrer">Sitio oficial</a>}
                        </div>
                      )}
                    </li>
                  ))}
                </ol>
              </div>
            ))}
          </div>

          <div className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3.5">
              <p className="text-[10px] font-bold uppercase tracking-[0.08em] text-emerald-800">Costo oficial</p>
              <p className="mt-1 text-lg font-bold text-emerald-900">{flujo.cost.label}</p>
              <p className="text-xs text-emerald-900">{flujo.cost.basis} Fuente: {flujo.cost.source.code} ({flujo.sources[flujo.cost.source.code]?.title}).</p>
            </div>
            <div className="rounded-xl border border-[#C7D2FE] bg-[#EEF2FF] p-3.5">
              <p className="text-[10px] font-bold uppercase tracking-[0.08em] text-[#3B5BDB]">Tramitación asistida</p>
              <p className="mt-1 text-sm text-slate-800">Ensayá el trámite con documentos de muestra: la IA los lee y las reglas te dicen qué corregir antes de ir a TAD.</p>
              {esExpres ? (
                <Link href="/tramite" className="mt-2 inline-block rounded-lg bg-[#2F4894] px-3 py-2 text-xs font-semibold text-white">
                  Simular el trámite
                </Link>
              ) : (
                <p className="mt-2 text-xs text-slate-600">La simulación cubre solo la vía exprés del rubro 1.5.3.</p>
              )}
            </div>
          </div>
          <p className="mt-3 text-[11px] text-slate-500">
            Guía del equipo basada en fuentes oficiales; no es texto normativo. El trámite real se inicia en{" "}
            <a href={flujo.real_procedure_url} target="_blank" rel="noreferrer" className="underline">TAD (N° {flujo.tad_tramite})</a>.
          </p>
        </>
      )}
    </section>
  )
}
