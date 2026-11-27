"use client"

import React from "react"
import { Boton } from "../../../components/Boton"

export type ConsultaErrorVariant =
  | "datos_incompletos"
  | "actividad_poco_especifica"
  | "campo_vacio"
  | "sin_datos_territoriales"
  | "sin_resultados"
  | "error_temporal"
  | "fuera_de_alcance"

export type ConsultaErrorInput =
  | string
  | {
      code?: string
      status?: number
      message?: string
    }
  | null
  | undefined

type VariantConfig = {
  eyebrow: string
  title: string
  description: string
  ctaLabel: string
  cardClass: string
  eyebrowClass: string
  actionType: "focus_input" | "retry" | "reset"
}

const VARIANTS: Record<ConsultaErrorVariant, VariantConfig> = {
  datos_incompletos: {
    eyebrow: "INFORMACIÓN INCOMPLETA",
    title: "Necesitamos algunos datos del local.",
    description:
      "Falta comprobar superficie, accesibilidad, entrepisos y condiciones de ubicación. Sin esos datos, no podemos confirmar la vía Exprés.",
    ctaLabel: "Completar datos",
    cardClass: "bg-[#FFFDF2] border-[#F3E6B3]",
    eyebrowClass: "text-[#8A5A00]",
    actionType: "focus_input",
  },
  actividad_poco_especifica: {
    eyebrow: "NECESITAMOS MÁS INFORMACIÓN",
    title: "¿Qué actividad querés realizar?",
    description:
      "Tu consulta no indica una actividad concreta. Contanos qué tipo de negocio querés abrir para poder orientarte.",
    ctaLabel: "Corregir actividad",
    cardClass: "bg-[#FFFDF2] border-[#F3E6B3]",
    eyebrowClass: "text-[#8A5A00]",
    actionType: "focus_input",
  },
  campo_vacio: {
    eyebrow: "COMPLETÁ EL CAMPO PARA CONTINUAR",
    title: "Contanos qué querés hacer.",
    description:
      'Escribí una actividad, por ejemplo: "Quiero abrir una cafetería". También podés indicar la ubicación.',
    ctaLabel: "Completar datos",
    cardClass: "bg-[#FFF5F5] border-[#F5D0D0]",
    eyebrowClass: "text-[#B42318]",
    actionType: "focus_input",
  },
  sin_datos_territoriales: {
    eyebrow: "INFORMACIÓN TERRITORIAL NO DISPONIBLE",
    title: "No hay datos del inmueble para mostrar.",
    description:
      "La parcela y el uso permitido no están verificados. La falta de datos no significa que la actividad esté prohibida.",
    ctaLabel: "Corregir dirección",
    cardClass: "bg-[#F4F8FC] border-[#D6E4F0]",
    eyebrowClass: "text-[#1D4ED8]",
    actionType: "focus_input",
  },
  sin_resultados: {
    eyebrow: "INFORMACIÓN NO ENCONTRADA",
    title: "No encontramos una orientación para esta consulta.",
    description:
      "Probá describiendo la actividad con otras palabras. La ausencia de resultados no significa que la actividad esté prohibida.",
    ctaLabel: "Reformular consulta",
    cardClass: "bg-[#F4F8FC] border-[#D6E4F0]",
    eyebrowClass: "text-[#1D4ED8]",
    actionType: "focus_input",
  },
  error_temporal: {
    eyebrow: "ERROR TEMPORAL",
    title: "No pudimos cargar los datos en este momento.",
    description:
      "La consulta no se completó. Podés intentar de nuevo; no mostramos información parcial como si estuviera verificada.",
    ctaLabel: "Volver a intentar",
    cardClass: "bg-[#FFF5F5] border-[#F5D0D0]",
    eyebrowClass: "text-[#B42318]",
    actionType: "retry",
  },
  fuera_de_alcance: {
    eyebrow: "CONSULTA FUERA DE ALCANCE",
    title: "No podemos responder esta consulta desde este servicio.",
    description:
      "TADiA orienta sobre actividades económicas en CABA. Reformulá tu pregunta o acudí al servicio oficial correspondiente.",
    ctaLabel: "Reformular consulta",
    cardClass: "bg-[#FFF5F5] border-[#F5D0D0]",
    eyebrowClass: "text-[#B42318]",
    actionType: "reset",
  },
}

