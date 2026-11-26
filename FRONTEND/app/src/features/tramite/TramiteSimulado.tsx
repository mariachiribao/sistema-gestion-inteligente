"use client"

import Link from "next/link"
import { useState } from "react"
import { useConsulta } from "../consulta/use-consulta"
import { AsistenteTadia } from "../chat/AsistenteTadia"
import { PasoPanel } from "./components/PasoPanel"
import { ESTADO_PASO } from "./components/Semaforo"
import { useExpediente } from "./use-expediente"

const ESTADO_EXP: Record<string, string> = {
  A_in_progress: "Etapa A: antes del trámite",
  B_in_progress: "Etapa B: trámite exprés",
  ready_to_submit: "Listo para presentar",
  C_in_progress: "Presentado (simulación) · Etapa C",
  completed: "Recorrido completo",
  derived: "Corresponde otra vía de trámite",
}

/** Tramitación asistida: simulación del trámite exprés (TAD N° 2228) sobre el mismo caso del chat. */
export function TramiteSimulado() {
  const { conversationId, caso, chat, refrescarCaso } = useConsulta()
  const base = useExpediente(conversationId)
  // Superficie y datos del local son del mismo caso que el panel: después de cambiarlos se relee el caso.
  const exp = {
    ...base,
    actualizar: async (cambios: Parameters<typeof base.actualizar>[0]) => {
      const ok = await base.actualizar(cambios)
      if (ok && (cambios.surface_m2 !== undefined || cambios.premises)) await refrescarCaso()
      return ok
    },
  }
  const [aceptoAviso, setAceptoAviso] = useState(false)
  const [pasoId, setPasoId] = useState<string | null>(null)
  const e = exp.expediente

  const casoListo = Boolean(caso?.location?.smp && caso?.activity?.code && chat?.state !== "collecting")

  if (!conversationId || !casoListo) {
    return (
      <Contenedor>
        <div className="rounded-2xl border border-slate-200 bg-white p-6">
          <h1 className="text-2xl font-bold text-slate-900">Simulación del trámite</h1>
          <p className="mt-2 text-sm text-slate-600">Primero hacé la consulta: rubro y dirección del local. Después podés ensayar el trámite.</p>
          <Link href="/" className="mt-4 inline-block rounded-lg bg-[#2F4894] px-4 py-2 text-sm font-semibold text-white">Ir a la consulta</Link>
        </div>
      </Contenedor>
    )
  }

  if (!e) {
    return (
      <Contenedor>
        <AvisoSimulacion />
        <div className="rounded-2xl border border-slate-200 bg-white p-6">
          <h1 className="text-2xl font-bold text-slate-900">Ensayá el trámite exprés antes de hacerlo en TAD</h1>
          <ul className="mt-3 list-disc pl-5 text-sm text-slate-700">
            <li>Es una simulación: no se presenta nada ante el Gobierno de la Ciudad.</li>
            <li><strong>No subas documentos reales.</strong> Descargá y usá el kit de muestra (tiene errores a propósito).</li>
            <li>La IA lee los documentos y verifica legibilidad y consistencia, no autenticidad. Las decisiones las toman reglas con fuente.</li>
            <li>El expediente se borra a las 72 h sin actividad, o cuando lo cerrás.</li>
          </ul>
          <label className="mt-4 flex items-start gap-2 text-sm text-slate-800">
            <input type="checkbox" className="mt-1" checked={aceptoAviso} onChange={(ev) => setAceptoAviso(ev.target.checked)} />
            Entiendo que es una simulación sin validez oficial y que no tengo que subir documentos reales.
          </label>
          <button type="button" disabled={!aceptoAviso || exp.cargando} onClick={() => void exp.iniciar()}
            className="mt-4 rounded-lg bg-[#0D2B45] px-4 py-2 text-sm font-semibold text-white disabled:opacity-50 cursor-pointer">
            {exp.cargando ? "Iniciando…" : "Iniciar simulación"}
          </button>
          {exp.error && <p role="alert" className="mt-3 text-sm text-red-700">{exp.error.message}</p>}
        </div>
      </Contenedor>
    )
  }

  const pasoActual = e.flow.steps.find((s) => s.id === pasoId) ??
    e.flow.steps.find((s) => ["pending", "block", "to_confirm"].includes(e.review.steps[s.id]?.status) && s.mode !== "informative") ??
    e.flow.steps[0]

  return (
    <Contenedor>
      <AvisoSimulacion texto={e.notices.simulation} />
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="text-[11px] font-bold uppercase tracking-[0.12em] text-[#3B5BDB]">{ESTADO_EXP[e.state] ?? e.state}</p>
          <h1 className="text-xl font-bold text-slate-900 sm:text-2xl">{e.flow.title}</h1>
          <p className="text-xs text-slate-600">
            {e.case.location?.address_normalized} · Costo oficial: {e.cost.label} ({e.cost.source.code})
          </p>
        </div>
        <div className="flex gap-2">
          <Link href="/" className="rounded-lg bg-[#EDF2F8] px-3 py-2 text-xs font-medium text-[#2A3F54]">← Volver al caso</Link>
          <button type="button" onClick={() => { if (window.confirm("¿Cerrar el expediente y borrar sus datos?")) void exp.cerrar() }}
            className="rounded-lg px-3 py-2 text-xs font-medium text-red-700 hover:bg-red-50 cursor-pointer">Cerrar expediente</button>
        </div>
      </div>

      {e.derivation && (
        <div role="alert" className="rounded-2xl border border-red-200 bg-red-50 p-4">
          <p className="text-sm font-bold text-red-900">{e.derivation.title}</p>
          <p className="mt-1 text-sm text-red-900">{e.derivation.text}</p>
          <a href={e.derivation.url} target="_blank" rel="noreferrer" className="mt-2 inline-block text-sm font-semibold underline">Ver el trámite oficial</a>
          <span className="ml-2 text-[11px] text-red-800">Fuente: {e.derivation.source.code} {e.derivation.source.ref}</span>
        </div>
      )}
      {exp.error && (
        <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-800">
          {exp.error.message}
          <button type="button" onClick={exp.limpiarError} className="ml-2 underline cursor-pointer">Cerrar</button>
        </p>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <nav aria-label="Pasos del trámite" className="no-print lg:col-span-3">
          {e.flow.stages.map((etapa) => (
            <div key={etapa.id} className="mb-4">
              <p className="mb-1 text-[11px] font-bold uppercase tracking-[0.1em] text-slate-500">{etapa.id}. {etapa.title}</p>
              <ol className="flex flex-col gap-1">
                {e.flow.steps.filter((s) => s.stage === etapa.id).map((s) => {
                  const st = ESTADO_PASO[e.review.steps[s.id]?.status ?? "pending"]
                  const activo = s.id === pasoActual.id
                  return (
                    <li key={s.id}>
                      <button type="button" onClick={() => setPasoId(s.id)} aria-current={activo ? "step" : undefined}
                        className={`flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-left text-xs cursor-pointer ${activo ? "bg-[#EEF2FF] font-semibold text-[#1E2A78]" : "text-slate-700 hover:bg-slate-100"}`}>
                        <span>{s.id} · {s.title}</span>
                        <span className={`shrink-0 rounded-full px-1.5 py-0.5 text-[10px] ${st.clase}`}>{st.texto}</span>
                      </button>
                    </li>
                  )
                })}
              </ol>
            </div>
          ))}
        </nav>

        <section className="min-w-0 rounded-2xl border border-slate-200/80 bg-[#FAFBFD] p-4 sm:p-6 lg:col-span-6">
          <PasoPanel exp={e} paso={pasoActual} acc={exp} />
        </section>

        <aside className="no-print flex flex-col gap-4 lg:col-span-3">
          <KitMuestra exp={e} />
          <AsistenteTadia
            etapa={pasoActual.title}
            titulo="¿Dudas en este paso?"
            subtitulo="El asistente sabe en qué etapa estás y qué observaciones tenés, sin ver tus documentos."
            preguntasFrecuentes={[
              { id: "explica", pregunta: `¿Qué tengo que hacer en "${pasoActual.title}"?` },
              { id: "obs", pregunta: "¿Cómo resuelvo lo que bloquea en la pre-revisión?" },
            ]}
          />
        </aside>
      </div>
    </Contenedor>
  )
}

function Contenedor({ children }: { children: React.ReactNode }) {
  return <main className="mx-auto flex w-full max-w-7xl flex-col gap-5 px-4 py-6 sm:px-6">{children}</main>
}

function AvisoSimulacion({ texto }: { texto?: string }) {
  return (
    <p role="note" className="sticky top-0 z-20 rounded-xl border-2 border-red-300 bg-red-50 px-4 py-2 text-center text-xs font-bold uppercase tracking-wide text-red-800">
      {texto ?? "SIMULACIÓN — sin validez oficial. El trámite real se hace en TAD con miBA nivel 3."}
    </p>
  )
}

function KitMuestra({ exp }: { exp: NonNullable<ReturnType<typeof useExpediente>["expediente"]> }) {
  return (
    <section className="rounded-2xl border border-amber-200 bg-amber-50 p-4">
      <p className="text-[11px] font-bold uppercase tracking-[0.1em] text-amber-900">Kit de documentos de muestra</p>
      <p className="mt-1 text-xs text-amber-900">{exp.notices.documents}</p>
      <ul className="mt-2 flex flex-col gap-1.5">
        {exp.kit.items.map((i) => (
          <li key={i.id} className="text-xs">
            <a href={`/kit/${i.file}`} download className="font-semibold text-[#2F4894] underline">{i.file}</a>
            <span className="block text-amber-900">{i.description}{i.has_intentional_error ? " (con error a propósito)" : ""}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}
