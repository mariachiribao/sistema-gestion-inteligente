"use client"

import { useState } from "react"
import { AnalysisLayers } from "../../mapa/types"
import { MapLoader } from "../../mapa/components/MapLoader"
import { useConsulta } from "../use-consulta"

const CAPAS_OPCIONES: Array<{ key: keyof AnalysisLayers; label: string }> = [
  { key: "parcela", label: "Parcela" },
  { key: "codigoUrbanistico", label: "Código Urbanístico" },
  { key: "usosSuelo", label: "Usos del suelo" },
]

interface MapaProps {
  lat?: number
  lng?: number
  radius?: number
  onRadiusChange?: (radius: number) => void
  onRadiusCommit?: (radius: number) => void
  onLocationClick?: (lat: number, lng: number) => void
  consultaConfirmada?: unknown
  tituloConsulta?: string
  direccionMostrada?: string
  esCompatible?: boolean
  rubroCodigo?: string | number
  rubroNombre?: string
  onVolverAConsulta?: () => void
  height?: string
  compacta?: boolean
  mostrarCapas?: boolean
  bloqueado?: boolean
}

function formatearDireccionMapa(dir: string): string {
  const limpia = dir.trim()
  if (!limpia || limpia.toLowerCase() === "desconocido") return "Desconocido"
  if (limpia === limpia.toLowerCase() || limpia === limpia.toUpperCase()) {
    return limpia
      .toLowerCase()
      .replace(/\bav\b\.?/gi, "Av.")
      .replace(/\bcaba\b/gi, "CABA")
      .replace(/(^|\s)\S/g, (letra) => letra.toUpperCase())
      .replace(/\bCaba\b/g, "CABA")
  }
  return limpia
}

