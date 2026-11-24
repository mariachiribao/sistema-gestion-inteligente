"use client"

import React, { useEffect, useState } from "react"
import { useConsulta } from "../../consulta/use-consulta"
import { preguntarAlAsistente } from "../../main/actions"
import { TextoCambioTypewriter } from "../../../app/component/TextoCambioTypeWriter"

interface FuenteOficialItem {
    etiqueta: string
    titulo: string
    organismo: string
    descripcion: string
    textoBoton: string
    url: string
}

function limpiarTexto(texto: string): string {
    return texto
        .replace(/\[caso\]/gi, " ")
        .replace(/\[\d+\]/g, "")
        .replace(/\s+([.,;:!?])/g, "$1")
        .replace(/[ \t]{2,}/g, " ")
        .trim()
}

function extraerTextoAssistant(res: unknown): string {
    if (!res) return ""
    if (typeof res === "string") return res.trim()
    if (typeof res === "object") {
        const obj = res as Record<string, any>
        const candidatos = [
            obj.answer,
            obj.reply?.text,
            obj.reply,
            obj.response,
            obj.message,
            obj.text,
            obj.data?.answer,
            obj.data?.reply?.text,
            obj.data?.message,
        ]
        for (const c of candidatos) {
            if (typeof c === "string" && c.trim()) return c.trim()
        }
    }
    return ""
}

function extraerUrl(texto: string): string {
    const match = texto.match(/https?:\/\/[^\s)\]]+/i)
    return match ? match[0] : ""
}

function separarTituloYDescripcion(textoCrudo: string): {
    titulo: string
    descripcion: string
} {
    const sinUrl = textoCrudo.replace(/https?:\/\/\S+/gi, "").trim()
    const sinNumero = sinUrl.replace(/^\d+[.)\-:]\s*/, "").trim()

    if (!sinNumero) {
        return { titulo: "Desconocido", descripcion: "Desconocido" }
    }

    const idxDosPuntos = sinNumero.indexOf(":")
    if (idxDosPuntos > 0 && idxDosPuntos < 75) {
        const parteAntes = sinNumero.slice(0, idxDosPuntos).trim()
        const parteDespues = sinNumero.slice(idxDosPuntos + 1).trim()

        const esGenerico = /^fuente\s+(principal|alternativa|general)/i.test(
            parteAntes
        )
        if (esGenerico && parteDespues) {
            const idxSub = parteDespues.search(/[.:]/)
            if (idxSub > 0 && idxSub < 70) {
                return {
                    titulo: parteDespues.slice(0, idxSub).trim(),
                    descripcion: parteDespues.slice(idxSub + 1).trim() || "Desconocido",
                }
            }
            return {
                titulo:
                    parteDespues.length > 65
                        ? `${parteDespues.slice(0, 62).trim()}...`
                        : parteDespues,
                descripcion: parteDespues || "Desconocido",
            }
        }

        return {
            titulo: parteAntes,
            descripcion: parteDespues || "Desconocido",
        }
    }

    return {
        titulo:
            sinNumero.length > 65 ? `${sinNumero.slice(0, 62).trim()}...` : sinNumero,
        descripcion: sinNumero,
    }
}

const ESTADO_INICIAL: FuenteOficialItem[] = [
    {
        etiqueta: "F1 · FUENTE PRINCIPAL",
        titulo: "Desconocido",
        organismo: "Desconocido",
        descripcion: "Desconocido",
        textoBoton: "Consultar trámite Exprés",
        url: "",
    },
    {
        etiqueta: "F2 · FUENTE ALTERNATIVA",
        titulo: "Desconocido",
        organismo: "Desconocido",
        descripcion: "Desconocido",
        textoBoton: "Consultar trámite general",
        url: "",
    },
]

