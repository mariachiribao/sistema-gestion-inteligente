"use client"

import React, { useMemo, useState } from "react"
import { useConsulta } from "../../consulta/use-consulta"
import { useSimulacion } from "../use-simulacion"
import { descargarResumenPdf } from "../exportar-resumen-pdf"
import { Boton } from "../../../components/Boton"

const ESTADO_CONSULTA_TEXTO: Record<string, string> = {
    compatible: "Se puede (uso permitido)",
    conditional: "Se puede, con condiciones",
    council_review: "Requiere evaluación del Consejo",
    not_compatible: "No permitido con los datos informados",
    insufficient_data: "Sin datos suficientes para evaluar",
}

function formatearSuperficieResumen(raw: unknown): string {
    if (raw === undefined || raw === null || raw === "") {
        return "No declarada"
    }
    if (typeof raw === "number") {
        return Number.isFinite(raw) ? `${raw} m²` : "No declarada"
    }
    if (typeof raw === "string") {
        const limpio = raw.trim()
        if (!limpio || limpio === "[object Object]") return "No declarada"
        return limpio.toLowerCase().endsWith("m²") ? limpio : `${limpio} m²`
    }
    if (typeof raw === "object") {
        const obj = raw as Record<string, unknown>
        const candidato =
            obj.value ?? obj.surface_m2 ?? obj.m2 ?? obj.amount ?? obj.declared
        if (candidato !== undefined && candidato !== null && candidato !== "") {
            return formatearSuperficieResumen(candidato)
        }
        if (obj.min !== undefined || obj.max !== undefined) {
            const min = obj.min ?? ""
            const max = obj.max ?? ""
            if (min !== "" && max !== "") return `${min} – ${max} m²`
            if (max !== "") return `Hasta ${max} m²`
            if (min !== "") return `Desde ${min} m²`
        }
    }
    return "No declarada"
}

function parsearSeccionManzanaParcela(smp?: string | null): string {
    const limpio = (smp ?? "").trim()
    if (!limpio || limpio === "Sin dato") return "Sin dato"

    const partes = limpio
        .split(/[-/\s]+/)
        .map((p) => p.trim())
        .filter(Boolean)

    if (partes.length >= 3) {
        return `${partes[0]} / ${partes[1]} / ${partes[2]}`
    }
    return limpio
}

function cuitEsValido(cuitRaw: string): boolean {
    const digitos = cuitRaw.replace(/\D/g, "")
    if (digitos.length !== 11) return false

    const pesos = [5, 4, 3, 2, 7, 6, 5, 4, 3, 2]
    const nums = digitos.split("").map(Number)
    const suma = pesos.reduce((acc, peso, idx) => acc + peso * nums[idx], 0)
    const resto = suma % 11
    const dvEsperado = resto === 0 ? 0 : resto === 1 ? 9 : 11 - resto

    return dvEsperado === nums[10]
}

