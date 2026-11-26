"use client"

import React from "react"
import { useTarjetasConsulta } from "../use-tarjetas-consulta"

export interface SeccionConsultaItem {
  id: string
  etiqueta: string
}

export const SECCIONES_CONSULTA: SeccionConsultaItem[] = [
  { id: "sec-resultados", etiqueta: "Resultados" },
  { id: "sec-recorrido", etiqueta: "Recorrido" },
  { id: "sec-fuentes", etiqueta: "Fuentes oficiales" },
  { id: "sec-requisitos", etiqueta: "Requisitos" },
  { id: "sec-ubicacion", etiqueta: "Ubicación" },
]

interface NavSeccionesConsultaProps {
  secciones?: SeccionConsultaItem[]
  className?: string
}

export function NavSeccionesConsulta({
  secciones = SECCIONES_CONSULTA,
  className = "",
}: NavSeccionesConsultaProps) {
  const { tarjetaExpandida, abrirYEnfocarTarjeta } = useTarjetasConsulta()

  return (
    <div className="fixed top-4 left-1/2 z-40 w-[calc(100%-2rem)] max-w-fit -translate-x-1/2">
      <nav
        aria-label="Navegación de secciones de la consulta"
        className={`max-w-full overflow-x-auto rounded-full border border-slate-200/90 bg-white/95 p-1.5 shadow-lg backdrop-blur-md ${className}`}
      >
        <ul className="flex min-w-max items-center gap-1">
          {secciones.map((sec) => {
            const activa = tarjetaExpandida === sec.id
            return (
              <li key={sec.id}>
                <button
                  type="button"
                  onClick={() => abrirYEnfocarTarjeta(sec.id)}
                  aria-current={activa ? "true" : undefined}
                  aria-expanded={activa}
                  className={`cursor-pointer rounded-full px-3.5 py-1.5 text-xs font-semibold transition-all sm:text-sm ${
                    activa
                      ? "bg-[#0D2B45] text-white shadow-xs"
                      : "text-slate-600 hover:bg-slate-100 hover:text-[#0F172A]"
                  }`}
                >
                  {sec.etiqueta}
                </button>
              </li>
            )
          })}
        </ul>
      </nav>
    </div>
  )
}