export function resolveErrorVariant(error: ConsultaErrorInput): ConsultaErrorVariant {
  if (!error) return "error_temporal"

  const rawCode =
    typeof error === "string" ? "" : (error.code ?? "").toLowerCase()
  const status = typeof error === "string" ? undefined : error.status
  const msg = (
    typeof error === "string" ? error : error.message ?? ""
  ).toLowerCase()

  if (
    rawCode.includes("empty") ||
    rawCode.includes("campo_vacio") ||
    msg.includes("ingresá qué actividad") ||
    msg.includes("completá el campo") ||
    msg.includes("vacía")
  ) {
    return "campo_vacio"
  }

  if (
    rawCode.includes("incomplete") ||
    rawCode.includes("missing_data") ||
    rawCode.includes("surface") ||
    msg.includes("superficie") ||
    msg.includes("datos del local") ||
    msg.includes("incompleta")
  ) {
    return "datos_incompletos"
  }

  if (
    rawCode.includes("ambiguous") ||
    rawCode.includes("vague_activity") ||
    msg.includes("actividad concreta") ||
    msg.includes("no pudimos identificar la actividad") ||
    msg.includes("qué actividad querés")
  ) {
    return "actividad_poco_especifica"
  }

  if (
    status === 404 ||
    rawCode.includes("address_not_found") ||
    rawCode.includes("parcel") ||
    msg.includes("identificar la dirección") ||
    msg.includes("inmueble") ||
    msg.includes("parcela")
  ) {
    return "sin_datos_territoriales"
  }

  if (
    status === 422 ||
    rawCode.includes("no_results") ||
    rawCode.includes("not_found") ||
    msg.includes("no encontramos una orientación") ||
    msg.includes("no se puede interpretar")
  ) {
    return "sin_resultados"
  }

  if (
    rawCode.includes("out_of_scope") ||
    msg.includes("fuera de alcance") ||
    msg.includes("fuera de caba") ||
    msg.includes("provincia de buenos aires")
  ) {
    return "fuera_de_alcance"
  }

  if (
    status === 429 ||
    status === 502 ||
    status === 503 ||
    status === 504 ||
    rawCode.includes("timeout") ||
    rawCode.includes("unavailable") ||
    msg.includes("mucha demanda") ||
    msg.includes("no está disponible") ||
    msg.includes("no pudimos cargar")
  ) {
    return "error_temporal"
  }

  return "error_temporal"
}

export function QueryErrorCard({
  error,
  variant,
  onFocusInput,
  onRetry,
  onReset,
  className = "",
}: {
  error: ConsultaErrorInput
  variant?: ConsultaErrorVariant
  onFocusInput?: () => void
  onRetry?: () => void
  onReset?: () => void
  className?: string
}) {
  if (!error && !variant) return null

  const resolvedVariant = variant ?? resolveErrorVariant(error)
  const cfg = VARIANTS[resolvedVariant]

  const customMessage =
    typeof error === "string" && error.trim() ? error.trim() : null

  function handleAction() {
    if (cfg.actionType === "retry" && onRetry) {
      onRetry()
      return
    }
    if (cfg.actionType === "reset" && onReset) {
      onReset()
      return
    }
    if (onFocusInput) {
      onFocusInput()
    }
  }

  return (
    <div
      role="alert"
      className={`w-full rounded-xl border p-4 sm:p-5 text-left transition-all ${cfg.cardClass} ${className}`}
    >
      <p
        className={`text-[10px] font-bold uppercase tracking-wider ${cfg.eyebrowClass}`}
      >
        {cfg.eyebrow}
      </p>

      <h3 className="mt-1.5 text-base sm:text-lg font-bold text-[#102A3A] leading-snug">
        {cfg.title}
      </h3>

      <p className="mt-1.5 text-xs sm:text-sm text-[#475569] leading-relaxed">
        {cfg.description}
      </p>

      {customMessage && customMessage !== cfg.description && (
        <p className="mt-1.5 text-xs text-[#64748B]">
          Detalle: {customMessage}
        </p>
      )}

      <div className="mt-4">
        <Boton
          type="button"
          onClick={handleAction}
          className="inline-flex items-center justify-center rounded-md bg-[#2F4894] px-3.5 py-2 text-xs font-semibold text-white shadow-2xs transition-colors hover:bg-[#243875] cursor-pointer"
        >
          {cfg.ctaLabel}
        </Boton>
      </div>
    </div>
  )
}