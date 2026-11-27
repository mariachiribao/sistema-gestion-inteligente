"use client"

import { useEffect, useState } from "react"
import { useConsulta } from "../../consulta/use-consulta"
import { TAD_EXPRES_URL } from "../../caso/oficial"
import { Boton } from "../../../components/Boton"
import { useTarjetasConsulta } from "../use-tarjetas-consulta"

const SECCION_ID = "sec-fuentes"

/**
- Fuentes oficiales del caso: las versiones que usó el flujo determinista (`case.sources`),
- con su publicación y versión. No se pregunta a la IA por las fuentes.
 */
export function FuentesOficiales() {
  const { caso } = useConsulta()
  const { tarjetaExpandida, alternarTarjeta } = useTarjetasConsulta()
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

  const fuentes = caso?.sources ?? []
  const esExpres = caso?.procedure_type_mapping?.procedure_type_code === "DDRR_E"

  return (
    <section
      id={SECCION_ID}
      className="right-4 bottom-4 z-40 w-[calc(100vw-2rem)] max-w-sm scroll-mt-24 rounded-2xl border border-slate-200/80 bg-white p-4 shadow-lg sm:right-6 sm:bottom-25 sm:w-96 sm:p-5"
    >
      {/* Cabecera siempre visible con botón de plegado */}
      <div className="flex items-center justify-between gap-3">
        <p className="type-label-field uppercase tracking-[0.12em] text-slate-500">FUENTES OFICIALES</p>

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

      {/* Contenido plegable */}
      {expandido && (
        <div className="max-h-[70vh] overflow-y-auto pr-1">
          {esExpres && (
            <a
              href={TAD_EXPRES_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="mt-3 flex flex-col rounded-xl border border-[#8EAFE2] bg-[#EEF5FF] p-3.5 hover:bg-[#EAF2FD]"
            >
              <span className="type-label-eyebrow uppercase tracking-[0.08em] text-[#2D65AD]">TRÁMITE REAL</span>
              <span className="mt-1 type-body-primary text-[#17384F] font-bold text-slate-900">Habilitación de actividad económica exprés (TAD N° 2228)</span>
              <span className="mt-0.5 type-body-caption text-[#5B758A] text-slate-600">Se inicia en Trámites a Distancia con miBA nivel 3.</span>
            </a>
          )}

          {fuentes.length === 0 ? (
            <p className="mt-3 type-body-caption text-slate-500">Las fuentes aparecen cuando el caso está evaluado.</p>
          ) : (
            <ul className="mt-3 flex flex-col gap-2">
              {fuentes.map((f) => (
                <li key={f.source_version_id} className="rounded-xl border border-[#DCE6F2] bg-white p-3">
                  <p className="type-body-primary font-semibold text-slate-900">
                    {f.url ? (
                      <a href={f.url} target="_blank" rel="noopener noreferrer" className="underline-offset-2 hover:underline">
                        {f.name}
                      </a>
                    ) : (
                      f.name
                    )}
                  </p>
                  <p className="mt-0.5 type-body-caption text-slate-500">
                    {[f.publisher, f.version ? `versión ${f.version}` : null, f.published_at ? `publicada ${f.published_at}` : null]
                      .filter(Boolean)
                      .join(" · ")}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  )
}