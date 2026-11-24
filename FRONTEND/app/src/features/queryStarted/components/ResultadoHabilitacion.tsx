"use client"

import React from "react"
import { useConsulta } from "../../consulta/use-consulta"
import { TextoCambioTypewriter } from "../../../app/component/TextoCambioTypeWriter"

interface ResultadosHabilitacionProps {
  onVolver?: () => void
  textoVolver?: string
  eyebrow?: string
  titulo?: string
  descripcion?: string
  actividadConsultada?: string
  direccionIndicada?: string
  viaExpres?: string
  tituloAviso?: string
  textoAviso?: string
}

function esCodigoTecnico(texto: string): boolean {
  const limpio = texto.trim()
  return /^[A-Z0-9_]{4,}$/.test(limpio) && limpio.includes("_")
}

function limpiarTextoVisible(texto: string): string {
  return texto
    .replace(/\[caso\]/gi, " ")
    .replace(/\[\d+\]/g, "")
    .replace(/\s+([.,;:!?])/g, "$1")
    .replace(/\s{2,}/g, " ")
    .trim()
}

function formatearDireccion(dir: string): string {
  const limpia = dir.trim()
  if (!limpia) return "No especificada"
  if (limpia === limpia.toUpperCase()) {
    return limpia
      .toLowerCase()
      .replace(/(^|\s)\S/g, (letra) => letra.toUpperCase())
  }
  return limpia
}

function extraerViaExpres(datos: any): string {
  if (!datos) return "Elegibilidad pendiente"

  const candidatos = [
    datos.express_eligibility,
    datos.via_expres,
    datos.viaExpres,
    datos.express?.status,
    datos.express?.label,
    datos.eligibility?.express,
    datos.eligibility?.status,
    datos.territory?.express_eligibility,
    datos.procedure?.express_status,
  ]

  for (const c of candidatos) {
    if (typeof c === "string" && c.trim() && !esCodigoTecnico(c)) {
      return c.trim()
    }
    if (typeof c === "boolean") {
      return c ? "Elegible (Vía Exprés)" : "No elegible para Exprés"
    }
  }

  return "Elegibilidad pendiente"
}

function extraerAviso(datos: any): string | undefined {
  if (!datos) return undefined

  const candidatos = [
    datos.warning,
    datos.disclaimer,
    datos.notice,
    datos.territory?.warning,
  ]

  for (const c of candidatos) {
    if (typeof c === "string" && c.trim() && !esCodigoTecnico(c)) {
      return limpiarTextoVisible(c)
    }
  }

  if (Array.isArray(datos.warnings) && datos.warnings.length > 0) {
    const textos = datos.warnings
      .map((w: any) => (typeof w === "string" ? w : w?.message || w?.text))
      .filter(
        (t: any) => typeof t === "string" && t.trim() && !esCodigoTecnico(t)
      )
      .map((t: string) => limpiarTextoVisible(t))

    if (textos.length > 0) {
      return textos.join(" ")
    }
  }

  return undefined
}

