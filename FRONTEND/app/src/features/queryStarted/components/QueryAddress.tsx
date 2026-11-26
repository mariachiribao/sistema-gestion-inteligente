"use client"

import React, { useEffect, useRef, useState } from "react"
import { Mapa } from "../../consulta/components/Mapa"
import { useConsulta } from "../../consulta/use-consulta"
import { TextoCambioTypewriter } from "../../../app/component/TextoCambioTypeWriter"
import { Boton } from "../../../components/Boton"
import { formatearDireccion } from "../../caso/contract"
import { useTarjetasConsulta } from "../use-tarjetas-consulta"
import { SlideAcordeon } from "./SlideAcordeon"

const SECCION_ID = "sec-ubicacion"

export function QueryAddress() {
  const { caso, conversationId } = useConsulta()
  const { tarjetaExpandida, seccionAnimada, direccionScroll, alternarTarjeta } =
    useTarjetasConsulta()
  const [expandido, setExpandido] = useState(false)
  const claveConsulta = conversationId ?? "address-default"
  const territorio = caso?.territory
  const urbanismo = territorio?.urbanism
  const indicadores = (urbanismo?.indicators ?? {}) as Record<string, unknown>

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

  const claseAnimacion =
    seccionAnimada === SECCION_ID
      ? direccionScroll === "subir"
        ? "animate-slide-subida"
        : "animate-slide-bajada"
      : ""

  const direccionLimpia = (caso?.location?.address_normalized ?? caso?.location?.address_input ?? "").trim()
  const direccion = direccionLimpia ? formatearDireccion(direccionLimpia) : "Sin dato"
  const barrio = territorio?.administrative?.barrio?.name
  const comuna = territorio?.administrative?.comuna?.name
  const nota = [barrio, comuna].filter(Boolean).join(" · ") || "Sin dato de barrio y comuna"

  const parcela = caso?.location?.smp ?? territorio?.parcel?.smp ?? "Sin dato"
  const mixturas = urbanismo?.mixturas ?? []
  const distritos = (urbanismo?.special_districts ?? []).map((d) => d.special_code ?? d.group_code).filter(Boolean)
  const zonificacion = mixturas.length
    ? `Mixtura ${mixturas.join(", ")}${distritos.length ? ` · Distritos especiales: ${distritos.join(", ")}` : ""}`
    : "Sin dato en el Código Urbanístico"

  const catalogadoRaw = indicadores["catalogado"]
  const catalogado =
    typeof catalogadoRaw === "number"
      ? catalogadoRaw > 0 ? "Figura como catalogado" : "No figura como catalogado"
      : "Sin dato"

  const actividad = caso?.activity?.code ? caso.activity.name ?? "" : ""
  const USO: Record<string, string> = {
    compatible: "Permitido (Cuadro de Usos 3.3)",
    conditional: "Permitido con condiciones",
    council_review: "Requiere evaluación del Consejo",
    not_compatible: "No permitido con los datos informados",
    insufficient_data: "Sin datos suficientes para evaluar",
  }
  const uso = caso?.compatibility?.status ? USO[caso.compatibility.status] ?? caso.compatibility.status : "Sin evaluar"

  const geometria = territorio?.parcel?.geometry_status
  const avisoTitulo = "AVISO TERRITORIAL"
  const avisoTexto = territorio?.parcel?.geometry
    ? "El contorno de la parcela es el oficial del catastro de CABA. Los datos urbanísticos son orientativos y no reemplazan el certificado de uso."
    : `Contorno de la parcela no disponible${geometria ? ` (${geometria})` : ""}: el mapa muestra solo el punto de la dirección.`
  const descripcion = "Datos oficiales de la parcela según el catastro y el Código Urbanístico. La falta de un dato no significa que la actividad esté prohibida."

  const itemsTerritoriales = [
    { label: "DIRECCIÓN", value: direccion },
    { label: "PARCELA CATASTRAL (SMP)", value: parcela },
    { label: "ZONIFICACIÓN Y ÁREAS", value: zonificacion },
    { label: "EDIFICIO CATALOGADO", value: catalogado },
    { label: actividad ? `USO DE ${actividad.toUpperCase()}` : "USO DEL RUBRO", value: uso },
  ]

  const [lado, setLado] = useState<number>(48)
  const textoRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    const el = textoRef.current
    if (!el) return

    const actualizar = () => {
      const alto = Math.round(el.getBoundingClientRect().height)
      if (alto > 0) setLado(alto)
    }

    actualizar()
    const observer = new ResizeObserver(actualizar)
    observer.observe(el)
    return () => observer.disconnect()
  }, [])

  return (
    <section
      id={SECCION_ID}
      className={`relative w-full max-w-full min-w-0 scroll-mt-24 overflow-hidden rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm sm:p-7 ${claseAnimacion}`}
    >
      <div
        aria-hidden="true"
        style={{
          background: "linear-gradient(90deg, #D7C3FF 0%, #E8D9FF 100%)",
        }}
        className="pointer-events-none absolute inset-x-0 top-0 h-[3px]"
      />

      <header className="flex items-center justify-between gap-3 sm:gap-3.5">
        <div className="min-w-0 flex-1">
          <div className="w-full items-center flex gap-3">
            <div
              className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl font-mono text-sm font-bold text-[#035C80]"
              style={{
                background: "linear-gradient(66.89deg, #D7C3FF 13.08%, #DCEBFF 106.54%)",
                border: "1px solid #7552C62E",
              }}
            >
              03
            </div>
            <div>
              <p className="type-label-eyebrow uppercase tracking-[0.12em] text-[#035C80]">
                MAPA
              </p>
              <h2 id="titulo-requisitos" className="type-heading-card text-[#0F172A]">
                Ubicación de la consulta
              </h2>
            </div>
          </div>
        </div>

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
      </header>

      <SlideAcordeon abierto={expandido}>
        <div className="mt-4 grid grid-cols-1 gap-5 sm:mt-5 sm:gap-6 lg:grid-cols-12 lg:items-stretch">
          <div className="min-h-[18rem] overflow-hidden rounded-2xl border border-[#DCE8F7] bg-[#E8F0FA] sm:min-h-[26rem] lg:col-span-7 lg:h-full">
            <Mapa height="h-full" compacta />
          </div>

          <div className="flex min-w-0 flex-col justify-between gap-5 sm:gap-6 lg:col-span-5">
            <div className="min-w-0">
              <p className="type-label-field uppercase tracking-[0.1em] text-slate-400">
                UBICACIÓN INDICADA
              </p>
              <h3 className="mt-1.5 break-words type-heading-section text-slate-900">
                <TextoCambioTypewriter
                  texto={direccion}
                  clave={`${claveConsulta}-dir`}
                />
              </h3>
              <p className="mt-1 break-words type-body-caption text-slate-500">
                <TextoCambioTypewriter
                  texto={nota}
                  clave={`${claveConsulta}-nota`}
                />
              </p>

              <div className="mt-3.5 rounded-xl border border-[#DCE8F7] bg-[#EAF4FB] p-3.5 sm:mt-4">
                <p className="type-label-field uppercase tracking-[0.08em] text-[#3269AE]">
                  <TextoCambioTypewriter
                    texto={avisoTitulo}
                    clave={`${claveConsulta}-aviso-tit`}
                  />
                </p>
                <p className="mt-1 break-words type-body-caption text-slate-600">
                  <TextoCambioTypewriter
                    texto={avisoTexto}
                    clave={`${claveConsulta}-aviso-txt`}
                    velocidadEscribirMs={10}
                    velocidadBorrarMs={5}
                  />
                </p>
              </div>
            </div>

            <div ref={textoRef} className="min-w-0">
              <p className="type-label-field uppercase tracking-[0.1em] text-slate-400">
                INFORMACIÓN TERRITORIAL
              </p>
              <h3 className="mt-1.5 type-heading-section text-slate-900">
                Datos del lugar y estado de verificación
              </h3>
              <p className="mt-1.5 break-words type-body-caption text-slate-500">
                <TextoCambioTypewriter
                  texto={descripcion}
                  clave={`${claveConsulta}-desc`}
                  velocidadEscribirMs={10}
                  velocidadBorrarMs={5}
                />
              </p>

              <dl className="mt-4 divide-y divide-slate-100 border-t border-slate-100">
                {itemsTerritoriales.map((item) => (
                  <div
                    key={item.label}
                    className="flex flex-col items-start gap-1 py-2.5 sm:flex-row sm:items-center sm:justify-between sm:gap-4"
                  >
                    <dt className="break-words type-label-field uppercase tracking-[0.04em] text-[#3269AE]">
                      {item.label}
                    </dt>
                    <dd className="break-words type-body-caption text-left text-slate-500 sm:text-right">
                      <TextoCambioTypewriter
                        texto={item.value}
                        clave={`${claveConsulta}-${item.label}`}
                      />
                    </dd>
                  </div>
                ))}
              </dl>
            </div>
          </div>
        </div>
      </SlideAcordeon>
    </section>
  )
}