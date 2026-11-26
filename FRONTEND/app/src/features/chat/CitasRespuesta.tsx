"use client"

import { useState } from "react"
import type { Citation } from "../caso/contract"

/**
 * Texto de la IA con las marcas [n] / [caso] enlazadas a sus citas (COMUNICADO §3.5).
 * Cada cita se puede desplegar para ver el fragmento exacto que la respalda.
 */
export function CitasRespuesta({ texto, citas }: { texto: string; citas: Citation[] }) {
  const [abierta, setAbierta] = useState<string | null>(null)
  const porMarca = new Map(citas.map((c) => [String(c.n), c]))
  const partes = texto.split(/(\[(?:\d+|caso)\])/g)
  const citaAbierta = abierta ? porMarca.get(abierta) : null

  return (
    <div className="text-xs sm:text-sm leading-relaxed text-[#102A3A]">
      <p className="whitespace-pre-line">
        {partes.map((parte, i) => {
          const marca = parte.match(/^\[(\d+|caso)\]$/)?.[1]
          if (!marca) return <span key={i}>{parte}</span>
          const cita = porMarca.get(marca)
          if (!cita) return null // marca sin cita validada: no se muestra
          return (
            <button
              key={i}
              type="button"
              onClick={() => setAbierta(abierta === marca ? null : marca)}
              className="mx-0.5 inline-flex items-center rounded bg-[#2F4894]/10 px-1 text-[11px] font-semibold text-[#2F4894] hover:bg-[#2F4894]/20 cursor-pointer"
              aria-expanded={abierta === marca}
              title={cita.official ? `${cita.title}${cita.section ? ` · ${cita.section}` : ""}` : cita.label ?? cita.title}
            >
              {marca === "caso" ? "caso" : marca}
            </button>
          )
        })}
      </p>

      {citaAbierta && (
        <div className="mt-2 rounded-lg border border-slate-200 bg-white p-2.5 text-[11px] sm:text-xs text-slate-700">
          {citaAbierta.n === "caso" ? (
            <p>Resultado de tu consulta territorial (flujo determinista: parcela, compatibilidad y vía de trámite).</p>
          ) : citaAbierta.official ? (
            <p className="font-semibold">
              {citaAbierta.url ? (
                <a href={citaAbierta.url} target="_blank" rel="noreferrer" className="underline">
                  {citaAbierta.title}
                </a>
              ) : (
                citaAbierta.title
              )}
              {citaAbierta.section ? ` · ${citaAbierta.section}` : ""}
            </p>
          ) : (
            <p className="font-semibold">
              {citaAbierta.label ?? "Guía del equipo"}{" "}
              {citaAbierta.official_sources?.map((s) =>
                s.url ? (
                  <a key={s.source_code} href={s.url} target="_blank" rel="noreferrer" className="ml-1 underline">
                    {s.source_code}
                  </a>
                ) : (
                  <span key={s.source_code} className="ml-1">{s.source_code}</span>
                )
              )}
            </p>
          )}
          {citaAbierta.fragment && <blockquote className="mt-1 border-l-2 border-slate-300 pl-2 italic">{citaAbierta.fragment}</blockquote>}
        </div>
      )}
    </div>
  )
}
