"use client"

import React, { useEffect, useState } from "react"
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

const GRADIENTE_ACTIVO = "linear-gradient(135deg, #136F8A 0%, #2B4C9B 100%)"

interface NavSeccionesConsultaProps {
  secciones?: SeccionConsultaItem[]
  className?: string
}

export function NavSeccionesConsulta({
  secciones = SECCIONES_CONSULTA,
  className = "",
}: NavSeccionesConsultaProps) {
  const { tarjetaExpandida, abrirYEnfocarTarjeta } = useTarjetasConsulta()
  const [abiertoMobile, setAbiertoMobile] = useState(false)
  const [seccionEnVista, setSeccionEnVista] = useState<string | null>(null)

  useEffect(() => {
    if (typeof window === "undefined") return

    const elementos = secciones
      .map((sec) => ({
        etiqueta: sec.etiqueta,
        el: document.getElementById(sec.id),
      }))
      .filter((item): item is { etiqueta: string; el: HTMLElement } =>
        Boolean(item.el)
      )

    if (elementos.length === 0) return

    const visibles = new Map<string, number>()

    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          const etiqueta = (entry.target as HTMLElement).dataset.navEtiqueta
          if (!etiqueta) continue

          if (entry.isIntersecting) {
            visibles.set(etiqueta, entry.boundingClientRect.top)
          } else {
            visibles.delete(etiqueta)
          }
        }

        if (visibles.size > 0) {
          // Toma la sección visible más cercana a la parte superior de lectura
          let mejorEtiqueta: string | null = null
          let mejorDistancia = Infinity

          for (const [etiqueta, top] of visibles.entries()) {
            const distancia = Math.abs(top - 96)
            if (distancia < mejorDistancia) {
              mejorDistancia = distancia
              mejorEtiqueta = etiqueta
            }
          }

          if (mejorEtiqueta) {
            setSeccionEnVista(mejorEtiqueta)
          }
        } else if (window.scrollY < 48) {
          setSeccionEnVista(null)
        }
      },
      {
        rootMargin: "-12% 0px -65% 0px",
        threshold: [0, 0.1, 0.25, 0.5],
      }
    )

    for (const { etiqueta, el } of elementos) {
      el.dataset.navEtiqueta = etiqueta
      observer.observe(el)
    }

    const alScrollearArriba = () => {
      if (window.scrollY < 48 && visibles.size === 0) {
        setSeccionEnVista(null)
      }
    }

    window.addEventListener("scroll", alScrollearArriba, { passive: true })

    return () => {
      observer.disconnect()
      window.removeEventListener("scroll", alScrollearArriba)
    }
  }, [secciones])

  const etiquetaSuperior = seccionEnVista ?? "Navegar a"

  return (
    <div className="fixed top-3 right-3 z-40 w-44 sm:top-1 sm:left-1/2 sm:right-auto sm:w-auto sm:-translate-x-1/2">
      {/* Mobile: botón compacto desplegable */}
      <div className="sm:hidden">
        <button
          type="button"
          onClick={() => setAbiertoMobile((prev) => !prev)}
          aria-expanded={abiertoMobile}
          className="flex w-full cursor-pointer items-center justify-between gap-2 rounded-lg border border-[#1A3263]/20 bg-white/95 px-4 py-2 text-xs font-semibold text-[#0C203B] shadow-md backdrop-blur-md transition-colors hover:border-[#136F8A]/50 hover:bg-white"
        >
          <span className="flex-1 truncate text-center">{etiquetaSuperior}</span>
          <svg
            className={`h-4 w-4 shrink-0 text-[#1A3263] transition-transform ${
              abiertoMobile ? "rotate-180" : ""
            }`}
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            strokeWidth={2}
          >
            <path strokeLinecap="round" strokeLinejoin="round" d="M19 9l-7 7-7-7" />
          </svg>
        </button>

        {abiertoMobile && (
          <ul className="mt-1.5 flex flex-col gap-1 rounded-2xl border border-[#1A3263]/20 bg-white/98 p-1.5 shadow-xl backdrop-blur-md">
            {secciones.map((sec) => {
              const activa = tarjetaExpandida === sec.id
              return (
                <li key={sec.id}>
                  <button
                    type="button"
                    style={activa ? { background: GRADIENTE_ACTIVO } : undefined}
                    onClick={() => {
                      setSeccionEnVista(sec.etiqueta)
                      abrirYEnfocarTarjeta(sec.id)
                      setAbiertoMobile(false)
                    }}
                    className={`w-full cursor-pointer rounded-xl px-3 py-2 text-left text-xs font-semibold transition-all ${
                      activa
                        ? "text-white shadow-xs"
                        : "text-[#1A3263] hover:bg-[#0C203B]/[0.06] hover:text-[#0C203B]"
                    }`}
                  >
                    {sec.etiqueta}
                  </button>
                </li>
              )
            })}
          </ul>
        )}
      </div>

      {/* Desktop (>= sm): píldora horizontal secundaria */}
      <nav
        aria-label="Navegación de secciones de la consulta"
        className={`hidden rounded-full border border-[#1A3263]/20 bg-white/95 p-1.5 shadow-lg backdrop-blur-md sm:block ${className}`}
      >
        <ul className="flex items-center gap-1">
          {secciones.map((sec) => {
            const activa = tarjetaExpandida === sec.id
            return (
              <li key={sec.id}>
                <button
                  type="button"
                  style={activa ? { background: GRADIENTE_ACTIVO } : undefined}
                  onClick={() => {
                    setSeccionEnVista(sec.etiqueta)
                    abrirYEnfocarTarjeta(sec.id)
                  }}
                  aria-current={activa ? "true" : undefined}
                  aria-expanded={activa}
                  className={`cursor-pointer whitespace-nowrap rounded-full px-3.5 py-1.5 text-sm font-semibold transition-all ${
                    activa
                      ? "text-white shadow-xs"
                      : "text-[#1A3263] hover:bg-[#0C203B]/[0.06] hover:text-[#0C203B]"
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