export function FuentesOficiales() {
    const ctx = useConsulta() as any
    const datos = ctx?.consultaConfirmada ?? ctx?.pendiente ?? null
    const conversationId: string | undefined = ctx?.conversationId

    const queryRunId: string | undefined =
        datos?.trace?.query_run_id ?? datos?.query_run_id ?? datos?.query_id

    const claveConsulta = String(
        ctx?.consultaActivaId ?? queryRunId ?? conversationId ?? "fuentes-default"
    )

    const actividad =
        typeof datos?.activity === "string"
            ? datos.activity.trim()
            : typeof datos?.activity?.name === "string"
                ? datos.activity.name.trim()
                : ""

    const [cargando, setCargando] = useState(false)
    const [fuentes, setFuentes] = useState<FuenteOficialItem[]>(ESTADO_INICIAL)

    useEffect(() => {
        const idConsulta = queryRunId ?? conversationId
        if (!idConsulta) {
            setFuentes(ESTADO_INICIAL)
            return
        }

        let cancelado = false

        const cargarFuentesConIa = async () => {
            setCargando(true)
            try {
                const prompt = `Indicá las fuentes oficiales del GCBA relacionadas con la habilitación de ${actividad || "la actividad consultada"
                    }: primero la fuente principal (vía Exprés / AGC) y segundo la fuente alternativa o general (habilitación de actividad económica), incluyendo organismo y enlaces oficiales si los tenés.`

                const res = await preguntarAlAsistente(idConsulta, prompt)
                if (cancelado) return

                const limpio = limpiarTexto(extraerTextoAssistant(res))
                if (!limpio) {
                    setFuentes(ESTADO_INICIAL)
                    return
                }

                const lineas = limpio
                    .split(/\r?\n+/)
                    .map((l) => l.trim())
                    .filter(Boolean)

                const partePrincipal =
                    lineas.find((l) => /expr[eé]s|principal|f1/i.test(l)) ??
                    lineas[0] ??
                    ""
                const parteAlternativa =
                    lineas.find(
                        (l) =>
                            l !== partePrincipal &&
                            /general|alternativa|f2|agc|gcba/i.test(l)
                    ) ??
                    lineas[1] ??
                    ""

                const organismoDetectado = /agc|agencia gubernamental de control/i.test(
                    limpio
                )
                    ? "Agencia Gubernamental de Control - GCBA"
                    : /gcba/i.test(limpio)
                        ? "GCBA"
                        : "Desconocido"

                const principalParsed = separarTituloYDescripcion(partePrincipal)
                const alternativaParsed = separarTituloYDescripcion(parteAlternativa)

                setFuentes([
                    {
                        etiqueta: "F1 · FUENTE PRINCIPAL",
                        titulo: principalParsed.titulo,
                        organismo: organismoDetectado,
                        descripcion: principalParsed.descripcion,
                        textoBoton: "Consultar trámite Exprés",
                        url: extraerUrl(partePrincipal) || extraerUrl(limpio),
                    },
                    {
                        etiqueta: "F2 · FUENTE ALTERNATIVA",
                        titulo: alternativaParsed.titulo,
                        organismo: organismoDetectado,
                        descripcion: alternativaParsed.descripcion,
                        textoBoton: "Consultar trámite general",
                        url: extraerUrl(parteAlternativa) || extraerUrl(limpio),
                    },
                ])
            } catch {
                if (!cancelado) {
                    setFuentes(ESTADO_INICIAL)
                }
            } finally {
                if (!cancelado) setCargando(false)
            }
        }

        void cargarFuentesConIa()
        return () => {
            cancelado = true
        }
    }, [queryRunId, conversationId, actividad])

    return (
        <section className="w-full max-w-full min-w-0 rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm sm:p-6">
            <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-[10px] font-bold uppercase tracking-[0.12em] text-slate-500">
                    FUENTES OFICIALES
                </p>
                {cargando && (
                    <span className="text-[11px] font-medium text-[#3B82F6]">
                        Consultando IA...
                    </span>
                )}
            </div>

            <div className="mt-3.5 grid grid-cols-1 gap-3.5 sm:mt-4 sm:grid-cols-2 sm:gap-4">
                {fuentes.map((fuente) => (
                    <article
                        key={fuente.etiqueta}
                        className="flex min-w-0 flex-col justify-between rounded-xl border border-[#BFDBFE] bg-white p-3.5 sm:p-4"
                    >
                        <div className="min-w-0">
                            <p className="break-words text-[10px] font-bold uppercase tracking-[0.08em] text-[#1D5FD6]">
                                {fuente.etiqueta}
                            </p>
                            <h3 className="mt-1.5 break-words text-sm font-bold leading-snug text-slate-900">
                                <TextoCambioTypewriter
                                    texto={fuente.titulo || "Desconocido"}
                                    clave={`${claveConsulta}-${fuente.etiqueta}-tit`}
                                />
                            </h3>
                            <p className="mt-1 break-words text-xs font-medium text-slate-600">
                                <TextoCambioTypewriter
                                    texto={fuente.organismo || "Desconocido"}
                                    clave={`${claveConsulta}-${fuente.etiqueta}-org`}
                                />
                            </p>
                            {fuente.descripcion && fuente.descripcion !== "Desconocido" && (
                                <p className="mt-2 break-words text-xs leading-relaxed text-slate-500">
                                    <TextoCambioTypewriter
                                        texto={fuente.descripcion}
                                        clave={`${claveConsulta}-${fuente.etiqueta}-desc`}
                                        velocidadEscribirMs={10}
                                        velocidadBorrarMs={5}
                                    />
                                </p>
                            )}
                        </div>

                        {fuente.url ? (
                            <a
                                href={fuente.url}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="mt-4 inline-flex min-h-10 w-full items-center justify-center rounded-lg bg-[#0B192C] px-3.5 py-2 text-center text-xs font-semibold text-white transition-opacity hover:opacity-90 sm:w-fit"
                            >
                                {fuente.textoBoton}
                            </a>
                        ) : (
                            <span className="mt-4 inline-flex min-h-10 w-full items-center justify-center rounded-lg bg-slate-200 px-3.5 py-2 text-center text-xs font-semibold text-slate-600 sm:w-fit">
                                {fuente.textoBoton}
                            </span>
                        )}
                    </article>
                ))}
            </div>
        </section>
    )
}