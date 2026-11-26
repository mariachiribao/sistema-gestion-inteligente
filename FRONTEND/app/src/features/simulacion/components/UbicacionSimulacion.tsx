"use client"

import React from "react"
import { Mapa } from "../../consulta/components/Mapa"
import { useConsulta } from "../../consulta/use-consulta"
import { useSimulacion } from "../use-simulacion"
import { Boton } from "../../../components/Boton"

function formatearUbicacionCaba(dir?: string | null): string {
    const limpia = (dir ?? "").trim()
    if (!limpia) return "Sin dato"

    const sinCaba = limpia.replace(/,\s*CABA$/i, "").trim()
    const base =
        sinCaba === sinCaba.toUpperCase()
            ? sinCaba.toLowerCase().replace(/(^|\s|,)\S/g, (l) => l.toUpperCase())
            : sinCaba

    const acomodada = base.replace(
        /^(.+?)\s+(Av\.?|Avenida|Avda\.?)\s+(\d+.*)$/i,
        (_m, calle, _av, altura) => `Av. ${calle.trim()} ${altura.trim()}`
    )

    return `${acomodada}, CABA`
}

export function UbicacionSimulacion() {
    const { caso, consultaConfirmada, pendiente } = useConsulta() as any
    const {
        solicitante,
        setPasoActual,
        irPasoAnterior,
        irPasoSiguiente,
        guardando,
    } = useSimulacion()

    const origen = caso ?? consultaConfirmada ?? pendiente ?? {}
    const territorio = origen?.territory ?? {}
    const urbanismo = territorio?.urbanism ?? {}
    const indicadores = (urbanismo?.indicators ?? {}) as Record<string, unknown>

    const direccionConsultaRaw =
        origen?.location?.address_normalized ??
        origen?.location?.address_input ??
        origen?.address ??
        ""

    const direccionSolicitante = [solicitante.calle, solicitante.nroPuerta]
        .map((v) => v.trim())
        .filter(Boolean)
        .join(" ")

    const direccionCruda = direccionSolicitante || direccionConsultaRaw
    const direccion = direccionCruda
        ? formatearUbicacionCaba(direccionCruda)
        : "No especificada"

    const barrio = territorio?.administrative?.barrio?.name ?? ""
    const comuna = territorio?.administrative?.comuna?.name ?? ""
    const zonaAdmin = [barrio, comuna].filter(Boolean).join(" · ") || "Sin dato"

    const parcela =
        origen?.location?.smp ?? territorio?.parcel?.smp ?? "Sin dato"

    const mixturas: string[] = Array.isArray(urbanismo?.mixturas)
        ? urbanismo.mixturas
        : []
    const distritos: string[] = Array.isArray(urbanismo?.special_districts)
        ? urbanismo.special_districts
            .map((d: any) => d?.special_code ?? d?.group_code)
            .filter(Boolean)
        : []
    const zonificacion = mixturas.length
        ? `Mixtura ${mixturas.join(", ")}${distritos.length ? ` · Distritos especiales: ${distritos.join(", ")}` : ""
        }`
        : "Sin dato"

    const catalogadoRaw = indicadores["catalogado"]
    const catalogado =
        typeof catalogadoRaw === "number"
            ? catalogadoRaw > 0
                ? "Figura como catalogado"
                : "No figura como catalogado"
            : "Sin dato"

    const datos = [
        { label: "DIRECCIÓN NORMALIZADA", value: direccion },
        { label: "BARRIO Y COMUNA", value: zonaAdmin },
        { label: "PARCELA CATASTRAL (SMP)", value: parcela },
        { label: "ZONIFICACIÓN", value: zonificacion },
        { label: "EDIFICIO CATALOGADO", value: catalogado },
    ]

    return (
        <section className="relative w-full max-w-full min-w-0 overflow-hidden rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm sm:p-7">
            <div
                aria-hidden="true"
                style={{
                    background: "linear-gradient(90deg, #00D2D3 0%, #4F7DF3 50%, #9B6EF3 100%)",
                }}
                className="pointer-events-none absolute inset-x-0 top-0 h-[3px]"
            />

            <header className="mb-6 flex flex-col gap-1 border-b border-slate-100 pb-4">
                <p className="type-label-eyebrow uppercase tracking-[0.12em] text-[#035C80]">
                    PASO 3 · UBICACIÓN
                </p>
                <h2 className="type-heading-card text-[#0F172A]">
                    Datos de ubicación y parcela de la consulta
                </h2>
                <p className="type-body-caption text-slate-500">
                    Información territorial y mapa interactivo de la consulta actual.
                </p>
            </header>

            <div className="grid grid-cols-1 gap-5 lg:grid-cols-12 lg:items-start">
                <div className="relative h-[24rem] w-full overflow-hidden rounded-2xl border border-[#DCE8F7] bg-[#E8F0FA] sm:h-[26rem] lg:col-span-7">
                    <Mapa
                        height="h-full"
                        compacta
                        mostrarCapas={false}
                        bloqueado
                        direccionMostrada={direccion !== "No especificada" ? direccion : undefined}
                        onVolverAConsulta={() => setPasoActual("tramite")}
                    />
                </div>

                <dl className="divide-y divide-slate-100 rounded-xl border border-slate-200/80 bg-slate-50/50 px-4 lg:col-span-5">
                    {datos.map((item) => (
                        <div
                            key={item.label}
                            className="flex flex-col gap-1 py-3.5 sm:flex-row sm:items-center sm:justify-between sm:gap-4"
                        >
                            <dt className="type-label-field uppercase tracking-[0.04em] text-[#3269AE]">
                                {item.label}
                            </dt>
                            <dd className="text-sm font-semibold text-slate-900 sm:text-right">
                                {item.value}
                            </dd>
                        </div>
                    ))}
                </dl>
            </div>

            <footer className="mt-7 flex items-center justify-between gap-3 border-t border-slate-100 pt-5">
                <Boton
                    type="button"
                    onClick={irPasoAnterior}
                    disabled={guardando}
                    variante="secundario"
                    className="inline-flex cursor-pointer items-center justify-center rounded-xl border border-[#B7CDE5] bg-white px-4 py-2.5 text-sm font-semibold text-[#1D3343] transition-colors hover:bg-[#EDF2F8] disabled:cursor-not-allowed disabled:opacity-50"
                >
                    Anterior
                </Boton>

                <Boton
                    type="button"
                    onClick={irPasoSiguiente}
                    disabled={guardando}
                    className="inline-flex cursor-pointer items-center justify-center rounded-xl bg-[#0D2B45] px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-[#153D61] disabled:cursor-not-allowed disabled:opacity-60"
                >
                    Siguiente
                </Boton>
            </footer>
        </section>
    )
}