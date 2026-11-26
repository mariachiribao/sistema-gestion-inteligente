"use client"

import React from "react"
import { Mapa } from "../../consulta/components/Mapa"
import { useConsulta } from "../../consulta/use-consulta" // ajustá la ruta según tu carpeta
import { TextoCambioTypewriter } from "../../../app/component/TextoCambioTypeWriter"

export function QueryAddress() {
  const ctx = useConsulta() as any
  const datos = ctx?.consultaConfirmada ?? ctx?.pendiente ?? null
  const claveConsulta = String(
    ctx?.consultaActivaId ??
      datos?.trace?.query_run_id ??
      datos?.query_run_id ??
      datos?.query_id ??
      ctx?.conversationId ??
      "address-default"
  )

  const territorio = datos?.territory ?? datos?.territorio ?? {}
  const ubicacion = datos?.location ?? datos?.ubicacion ?? {}

  const actividad =
    typeof datos?.activity === "string"
      ? datos.activity.trim()
      : typeof datos?.activity?.name === "string"
        ? datos.activity.name.trim()
        : ""

  const direccionCruda =
    datos?.address ??
    ubicacion?.address_normalized ??
    ubicacion?.address_input ??
    ctx?.texto ??
    ""

  const direccionLimpia = String(direccionCruda).trim()
  const direccion = direccionLimpia
    ? direccionLimpia.toUpperCase().includes("CABA")
      ? direccionLimpia
      : `${direccionLimpia}, CABA`
    : "Desconocido"

  const parcelaRaw =
    ubicacion?.smp ??
    territorio?.smp ??
    territorio?.parcela ??
    territorio?.cadastral_parcel
  const parcela =
    typeof parcelaRaw === "string" && parcelaRaw.trim()
      ? parcelaRaw.trim()
      : "Desconocido"

  const zonificacionRaw =
    territorio?.zoning ??
    territorio?.zonificacion ??
    territorio?.mixtura ??
    territorio?.area_mixtura
  const zonificacion =
    typeof zonificacionRaw === "string" && zonificacionRaw.trim()
      ? zonificacionRaw.trim()
      : "Desconocido"

  const catalogadoRaw =
    territorio?.cataloged ??
    territorio?.catalogacion ??
    territorio?.heritage_protection
  const catalogado =
    typeof catalogadoRaw === "boolean"
      ? catalogadoRaw
        ? "Catalogado"
        : "No catalogado"
      : typeof catalogadoRaw === "string" && catalogadoRaw.trim()
        ? catalogadoRaw.trim()
        : "Desconocido"

  const compatRaw =
    datos?.compatible ??
    datos?.is_compatible ??
    territorio?.compatible ??
    territorio?.use_compatible
  const uso =
    typeof compatRaw === "boolean"
      ? compatRaw
        ? "Compatible"
        : "No compatible"
      : typeof compatRaw === "string" && compatRaw.trim()
        ? compatRaw.trim()
        : "Desconocido"

  const nota =
    typeof datos?.location_note === "string" && datos.location_note.trim()
      ? datos.location_note.trim()
      : "Desconocido"

  const avisoTitulo =
    typeof datos?.territory_notice_title === "string" &&
    datos.territory_notice_title.trim()
      ? datos.territory_notice_title.trim()
      : "AVISO TERRITORIAL"

  const avisoTexto =
    typeof datos?.territory_notice === "string" &&
    datos.territory_notice.trim()
      ? datos.territory_notice.trim()
      : "Desconocido"

  const descripcion =
    typeof datos?.territory_summary === "string" &&
    datos.territory_summary.trim()
      ? datos.territory_summary.trim()
      : "Desconocido"

  const itemsTerritoriales = [
    { label: "DIRECCIÓN", value: direccion },
    { label: "PARCELA CATASTRAL", value: parcela },
    { label: "ZONIFICACIÓN Y ÁREAS", value: zonificacion },
    { label: "EDIFICIO CATALOGADO", value: catalogado },
    {
      label: actividad ? `USO DE ${actividad.toUpperCase()}` : "USO DEL RUBRO",
      value: uso,
    },
  ]

  return (
    <section className="relative w-full max-w-full min-w-0 overflow-hidden rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm sm:p-7">
      <div
        aria-hidden="true"
        style={{
          background: "linear-gradient(90deg, #7552C6 0%, #E8D9FF 100%)",
        }}
        className="pointer-events-none absolute inset-x-0 top-0 h-[3px]"
      />

      <header className="flex items-center gap-3 sm:gap-3.5">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#EEF2FF] font-mono text-sm font-bold text-[#4F46E5]">
          02
        </div>
        <div className="min-w-0">
          <p className="text-[10px] font-bold uppercase tracking-[0.12em] text-[#3B82F6]">
            MAPA
          </p>
          <h2 className="break-words text-lg font-bold tracking-tight text-slate-900 sm:text-xl">
            Ubicación de la consulta
          </h2>
        </div>
      </header>

      <div className="mt-4 grid grid-cols-1 gap-5 sm:mt-5 sm:gap-6 lg:grid-cols-12 lg:items-stretch">
        <div className="min-h-[18rem] overflow-hidden rounded-2xl border border-[#DCE8F7] bg-[#E8F0FA] sm:min-h-[26rem] lg:col-span-7 lg:h-full">
          <Mapa height="h-full" compacta />
        </div>

        <div className="flex min-w-0 flex-col justify-between gap-5 sm:gap-6 lg:col-span-5">
          <div className="min-w-0">
            <p className="text-[10px] font-bold uppercase tracking-[0.1em] text-slate-400">
              UBICACIÓN INDICADA
            </p>
            <h3 className="mt-1.5 break-words text-base font-bold text-slate-900 sm:text-lg">
              <TextoCambioTypewriter
                texto={direccion}
                clave={`${claveConsulta}-dir`}
              />
            </h3>
            <p className="mt-1 break-words text-xs text-slate-500">
              <TextoCambioTypewriter
                texto={nota}
                clave={`${claveConsulta}-nota`}
              />
            </p>

            <div className="mt-3.5 rounded-xl border border-[#DCE8F7] bg-[#F0F6FC] p-3.5 sm:mt-4">
              <p className="text-[10px] font-bold uppercase tracking-[0.08em] text-[#1D5FD6]">
                <TextoCambioTypewriter
                  texto={avisoTitulo}
                  clave={`${claveConsulta}-aviso-tit`}
                />
              </p>
              <p className="mt-1 break-words text-xs leading-relaxed text-slate-600">
                <TextoCambioTypewriter
                  texto={avisoTexto}
                  clave={`${claveConsulta}-aviso-txt`}
                  velocidadEscribirMs={10}
                  velocidadBorrarMs={5}
                />
              </p>
            </div>
          </div>

          <div className="min-w-0">
            <p className="text-[10px] font-bold uppercase tracking-[0.1em] text-slate-400">
              INFORMACIÓN TERRITORIAL
            </p>
            <h3 className="mt-1.5 text-base font-bold text-slate-900">
              Datos del lugar y estado de verificación
            </h3>
            <p className="mt-1.5 break-words text-xs leading-relaxed text-slate-500">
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
                  className="flex flex-col items-start gap-1 py-2.5 text-xs sm:flex-row sm:items-center sm:justify-between sm:gap-4"
                >
                  <dt className="break-words font-bold uppercase tracking-[0.04em] text-[#1D5FD6]">
                    {item.label}
                  </dt>
                  <dd className="break-words text-left text-slate-500 sm:text-right">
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
    </section>
  )
}