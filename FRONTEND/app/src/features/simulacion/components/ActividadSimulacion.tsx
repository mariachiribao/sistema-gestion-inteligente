"use client"

import { Boton } from "../../../components/Boton"
import { useConsulta } from "../../consulta/use-consulta"
import { useSimulacion } from "../use-simulacion"

const ESTADO_USO: Record<string, string> = {
    compatible: "Permitido (Cuadro de Usos 3.3)",
    conditional: "Permitido con condiciones",
    council_review: "Requiere evaluación del Consejo",
    not_compatible: "No permitido con los datos informados",
    insufficient_data: "Sin datos suficientes para evaluar",
}


export function ActividadSimulacion() {
    function formatearSuperficie(raw: unknown): string {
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
                obj.value ??
                obj.surface_m2 ??
                obj.m2 ??
                obj.amount ??
                obj.declared ??
                null

            if (candidato !== null && candidato !== undefined && candidato !== "") {
                return formatearSuperficie(candidato)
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

    const { caso, caseFields, consultaConfirmada, pendiente } = useConsulta() as any
    const { irPasoAnterior, irPasoSiguiente, guardando } = useSimulacion()

    const origen = caso ?? consultaConfirmada ?? pendiente ?? {}

    const actividadNombre =
        typeof origen?.activity === "string"
            ? origen.activity.trim()
            : typeof origen?.activity?.name === "string"
                ? origen.activity.name.trim()
                : "No especificada"

    const actividadCodigo =
        typeof origen?.activity?.code === "string" && origen.activity.code.trim()
            ? origen.activity.code.trim()
            : "Sin código"

    const estadoCompatRaw = origen?.compatibility?.status
    const compatibilidad = estadoCompatRaw
        ? ESTADO_USO[estadoCompatRaw] ?? String(estadoCompatRaw)
        : "Sin evaluar"

    const via =
        origen?.procedure?.name ??
        origen?.procedure?.code ??
        origen?.pathway?.name ??
        origen?.pathway?.code ??
        "Sin definir"

    const superficieRaw =
        caseFields?.surface_m2 ??
        origen?.case_fields?.surface_m2 ??
        origen?.surface_m2

    const superficie = formatearSuperficie(superficieRaw)

    const datos = [
        { label: "ACTIVIDAD / RUBRO", value: actividadNombre },
        { label: "CÓDIGO DE ACTIVIDAD", value: actividadCodigo },
        { label: "COMPATIBILIDAD URBANÍSTICA", value: compatibilidad },
        { label: "VÍA / TRÁMITE ORIENTATIVO", value: via },
        { label: "SUPERFICIE DECLARADA", value: superficie },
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
                    PASO 4 · ACTIVIDAD
                </p>
                <h2 className="type-heading-card text-[#0F172A]">
                    Actividad y condiciones del local en la consulta
                </h2>
                <p className="type-body-caption text-slate-500">
                    Datos de rubro, compatibilidad y superficie registrados en el provider de consulta.
                </p>
            </header>

            <dl className="divide-y divide-slate-100 rounded-xl border border-slate-200/80 bg-slate-50/50 px-4">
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

            <footer className="mt-7 flex items-center justify-between gap-3 border-t border-slate-100 pt-5">
                <Boton
                    type="button"
                    onClick={irPasoAnterior}
                    variante="secundario"
                    disabled={guardando}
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