export function ResultadosHabilitacion({
  onVolver,
  textoVolver = "← Volver",
  eyebrow = "RESULTADOS",
  titulo,
  descripcion,
  actividadConsultada,
  direccionIndicada,
  viaExpres,
  tituloAviso = "IMPORTANTE: NO ES UNA APROBACIÓN",
  textoAviso,
}: ResultadosHabilitacionProps) {
  const {
    consultaConfirmada,
    pendiente,
    texto,
    volverAConsulta,
    consultaActivaId,
    conversationId,
  } = useConsulta() as any

  const datos = consultaConfirmada ?? pendiente
  const claveConsulta = String(
    consultaActivaId ??
      datos?.trace?.query_run_id ??
      datos?.query_run_id ??
      datos?.query_id ??
      conversationId ??
      "resultados-default"
  )

  const actividadCruda =
    actividadConsultada ??
    (typeof datos?.activity === "string"
      ? datos.activity
      : datos?.activity?.name) ??
    ""

  const actividadFinal = actividadCruda.trim() || "No especificada"

  const direccionCruda =
    direccionIndicada ??
    datos?.address ??
    datos?.location?.address_normalized ??
    datos?.location?.address_input ??
    ""

  const direccionFinal = formatearDireccion(direccionCruda)

  const viaExpresFinal = viaExpres ?? extraerViaExpres(datos)

  const tituloFinal =
    titulo ??
    (actividadFinal !== "No especificada" &&
    direccionFinal !== "No especificada"
      ? `Habilitación para ${actividadFinal.toLowerCase()} en ${direccionFinal}`
      : actividadFinal !== "No especificada"
        ? `Habilitación para ${actividadFinal.toLowerCase()}`
        : texto?.trim()
          ? `Resultados para: ${texto.trim()}`
          : "Resultados de habilitación")

  const respuestaLimpia =
    typeof datos?.answer === "string" ? limpiarTextoVisible(datos.answer) : ""

  const descripcionFinal =
    descripcion ??
    (respuestaLimpia ||
      `La vía Exprés tiene condiciones oficiales. Para ${actividadFinal.toLowerCase()} en ${direccionFinal} se evalúan los datos normativos, de superficie y de ubicación en CABA.`)

  const avisoFinal =
    textoAviso ??
    extraerAviso(datos) ??
    "Necesitamos verificar superficie, características del local, ubicación y rubro. Si no cumple las condiciones Exprés, GCBA indica que corresponde otro tipo de autorización comercial."

  const handleVolver = onVolver ?? volverAConsulta

  return (
    <div className="w-full max-w-full min-w-0">
      {handleVolver && (
        <div className="mb-3">
          <button
            type="button"
            onClick={handleVolver}
            className="inline-flex min-h-10 cursor-pointer items-center gap-1.5 rounded-xl bg-[#EDF2F8] px-3.5 py-2 text-xs font-medium text-[#2A3F54] transition-colors hover:bg-[#E1E9F3]"
          >
            {textoVolver}
          </button>
        </div>
      )}

      <section className="w-full max-w-full min-w-0 rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm sm:p-7">
        <p className="text-[11px] font-bold uppercase tracking-[0.12em] text-[#3B5BDB]">
          {eyebrow}
        </p>

        <h1 className="mt-1.5 break-words text-xl font-bold tracking-tight text-[#0F172A] sm:text-[32px] sm:leading-tight">
          <TextoCambioTypewriter texto={tituloFinal} clave={claveConsulta} />
        </h1>

        <p className="mt-2 break-words text-sm leading-relaxed text-[#526071] sm:mt-2.5">
          <TextoCambioTypewriter
            texto={descripcionFinal}
            clave={`${claveConsulta}-desc`}
            velocidadEscribirMs={10}
            velocidadBorrarMs={5}
          />
        </p>

        <div className="mt-4 grid grid-cols-1 gap-3 sm:mt-6 sm:gap-3.5 md:grid-cols-3">
          <div className="min-w-0 rounded-xl border border-slate-200/90 bg-white px-3.5 py-3 sm:px-4 sm:py-3.5">
            <p className="text-[10px] font-bold uppercase tracking-[0.08em] text-[#526071]">
              ACTIVIDAD CONSULTADA
            </p>
            <p className="mt-1.5 break-words text-sm font-bold text-[#0F172A] sm:text-base">
              <TextoCambioTypewriter
                texto={actividadFinal}
                clave={`${claveConsulta}-act`}
              />
            </p>
          </div>

          <div className="min-w-0 rounded-xl border border-slate-200/90 bg-white px-3.5 py-3 sm:px-4 sm:py-3.5">
            <p className="text-[10px] font-bold uppercase tracking-[0.08em] text-[#526071]">
              DIRECCIÓN INDICADA
            </p>
            <p className="mt-1.5 break-words text-sm font-bold text-[#0F172A] sm:text-base">
              <TextoCambioTypewriter
                texto={direccionFinal}
                clave={`${claveConsulta}-dir`}
              />
            </p>
          </div>

          <div className="min-w-0 rounded-xl border border-slate-200/90 bg-white px-3.5 py-3 sm:px-4 sm:py-3.5">
            <p className="text-[10px] font-bold uppercase tracking-[0.08em] text-[#526071]">
              VÍA EXPRÉS
            </p>
            <p className="mt-1.5 break-words text-sm font-bold text-[#0F172A] sm:text-base">
              <TextoCambioTypewriter
                texto={viaExpresFinal}
                clave={`${claveConsulta}-expres`}
              />
            </p>
          </div>
        </div>

        <div className="mt-4 min-w-0 rounded-xl border border-[#F3DEC0] bg-[#FDF6EB] px-4 py-3.5 sm:mt-5">
          <p className="break-words text-[10px] font-bold uppercase tracking-[0.08em] text-[#9A5B13]">
            {tituloAviso}
          </p>
          <p className="mt-1 break-words text-xs leading-relaxed text-[#5C4B35] sm:text-sm">
            <TextoCambioTypewriter
              texto={avisoFinal}
              clave={`${claveConsulta}-aviso`}
              velocidadEscribirMs={9}
              velocidadBorrarMs={4}
            />
          </p>
        </div>
      </section>
    </div>
  )
}