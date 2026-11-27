"use client"

import React from "react"
import { useSimulacion } from "../use-simulacion"
import type { TipoTramiteSimulacion } from "../simulacion-types"
import { Boton } from "../../../components/Boton"

interface SelectorTipoTramiteProps {
  onAnterior?: () => void | Promise<void>
  onSiguiente?: (tipo: TipoTramiteSimulacion) => void | Promise<void>
}

interface OpcionTramite {
  id: TipoTramiteSimulacion
  titulo: string
  descripcion: string
}

const OPCIONES_TRAMITE: OpcionTramite[] = [
  {
    id: "habilitacion_expres",
    titulo: "Habilitación exprés",
    descripcion:
      "Trámite simplificado por declaración jurada, para actividades permitidas en forma directa en la zona y de baja complejidad.",
  },
  {
    id: "licencia",
    titulo: "Licencia",
    descripcion:
      "Para actividades que necesitan evaluación técnica: con plano, profesional interviniente y certificado ambiental.",
  },
]

export function SelectorTipoTramite({
  onAnterior,
  onSiguiente,
}: SelectorTipoTramiteProps) {
  const {
    tipoTramite,
    setTipoTramite,
    tramiteSugerido,
    irPasoAnterior,
    irPasoSiguiente,
    guardando,
    setGuardando,
  } = useSimulacion()

  async function handleAnterior() {
    if (onAnterior) {
      await onAnterior()
      return
    }
    irPasoAnterior()
  }

  async function handleSiguiente() {
    try {
      setGuardando(true)
      if (onSiguiente) {
        await onSiguiente(tipoTramite)
      } else {
        irPasoSiguiente()
      }
    } finally {
      setGuardando(false)
    }
  }

  return (
    <section
      aria-labelledby="titulo-selector-tramite"
      className="relative w-full max-w-full min-w-0 overflow-hidden rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm sm:p-7"
    >
      <div
        aria-hidden="true"
        style={{
          background: "linear-gradient(90deg, #00D2D3 0%, #4F7DF3 50%, #9B6EF3 100%)",
        }}
        className="pointer-events-none absolute inset-x-0 top-0 h-[3px]"
      />
      <p className="type-label-eyebrow uppercase tracking-[0.12em] text-[#035C80]">
        PASO 1 · TRÁMITE
      </p>
      <h2
        id="titulo-selector-tramite"
        className="type-heading-card text-[#0F172A]"
      >
        ¿Qué trámite querés simular?
      </h2>

      <div
        role="radiogroup"
        aria-label="Tipo de trámite a simular"
        className="mt-5 grid grid-cols-1 gap-4 md:grid-cols-2"
      >
        {OPCIONES_TRAMITE.map((opcion) => {
          const seleccionada = tipoTramite === opcion.id
          const esSugerida = tramiteSugerido === opcion.id

          return (
            <button
              key={opcion.id}
              type="button"
              role="radio"
              aria-checked={seleccionada}
              onClick={() => setTipoTramite(opcion.id)}
              className={`group flex cursor-pointer flex-col items-start justify-between rounded-xl border p-4 text-left transition-all sm:p-5 ${seleccionada
                  ? "border-[#035C80] bg-[#EAF4FB]/60 ring-2 ring-[#035C80]/20"
                  : "border-slate-200 bg-slate-50/50 hover:border-[#B7CDE5] hover:bg-slate-50"
                }`}
            >
              <div className="w-full">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-base font-bold text-[#0F172A]">
                    {opcion.titulo}
                  </span>
                  <span
                    aria-hidden="true"
                    className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-full border transition-colors ${seleccionada
                        ? "border-[#035C80] bg-[#035C80]"
                        : "border-slate-300 bg-white group-hover:border-[#2868A7]"
                      }`}
                  >
                    {seleccionada && (
                      <span className="h-1.5 w-1.5 rounded-full bg-white" />
                    )}
                  </span>
                </div>

                <p className="mt-2 type-body-secondary text-slate-600">
                  {opcion.descripcion}
                </p>
              </div>

              {esSugerida && (
                <span className="mt-4 inline-flex items-center text-xs font-semibold text-[#035C80] underline decoration-[#035C80]/50 underline-offset-4">
                  Sugerido para tu consulta
                </span>
              )}
            </button>
          )
        })}
      </div>

      <p className="mt-4 type-body-caption text-slate-500">
        La sugerencia es orientativa: se basa en el resultado de la consulta, la superficie y si la parcela está en un distrito especial.
      </p>

      <footer className="mt-6 flex items-center justify-between gap-3 border-t border-slate-100 pt-5">
        <Boton
          type="button"
          onClick={() => void handleAnterior()}
          variante="secundario"
          disabled={guardando}
          className="inline-flex cursor-pointer items-center justify-center rounded-xl border border-[#B7CDE5] bg-white px-4 py-2.5 text-sm font-semibold text-[#1D3343] transition-colors hover:bg-[#EDF2F8] disabled:cursor-not-allowed disabled:opacity-50"
        >
          Anterior
        </Boton>

        <Boton
          type="button"
          onClick={() => void handleSiguiente()}
          disabled={guardando}
          className="inline-flex cursor-pointer items-center justify-center rounded-xl bg-[#0D2B45] px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-[#153D61] disabled:cursor-not-allowed disabled:opacity-60"
        >
          {guardando ? "Continuando..." : "Siguiente"}
        </Boton>
      </footer>
    </section>
  )
}