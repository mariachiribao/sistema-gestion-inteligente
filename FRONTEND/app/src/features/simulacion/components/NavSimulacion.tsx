"use client"

import React, { useEffect, useRef } from "react"
import { useSimulacion } from "../use-simulacion"
import type { PasoSimulacion } from "../simulacion-types"

interface PasoMeta {
  id: PasoSimulacion
  numero: string
  etiqueta: string
}

const PASOS: PasoMeta[] = [
  { id: "tramite", numero: "01", etiqueta: "Trámite" },
  { id: "solicitante", numero: "02", etiqueta: "Solicitante" },
  { id: "ubicacion", numero: "03", etiqueta: "Ubicación" },
  { id: "actividad", numero: "04", etiqueta: "Actividad" },
  { id: "documento", numero: "05", etiqueta: "Documentos" },
  { id: "resumen", numero: "06", etiqueta: "Resumen" },
]

interface NavSimulacionProps {
  /** Si es true, permite saltar a cualquier paso; si es false, bloquea pasos posteriores al actual */
  permitirSaltoLibre?: boolean
  className?: string
}

export function NavSimulacion({
  permitirSaltoLibre = true,
  className = "",
}: NavSimulacionProps) {
  const { pasoActual, setPasoActual, documentos } = useSimulacion()
  const itemRefs = useRef<Record<string, HTMLLIElement | null>>({})
  const indiceActual = PASOS.findIndex((p) => p.id === pasoActual)

  useEffect(() => {
    const activoEl = itemRefs.current[pasoActual]
    activoEl?.scrollIntoView({
      behavior: "smooth",
      inline: "center",
      block: "nearest",
    })
  }, [pasoActual])

  return (
    <nav
      aria-label="Pasos de la simulación"
      className={`w-full overflow-x-auto scroll-smooth snap-x snap-mandatory rounded-2xl border border-slate-200/80 bg-white p-1.5 shadow-sm [scrollbar-width:none] [&::-webkit-scrollbar]:hidden sm:p-2 ${className}`}
    >
      <ol className="flex min-w-max items-center justify-between gap-1.5 sm:min-w-0 sm:gap-2">
        {PASOS.map((paso, idx) => {
          const esActivo = paso.id === pasoActual
          const esCompletado = indiceActual > idx
          const deshabilitado = !permitirSaltoLibre && idx > indiceActual
          const cantidadDocs = paso.id === "documento" ? (documentos?.length ?? 0) : 0

          return (
            <li
              key={paso.id}
              ref={(el) => {
                itemRefs.current[paso.id] = el
              }}
              className="shrink-0 snap-center sm:flex-1 sm:shrink"
            >
              <button
                type="button"
                disabled={deshabilitado}
                onClick={() => setPasoActual(paso.id)}
                aria-current={esActivo ? "step" : undefined}
                className={`group flex min-h-10 w-full items-center justify-center gap-1.5 whitespace-nowrap rounded-xl px-3 py-2 text-xs font-semibold transition-all sm:min-h-0 sm:gap-2 sm:px-3 sm:py-2.5 sm:text-sm ${
                  esActivo
                    ? "bg-[#0D2B45] text-white shadow-xs"
                    : esCompletado
                      ? "bg-[#F0F5FC] text-[#035C80] hover:bg-[#E3EEF9] cursor-pointer"
                      : deshabilitado
                        ? "cursor-not-allowed bg-slate-50 text-slate-400"
                        : "cursor-pointer bg-transparent text-slate-600 hover:bg-slate-50 hover:text-[#0F172A]"
                }`}
              >
                <span
                  className={`inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[11px] font-bold ${
                    esActivo
                      ? "bg-white/15 text-white"
                      : esCompletado
                        ? "bg-[#035C80]/15 text-[#035C80]"
                        : "bg-slate-200/70 text-slate-600"
                  }`}
                >
                  {esCompletado && !esActivo ? "✓" : paso.numero}
                </span>
                <span>{paso.etiqueta}</span>
                {cantidadDocs > 0 && (
                  <span
                    className={`inline-flex h-4 min-w-4 items-center justify-center rounded-full px-1 text-[10px] font-bold ${
                      esActivo
                        ? "bg-white text-[#0D2B45]"
                        : "bg-[#035C80]/15 text-[#035C80]"
                    }`}
                  >
                    {cantidadDocs}
                  </span>
                )}
              </button>
            </li>
          )
        })}
      </ol>
    </nav>
  )
}