export function Mapa({
  lat,
  lng,
  radius,
  onRadiusChange,
  onRadiusCommit,
  onLocationClick,
  consultaConfirmada,
  tituloConsulta,
  direccionMostrada,
  esCompatible,
  rubroCodigo,
  rubroNombre,
  onVolverAConsulta,
  height = "24rem",
  compacta = false,
  mostrarCapas = true,
  bloqueado = false,
}: MapaProps) {
  const ctx = useConsulta() as any

  const [capas, setCapas] = useState<AnalysisLayers>({
    parcela: true,
    codigoUrbanistico: true,
    usosSuelo: false,
  })

  const datosActivos =
    consultaConfirmada ?? ctx?.consultaConfirmada ?? ctx?.pendiente ?? null

  const latFinal =
    lat ??
    (datosActivos as any)?.location?.latitude ??
    ctx?.punto?.lat ??
    -34.603722

  const lngFinal =
    lng ??
    (datosActivos as any)?.location?.longitude ??
    ctx?.punto?.lng ??
    -58.381592

  const radiusFinal = radius ?? ctx?.radius ?? 0.3

  const handleRadiusChange = bloqueado
    ? () => {}
    : (onRadiusChange ??
      ((nuevoRadio: number) => {
        ctx?.setRadius?.(nuevoRadio)
      }))

  const handleRadiusCommit = bloqueado
    ? () => {}
    : (onRadiusCommit ??
      ((_nuevoRadio: number) => {
        // El radio solo cambia la capa de comercios cercanos; el caso no se reevalúa.
      }))

  const handleLocationClickFinal = bloqueado
    ? undefined
    : (onLocationClick ?? ctx?.onLocationClick)

  const actividadExtraida =
    typeof (datosActivos as any)?.activity === "string"
      ? (datosActivos as any).activity.trim()
      : typeof (datosActivos as any)?.activity?.name === "string"
        ? (datosActivos as any).activity.name.trim()
        : ""

  const rubroNombreFinal =
    rubroNombre?.trim() || actividadExtraida || "Desconocido"

  const codigoExtraido =
    typeof (datosActivos as any)?.activity === "object"
      ? ((datosActivos as any)?.activity?.code ??
        (datosActivos as any)?.activity?.id)
      : undefined

  const rubroCodigoFinal =
    rubroCodigo !== undefined && String(rubroCodigo).trim() !== ""
      ? String(rubroCodigo).trim()
      : codigoExtraido !== undefined && String(codigoExtraido).trim() !== ""
        ? String(codigoExtraido).trim()
        : "Desconocido"

  const direccionCruda =
    direccionMostrada ??
    (datosActivos as any)?.address ??
    (datosActivos as any)?.location?.address_normalized ??
    (datosActivos as any)?.location?.address_input ??
    ctx?.texto ??
    ""

  const direccionFormateada = formatearDireccionMapa(String(direccionCruda))
  const direccionConCaba =
    direccionFormateada === "Desconocido"
      ? "Desconocido"
      : direccionFormateada.toUpperCase().includes("CABA")
        ? direccionFormateada
        : `${direccionFormateada}, CABA`

  const tituloFinal =
    tituloConsulta?.trim() ||
    (actividadExtraida && direccionFormateada !== "Desconocido"
      ? `${actividadExtraida} en ${direccionFormateada}`
      : actividadExtraida ||
        (direccionFormateada !== "Desconocido"
          ? direccionFormateada
          : "Desconocido"))

  // Compatibilidad del Cuadro de Usos 3.3 tal como la evaluó el backend: "sin datos" nunca es "no permitido".
  const compatStatus: string | undefined =
    esCompatible === undefined
      ? (datosActivos as any)?.compatibility?.status
      : esCompatible
        ? "compatible"
        : "not_compatible"
  const ESTADOS: Record<string, { texto: string; clase: string }> = {
    compatible: {
      texto: "Uso permitido (no es una aprobación)",
      clase: "text-emerald-700",
    },
    conditional: {
      texto: "Uso permitido con condiciones",
      clase: "text-amber-700",
    },
    council_review: {
      texto: "Requiere evaluación del Consejo",
      clase: "text-amber-700",
    },
    not_compatible: {
      texto: "Uso no permitido con los datos informados",
      clase: "text-red-700",
    },
    insufficient_data: {
      texto: "Sin datos suficientes para evaluar",
      clase: "text-slate-600",
    },
  }
  const estadoUbicacion = (compatStatus && ESTADOS[compatStatus]) || {
    texto: "Sin evaluar",
    clase: "text-slate-600",
  }

  const handleVolverFinal = onVolverAConsulta ?? ctx?.volverAConsulta ?? (() => {})

  const isTailwindHeightClass =
    typeof height === "string" &&
    (/^h-/.test(height.trim()) || /\bh-/.test(height))

  const sectionClassName = `relative w-full ${
    isTailwindHeightClass ? height : ""
  }`.trim()

  const sectionStyle = isTailwindHeightClass ? undefined : { height }

  return (
    <section className={sectionClassName} style={sectionStyle}>
      <MapLoader
        lat={latFinal}
        lng={lngFinal}
        height={isTailwindHeightClass ? "h-full" : height}
        withPlaces
        radius={radiusFinal}
        onRadiusChange={handleRadiusChange}
        onRadiusCommit={handleRadiusCommit}
        onLocationClick={handleLocationClickFinal}
        bloqueado={bloqueado}
        analysisLayers={capas}
        territoryData={datosActivos}
      />

      {/* Tarjeta flotante izquierda: Tu consulta */}
      <div
        className={
          compacta
            ? "pointer-events-auto absolute left-3 top-3 z-10 max-w-[14.5rem] rounded-lg border border-slate-200/90 bg-white/95 p-2.5 shadow-md backdrop-blur-xs sm:max-w-[16.5rem] sm:p-3"
            : "pointer-events-auto absolute left-2.5 top-2.5 z-10 w-[calc(100vw-4.25rem)] max-w-[16.5rem] rounded-lg border border-slate-200/90 bg-white/95 p-2.5 shadow-md backdrop-blur-xs sm:left-4 sm:top-4 sm:max-w-[19.5rem] sm:rounded-xl sm:p-3.5 md:left-6 md:top-6 md:w-[23rem] md:max-w-[calc(100vw-3rem)] md:p-5 lg:left-[8%] xl:left-[12%]"
        }
      >
        <p className="text-[9px] font-semibold uppercase tracking-wider text-[#035C80] md:text-[10px]">
          Tu consulta
        </p>
        <h1
          className={
            compacta
              ? "mt-0.5 line-clamp-2 text-xs font-bold leading-snug text-slate-900 sm:text-sm"
              : "mt-0.5 text-sm font-bold leading-snug text-slate-900 sm:text-base md:mt-1 md:text-2xl"
          }
        >
          {tituloFinal}
        </h1>

        <div className="mt-1 flex items-center gap-1.5 text-[11px] font-medium text-slate-800 md:mt-2 md:gap-2 md:text-xs">
          <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-slate-900 md:h-2 md:w-2" />
          <span className="truncate">{direccionConCaba}</span>
        </div>

        <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 md:mt-3">
          <span
            className={`text-[10px] font-semibold uppercase tracking-wide md:text-[11px] ${estadoUbicacion.clase}`}
          >
            {estadoUbicacion.texto}
          </span>
          <span
            className="text-[10px] text-slate-400 md:text-[11px]"
            aria-hidden="true"
          >
            ·
          </span>
          <span className="text-[10px] text-slate-600 md:text-[11px]">
            Rubro {rubroCodigoFinal} · {rubroNombreFinal}
          </span>
        </div>

        <button
          type="button"
          onClick={handleVolverFinal}
          className="mt-1.5 inline-flex cursor-pointer items-center gap-1 text-[11px] font-semibold text-[#035C80] hover:underline md:mt-3 md:text-xs"
        >
          ← Volver a la consulta
        </button>
      </div>

      {/* Tarjeta flotante derecha: Capas del análisis */}
      {mostrarCapas && (
        <div
          className={
            compacta
              ? "pointer-events-auto absolute bottom-3 right-3 z-10 w-36 rounded-lg border border-slate-200/90 bg-white/95 p-2.5 shadow-md backdrop-blur-xs sm:w-44"
              : "pointer-events-auto absolute bottom-2.5 right-2.5 z-10 w-38 rounded-lg border border-slate-200/90 bg-white/95 p-2.5 shadow-md backdrop-blur-xs sm:bottom-4 sm:right-4 sm:w-44 sm:p-3 md:bottom-6 md:right-6 md:w-52 md:rounded-xl md:p-3.5"
          }
        >
          <p className="text-[10px] font-bold text-slate-800 md:text-[11px]">
            Capas del análisis
          </p>
          <div className="mt-1.5 flex flex-col gap-1.5 text-[10px] text-slate-700 sm:text-[11px] md:mt-2.5 md:gap-2 md:text-xs">
            {CAPAS_OPCIONES.map(({ key, label }) => (
              <label
                key={key}
                className="flex cursor-pointer select-none items-center gap-1.5 md:gap-2"
              >
                <input
                  type="checkbox"
                  checked={capas[key]}
                  onChange={(e) =>
                    setCapas((prev) => ({ ...prev, [key]: e.target.checked }))
                  }
                  className="h-3 w-3 rounded accent-[#1D3343] md:h-3.5 md:w-3.5"
                />
                <span>{label}</span>
              </label>
            ))}
          </div>
        </div>
      )}
    </section>
  )
}