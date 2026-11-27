"use client"

import Link from "next/link"
import { useConsulta } from "../../consulta/use-consulta"
import { TextoCambioTypewriter } from "../../../app/component/TextoCambioTypeWriter"
import { formatearDireccion } from "../../caso/contract"

interface ConsultaBannerProps {
    categoria?: string
    categoriaHref?: string
    subcategoria?: string
    etiqueta?: string
    titulo?: string
    descripcion?: string
    rubro?: string
    ubicacion?: string
}

export function Banner({
    categoria = "Trámites",
    categoriaHref = "/",
    subcategoria = "Apertura de local gastronómico",
    etiqueta = "HABILITACIÓN",
    titulo = "Tu consulta, paso a paso.",
    descripcion = "Una orientación para conocer los trámites necesarios, los datos del lugar y las fuentes que respaldan cada indicación.",
    rubro,
    ubicacion,
}: ConsultaBannerProps) {
    const ctx = useConsulta() as any
    const datos = ctx?.consultaConfirmada ?? ctx?.pendiente ?? null
    const consultaActiva = Array.isArray(ctx?.consultasGuardadas)
        ? ctx.consultasGuardadas.find(
              (item: any) =>
                  item.id === ctx?.consultaActivaId ||
                  item.conversationId === ctx?.conversationId
          )
        : null

    const claveConsulta = String(
        ctx?.consultaActivaId ??
            datos?.trace?.query_run_id ??
            datos?.query_run_id ??
            datos?.query_id ??
            ctx?.conversationId ??
            "banner-default"
    )

    const actividadProvider =
        typeof datos?.activity === "string"
            ? datos.activity.trim()
            : typeof datos?.activity?.name === "string"
                ? datos.activity.name.trim()
                : typeof consultaActiva?.activity === "string"
                    ? consultaActiva.activity.trim()
                    : ""

    const ubicacionProvider =
        typeof datos?.address === "string" && datos.address.trim()
            ? datos.address.trim()
            : typeof datos?.location?.address_normalized === "string" &&
                  datos.location.address_normalized.trim()
                ? datos.location.address_normalized.trim()
                : typeof datos?.location?.address_input === "string" &&
                      datos.location.address_input.trim()
                    ? datos.location.address_input.trim()
                    : typeof consultaActiva?.address === "string" &&
                          consultaActiva.address.trim()
                        ? consultaActiva.address.trim()
                        : ""

    const rubroFinal = (rubro ?? actividadProvider) || "Rubro no especificado"
    const ubicacionFinal =
        formatearDireccion(ubicacion ?? ubicacionProvider) || "Ubicación no especificada"

    return (
        <section className="w-full flex items-center flex-col overflow-x-hidden bg-[linear-gradient(69.9deg,_#0B1930_18.75%,_#162C66_61.61%,_#101C3E_108.04%)] text-white">
            {/* Barra superior fina con degradado cian -> azul -> violeta */}
            <div
                aria-hidden="true"
                className="h-[3px] w-full bg-gradient-to-r from-[#00D2D3] via-[#4F7DF3] to-[#9B6EF3]"
            />

            {/* Contenedor principal */}
            <div className="flex w-full  flex-col px-4 py-6 sm:min-w-[85%] sm:px-6 sm:py-11 lg:w-[80%] lg:px-0">
                {/* Breadcrumb */}
                <nav
                    aria-label="Ruta de navegación"
                    className="flex flex-wrap items-center gap-2 text-xs text-slate-300 sm:gap-2.5"
                >
                    <Link
                        href={categoriaHref}
                        className="underline decoration-slate-400/80 underline-offset-4 transition-colors hover:text-white"
                    >
                        {categoria}
                    </Link>
                    <span aria-hidden="true" className="text-slate-400">
                        ›
                    </span>
                    <span className="break-words text-slate-200">{subcategoria}</span>
                </nav>

                {/* Píldora / Badge */}
                <div className="mt-4 sm:mt-6">
                    <span className="inline-flex max-w-full items-center rounded-full border border-white/25 bg-white/10 px-3 py-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-white/95 sm:px-3.5">
                        {etiqueta}
                    </span>
                </div>

                {/* Título principal */}
                <h1 className="mt-4 break-words text-2xl font-bold tracking-tight text-white sm:mt-5 sm:text-4xl">
                    <TextoCambioTypewriter texto={titulo} clave={claveConsulta} />
                </h1>

                {/* Descripción */}
                <p className="mt-2.5 max-w-3xl text-sm leading-relaxed text-slate-300 sm:mt-3 sm:text-base">
                    <TextoCambioTypewriter
                        texto={descripcion}
                        clave={claveConsulta}
                        velocidadEscribirMs={10}
                        velocidadBorrarMs={5}
                    />
                </p>

                {/* Pie contextual: Rubro · Dirección */}
                {(rubroFinal || ubicacionFinal) && (
                    <div className="mt-5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-slate-300/90 sm:mt-7">
                        {rubroFinal && (
                            <TextoCambioTypewriter
                                texto={rubroFinal}
                                clave={`${claveConsulta}-rubro`}
                            />
                        )}
                        {rubroFinal && ubicacionFinal && (
                            <span aria-hidden="true" className="text-slate-400">
                                ·
                            </span>
                        )}
                        {ubicacionFinal && (
                            <TextoCambioTypewriter
                                texto={ubicacionFinal}
                                clave={`${claveConsulta}-ubicacion`}
                            />
                        )}
                    </div>
                )}
            </div>
        </section>
    )
}