export function PasoResumenSimulacion() {
    const { caso, caseFields, consultaConfirmada, pendiente } = useConsulta() as any
    const {
        tipoTramite,
        solicitante,
        setPasoActual,
        irPasoAnterior,
        resetearSimulacion,
    } = useSimulacion()

    const [copiado, setCopiado] = useState(false)

    const origen = caso ?? consultaConfirmada ?? pendiente ?? {}
    const territorio = origen?.territory ?? {}
    const parcelaObj = territorio?.parcel ?? {}

    const tramiteTexto =
        tipoTramite === "habilitacion_expres" ? "Habilitación exprés" : "Licencia"

    const nombreCompleto =
        [solicitante.apellido, solicitante.nombre]
            .map((s) => s.trim())
            .filter(Boolean)
            .join(" ") || "Sin completar"

    const cuitLimpio = solicitante.cuit.replace(/\D/g, "") || "Sin completar"

    const actividadNombre =
        typeof origen?.activity === "string"
            ? origen.activity.trim()
            : typeof origen?.activity?.name === "string"
                ? origen.activity.name.trim()
                : "No especificada"

    const actividadCodigo =
        typeof origen?.activity?.code === "string" && origen.activity.code.trim()
            ? origen.activity.code.trim()
            : ""

    const rubroTexto = actividadCodigo
        ? `${actividadCodigo} ${actividadNombre}`
        : actividadNombre

    const superficieRaw =
        caseFields?.surface_m2 ??
        origen?.case_fields?.surface_m2 ??
        origen?.surface_m2
    const superficieTexto = formatearSuperficieResumen(superficieRaw)

    const direccionSolicitante = [solicitante.calle, solicitante.nroPuerta]
        .map((v) => v.trim())
        .filter(Boolean)
        .join(" ")

    const ubicacionTexto = (
        direccionSolicitante ||
        origen?.location?.address_normalized ||
        origen?.location?.address_input ||
        origen?.address ||
        "No especificada"
    )
        .toString()
        .replace(/,\s*CABA$/i, "")
        .trim()
        .toUpperCase()

    const smpRaw = origen?.location?.smp ?? parcelaObj?.smp ?? ""
    const smpFormateado = parsearSeccionManzanaParcela(smpRaw)

    const partidaMatriz =
        parcelaObj?.partida_matriz ??
        parcelaObj?.partidaMatriz ??
        origen?.location?.partida_matriz ??
        "Sin dato"

    const compatStatus: string | undefined = origen?.compatibility?.status
    const resultadoConsulta = compatStatus
        ? ESTADO_CONSULTA_TEXTO[compatStatus] ?? String(compatStatus)
        : "Sin evaluar"

    const documentosRequeridos = useMemo(() => {
        const docs: string[] = []
        if (tipoTramite === "licencia") {
            docs.push("Plano de obra / envergado registrado")
        }
        if (compatStatus === "conditional" || compatStatus === "council_review") {
            docs.push("Informe o intervención técnica complementaria")
        }
        return docs
    }, [tipoTramite, compatStatus])

    const totalDocumentosRequeridos = documentosRequeridos.length
    const documentosCargados = 0

    const faltantes = useMemo(() => {
        const items: string[] = []

        if (!solicitante.nombre.trim() || !solicitante.apellido.trim()) {
            items.push("Titular: Falta completar apellido y nombre del solicitante.")
        }

        if (!cuitEsValido(solicitante.cuit)) {
            items.push("Titular: El CUIT del titular no es válido (dígito verificador).")
        }

        if (!solicitante.numeroDocumento.trim()) {
            items.push("Titular: Falta indicar el número de documento.")
        }

        for (const doc of documentosRequeridos) {
            items.push(`Documentación: Falta ${doc}.`)
        }

        return items
    }, [solicitante, documentosRequeridos])

    const textoPlanoResumen = useMemo(() => {
        const lineas = [
            "RESUMEN DE LA SIMULACIÓN",
            `Trámite: ${tramiteTexto}`,
            `Titular: ${nombreCompleto}`,
            `CUIT del titular: ${cuitLimpio}`,
            `Rubros: ${rubroTexto}`,
            `Superficie: ${superficieTexto}`,
            `Ubicación: ${ubicacionTexto}`,
            `Sección / Manzana / Parcela: ${smpFormateado}`,
            `Partida matriz: ${partidaMatriz}`,
            `Resultado de la consulta: ${resultadoConsulta}`,
            `Documentos requeridos cargados: ${documentosCargados} de ${totalDocumentosRequeridos}`,
            "Firmas verificadas: Todavía no subiste documentos.",
        ]

        if (faltantes.length > 0) {
            lineas.push("", "Faltan datos para completar la simulación:")
            faltantes.forEach((f) => lineas.push(`- ${f}`))
        }

        return lineas.join("\n")
    }, [
        tramiteTexto,
        nombreCompleto,
        cuitLimpio,
        rubroTexto,
        superficieTexto,
        ubicacionTexto,
        smpFormateado,
        partidaMatriz,
        resultadoConsulta,
        documentosCargados,
        totalDocumentosRequeridos,
        faltantes,
    ])

    function handleCopiarResumen() {
        descargarResumenPdf({
            titulo: "RESUMEN DE LA SIMULACIÓN",
            faltantes,
            campos: camposGrilla,
            firmasTexto: "Todavía no subiste documentos.",
            avisoLegal:
                "Esta simulación no garantiza la aprobación de la habilitación. Es una instancia de consulta: no inicia ningún trámite ni reemplaza la evaluación de la autoridad competente, que puede pedir documentación adicional.",
        })
        setDescargado(true)
        window.setTimeout(() => setDescargado(false), 2000)
    }

    const camposGrilla = [
        { label: "Trámite", value: tramiteTexto },
        { label: "Titular", value: nombreCompleto },
        { label: "CUIT del titular", value: cuitLimpio },
        { label: "Rubros", value: rubroTexto },
        { label: "Superficie", value: superficieTexto },
        { label: "Ubicación", value: ubicacionTexto },
        { label: "Sección / Manzana / Parcela", value: smpFormateado },
        { label: "Partida matriz", value: String(partidaMatriz) },
        { label: "Resultado de la consulta", value: resultadoConsulta },
        {
            label: "Documentos requeridos cargados",
            value: `${documentosCargados} de ${totalDocumentosRequeridos}`,
        },
    ]

    const [descargado, setDescargado] = useState(false)

    return (
        <section className="relative w-full max-w-full min-w-0 overflow-hidden rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm sm:p-7">
            <div
                aria-hidden="true"
                style={{
                    background:
                        "linear-gradient(90deg, #00D2D3 0%, #4F7DF3 50%, #9B6EF3 100%)",
                }}
                className="pointer-events-none absolute inset-x-0 top-0 h-[3px]"
            />

            <header className="mb-5 border-b border-slate-100 pb-4">
                <p className="type-label-eyebrow uppercase tracking-[0.12em] text-[#035C80]">
                    PASO 6 · RESUMEN
                </p>
                <h2 className="mt-0.5 text-xl font-bold tracking-tight text-[#0F172A] sm:text-2xl">
                    Resumen de la simulación
                </h2>
            </header>

            {faltantes.length > 0 && (
                <div
                    role="alert"
                    className="mb-6 rounded-xl border border-amber-300/80 bg-amber-50/80 px-4 py-3.5 text-sm text-slate-800"
                >
                    <p className="font-semibold text-amber-950">
                        Faltan datos para completar la simulación.
                    </p>
                    <ul className="mt-1.5 list-disc space-y-1 pl-5 text-xs sm:text-sm">
                        {faltantes.map((item) => (
                            <li key={item}>{item}</li>
                        ))}
                    </ul>
                </div>
            )}

            <dl className="grid grid-cols-1 gap-x-6 gap-y-5 sm:grid-cols-2 lg:grid-cols-4">
                {camposGrilla.map((campo) => (
                    <div
                        key={campo.label}
                        className="min-w-0 border-b border-slate-100 pb-3"
                    >
                        <dt className="text-xs font-medium text-slate-500">
                            {campo.label}
                        </dt>
                        <dd className="mt-1 break-words text-sm font-semibold text-slate-900">
                            {campo.value}
                        </dd>
                    </div>
                ))}
            </dl>

            <div className="mt-6 border-t border-slate-100 pt-4">
                <p className="text-xs font-semibold uppercase tracking-[0.06em] text-slate-500">
                    FIRMAS VERIFICADAS
                </p>
                <p className="mt-1.5 text-sm text-slate-700">
                    Todavía no subiste documentos.
                </p>
            </div>

            <div className="mt-5 rounded-xl border border-amber-300/80 bg-amber-50/60 px-4 py-3 text-xs leading-relaxed text-slate-800 sm:text-sm">
                <strong className="font-semibold text-slate-950">
                    Esta simulación no garantiza la aprobación de la habilitación.
                </strong>{" "}
                Es una instancia de consulta: no inicia ningún trámite ni reemplaza la
                evaluación de la autoridad competente, que puede pedir documentación
                adicional.
            </div>

            <div className="mt-6 flex flex-wrap items-center gap-3">
                <Boton
                    type="button"
                    onClick={handleCopiarResumen}
                    tamanio="compacto"
                    className="inline-flex cursor-pointer items-center justify-center rounded-xl bg-[#0D2B45] px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-[#153D61]"
                >
                    {descargado ? "PDF descargado" : "Descargar resumen"}
                </Boton>

                <Boton
                    type="button"
                    tamanio="compacto"
                    onClick={resetearSimulacion}
                    className="inline-flex cursor-pointer items-center justify-center rounded-xl border border-[#B7CDE5] bg-white px-4 py-2.5 text-sm font-semibold text-[#1D3343] transition-colors hover:bg-[#EDF2F8]"
                >
                    Empezar de nuevo
                </Boton>
            </div>

            <footer className="mt-7 flex items-center justify-between gap-3 border-t border-slate-100 pt-5">
                <Boton
                    type="button"
                    variante="secundario"
                    onClick={irPasoAnterior}
                    className="inline-flex cursor-pointer items-center justify-center rounded-xl border border-[#B7CDE5] bg-white px-4 py-2.5 text-sm font-semibold text-[#1D3343] transition-colors hover:bg-[#EDF2F8]"
                >
                    Anterior
                </Boton>

                <Boton
                    type="button"
                    onClick={() => setPasoActual("tramite")}
                    className="inline-flex cursor-pointer items-center justify-center rounded-xl px-5 py-2.5 text-sm font-semibold"
                >
                    Volver al inicio
                </Boton>
            </footer>
        </section>
    )
}