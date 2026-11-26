"use client"

import React from "react"
import { useTarjetasConsulta } from "../use-tarjetas-consulta"

interface TarjetaExpandibleProps {
  id: string
  titulo: string
  subtitulo?: string
  children: React.ReactNode
}

export function TarjetaExpandible({
  id,
  titulo,
  subtitulo,
  children,
}: TarjetaExpandibleProps) {
  const { tarjetaExpandida, alternarTarjeta } = useTarjetasConsulta()
  const expandida = tarjetaExpandida === id

  return (
    <div
      id={id}
      className="scroll-mt-24 overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-xs transition-all"
    >
      <button
        type="button"
        onClick={() => alternarTarjeta(id)}
        aria-expanded={expandida}
        className="flex w-full cursor-pointer items-center justify-between gap-4 px-5 py-4 text-left transition-colors hover:bg-slate-50"
      >
        <div>
          <h2 className="text-sm font-semibold text-[#0F172A] sm:text-base">{titulo}</h2>
          {subtitulo && (
            <p className="mt-0.5 text-xs text-slate-500">{subtitulo}</p>
          )}
        </div>

        <span
          aria-hidden="true"
          className={`inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-slate-200 text-xs font-bold text-slate-600 transition-transform duration-200 ${
            expandida ? "rotate-180 bg-[#0D2B45] text-white border-[#0D2B45]" : "bg-white"
          }`}
        >
          ▾
        </span>
      </button>

      {expandida && (
        <div className="border-t border-slate-100 px-5 py-4">
          {children}
        </div>
      )}
    </div>
  )
}