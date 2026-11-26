"use client"

import { useConsulta } from "../../consulta/use-consulta"
import { TAD_EXPRES_URL } from "../../caso/oficial"

/**
 * Fuentes oficiales del caso: las versiones que usó el flujo determinista (`case.sources`),
 * con su publicación y versión. No se pregunta a la IA por las fuentes.
 */
export function FuentesOficiales() {
  const { caso } = useConsulta()
  const fuentes = caso?.sources ?? []
  const esExpres = caso?.procedure_type_mapping?.procedure_type_code === "DDRR_E"

  return (
    <section className="w-full max-w-full min-w-0 rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm sm:p-6">
      <p className="text-[10px] font-bold uppercase tracking-[0.12em] text-slate-500">FUENTES OFICIALES</p>

      {esExpres && (
        <a
          href={TAD_EXPRES_URL}
          target="_blank"
          rel="noopener noreferrer"
          className="mt-3 flex flex-col rounded-xl border border-[#5A9BE6] bg-[#F4F8FE] p-3.5 hover:bg-[#EAF2FD]"
        >
          <span className="text-[10px] font-bold uppercase tracking-[0.08em] text-[#1D5FD6]">TRÁMITE REAL</span>
          <span className="mt-1 text-sm font-bold text-slate-900">Habilitación de actividad económica exprés (TAD N° 2228)</span>
          <span className="mt-0.5 text-xs text-slate-600">Se inicia en Trámites a Distancia con miBA nivel 3.</span>
        </a>
      )}

      {fuentes.length === 0 ? (
        <p className="mt-3 text-xs text-slate-500">Las fuentes aparecen cuando el caso está evaluado.</p>
      ) : (
        <ul className="mt-3 flex flex-col gap-2">
          {fuentes.map((f) => (
            <li key={f.source_version_id} className="rounded-xl border border-[#DCE6F2] bg-white p-3">
              <p className="text-sm font-semibold text-slate-900">
                {f.url ? (
                  <a href={f.url} target="_blank" rel="noopener noreferrer" className="underline-offset-2 hover:underline">
                    {f.name}
                  </a>
                ) : (
                  f.name
                )}
              </p>
              <p className="mt-0.5 text-[11px] text-slate-500">
                {[f.publisher, f.version ? `versión ${f.version}` : null, f.published_at ? `publicada ${f.published_at}` : null]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
