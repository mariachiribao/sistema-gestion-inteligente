"use client"

import React from "react"
import { useConsulta } from "../../consulta/use-consulta"
import { TextoCambioTypewriter } from "../../../app/component/TextoCambioTypeWriter"
import { Boton } from "../../../components/Boton"
import {
  FIELD_LABELS,
  ORIGIN_LABELS,
  formatFieldValue,
  resumenVia,
  sourceById,
  type ViaTone,
} from "../../caso/contract"
import { SimulacionContext } from "../../simulacion/simulacion-context"

const TONO: Record<ViaTone, { box: string; text: string }> = {
  ok: { box: "border-emerald-200 bg-emerald-50", text: "text-emerald-800" },
  review: { box: "border-amber-200 bg-amber-50", text: "text-amber-900" },
  block: { box: "border-red-200 bg-red-50", text: "text-red-800" },
  pending: { box: "border-slate-200 bg-white", text: "text-[#0F172A]" },
}

const COMPATIBILIDAD: Record<string, string> = {
  compatible: "Uso permitido en la parcela (Cuadro de Usos 3.3)",
  conditional: "Uso permitido con condiciones (Cuadro de Usos 3.3)",
  council_review: "Requiere evaluación del Consejo (Cuadro de Usos 3.3)",
  not_compatible: "El uso no está permitido en la parcela con los datos informados",
  insufficient_data: "No hay datos suficientes para evaluar el uso (no significa que esté prohibido)",
}

function formatearDireccion(dir: string): string {
  const limpia = dir.trim()
  if (!limpia) return "Sin dato"
  return limpia === limpia.toUpperCase()
    ? limpia.toLowerCase().replace(/(^|\s)\S/g, (l) => l.toUpperCase())
    : limpia
}

interface ResultadosHabilitacionProps {
  onIniciarSimulacion?: () => void
}

/** Panel "Resultados": se actualiza con cada turno del chat (mismo caso que el expediente). */
export function ResultadosHabilitacion({ onIniciarSimulacion }: ResultadosHabilitacionProps) {
  const { caso, caseFields, cambios, volverAConsulta, conversationId } = useConsulta()
  const simulacion = React.useContext(SimulacionContext)
  const clave = conversationId ?? "sin-consulta"

  const actividad = caso?.activity?.code ? `${caso.activity.name} (${caso.activity.code})` : "Sin elegir"
  const direccion = formatearDireccion(caso?.location?.address_normalized ?? caso?.location?.address_input ?? "")
  const via = resumenVia(caso)
  const tono = TONO[via.tone]
  const costoFuente = sourceById(caso, via.costo?.source_version_id)
  const compat = caso?.compatibility?.status
  const cambiados = new Set(cambios.map((c) => c.field))

  const titulo = caso?.activity?.code
    ? `Habilitación para ${caso.activity.name?.toLowerCase()} en ${direccion}`
    : "Resultados de tu consulta"

  const declarados = Object.entries(caseFields).filter(([campo]) => campo !== "address" && campo !== "activity_code")

  const handleIniciarSimulacion = () => {
    simulacion?.iniciarSimulacion?.()
    onIniciarSimulacion?.()
  }

  const puedeIniciar = Boolean(onIniciarSimulacion || simulacion?.iniciarSimulacion)
  return (
    <div className="w-full max-w-full min-w-0">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <Boton
          type="button"
          variante="secundario"
          tamanio="compacto"
          onClick={volverAConsulta}
        >
          ← Volver
        </Boton>
        
      </div>

      <section className="w-full max-w-full min-w-0 rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm sm:p-7">
        {/* Cabecera siempre visible con botón de plegado */}
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0 flex-1">
            <p className="type-label-eyebrow uppercase tracking-[0.12em] text-[#3B5BDB]">RESULTADOS</p>
            <h1 className="mt-1.5 break-words type-heading-card tracking-tight text-[#0F172A]">
              <TextoCambioTypewriter texto={titulo} clave={clave} />
            </h1>
            {compat && (
              <p className="mt-2 break-words type-body-secondary text-[#526071]">
                {COMPATIBILIDAD[compat] ?? compat}
                {caso?.compatibility?.selected_mixtura ? ` · Mixtura ${caso.compatibility.selected_mixtura}` : ""}
              </p>
            )}
          </div>
        </div>

        <div className="mt-4 sm:mt-6">
          <div className="grid grid-cols-1 gap-3 sm:gap-3.5 md:grid-cols-3">
            <Tile titulo="ACTIVIDAD CONSULTADA" resaltar={cambiados.has("activity_code")}>{actividad}</Tile>
            <Tile titulo="DIRECCIÓN INDICADA" resaltar={cambiados.has("address")}>
              {direccion}
              {caso?.location?.smp && <span className="block type-body-caption font-normal text-slate-500">SMP {caso.location.smp}</span>}
            </Tile>
            <div className={`min-w-0 rounded-xl border px-3.5 py-3 sm:px-4 sm:py-3.5 ${tono.box}`}>
              <p className="type-label-field uppercase tracking-[0.08em] text-[#526071]">
                {via.code === "DDRR_E" ? "VÍA EXPRÉS" : (via.label || "VÍA DE TRÁMITE").toUpperCase()}
              </p>
              <p className={`mt-1.5 break-words type-heading-section ${tono.text}`}>{via.estado}</p>
              {via.detalle && <p className="mt-1 type-body-caption text-slate-600">{via.detalle}</p>}
              {via.costo ? (
                <p className="mt-1.5 type-body-caption text-slate-600">
                  Costo oficial: <strong>{via.costo.label}</strong>
                  {via.costo.basis ? ` (${via.costo.basis})` : ""}
                  {costoFuente && (
                    <>
                      {" · Fuente: "}
                      {costoFuente.url ? <a className="underline" href={costoFuente.url} target="_blank" rel="noreferrer">{costoFuente.name}</a> : costoFuente.name}
                    </>
                  )}
                </p>
              ) : via.code ? (
                <p className="mt-1.5 type-body-caption text-slate-600">Costo: sin dato en el sistema; consultalo en la fuente oficial.</p>
              ) : null}
            </div>
          </div>

          {declarados.length > 0 && (
            <div className="mt-4">
              <p className="type-label-field uppercase tracking-[0.08em] text-[#526071]">DATOS DE TU LOCAL</p>
              <ul className="mt-2 flex flex-wrap gap-2">
                {declarados.map(([campo, dato]) => (
                  <li
                    key={campo}
                    title={ORIGIN_LABELS[dato.origin]}
                    className={`type-body-caption rounded-lg border px-2.5 py-1 transition-colors duration-700 ${cambiados.has(campo) ? "border-[#3B5BDB] bg-[#EEF2FF]" : "border-slate-200 bg-slate-50"}`}
                  >
                    <span className="text-slate-500">{FIELD_LABELS[campo] ?? campo}: </span>
                    <strong className="font-semibold text-slate-800">{formatFieldValue(campo, dato.value)}</strong>
                    <span className="ml-1 type-label-eyebrow text-slate-400">· {ORIGIN_LABELS[dato.origin]}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {cambios.length > 0 && (
            <p role="status" className="mt-3 type-body-caption text-[#3B5BDB]">
              Actualizado con lo que dijiste:{" "}
              {cambios.map((c) => `${FIELD_LABELS[c.field] ?? c.field} ${formatFieldValue(c.field, c.before)} → ${formatFieldValue(c.field, c.after)}`).join(" · ")}
            </p>
          )}

          <div className="mt-4 min-w-0 rounded-xl border border-[#F3DEC0] bg-[#FDF6EB] px-4 py-3.5 sm:mt-5">
            <p className="type-label-field uppercase tracking-[0.08em] text-[#9A5B13]">IMPORTANTE: NO ES UNA APROBACIÓN</p>
            <p className="mt-1 break-words type-body-secondary text-[#5C4B35]">
              Es una orientación con datos oficiales y lo que declaraste. La autorización se tramita en TAD con miBA nivel 3 y la AGC puede inspeccionar el local.
              {via.tone === "block" && " Si el local no cumple las condiciones de la vía exprés, corresponde otro tipo de trámite (con plano y profesional)."}
            </p>
          </div>

          {puedeIniciar && (
            <div className="mt-5 flex justify-end border-t border-slate-100 pt-4">
              <Boton
                type="button"
                variante="primario"
                onClick={handleIniciarSimulacion}
              >
                Iniciar simulación del Tramite
              </Boton>
            </div>
          )}
        </div>
      </section>
    </div>
  )
}

function Tile({ titulo, resaltar, children }: { titulo: string; resaltar?: boolean; children: React.ReactNode }) {
  return (
    <div className={`min-w-0 rounded-xl border px-3.5 py-3 transition-colors duration-700 sm:px-4 sm:py-3.5 ${resaltar ? "border-[#3B5BDB] bg-[#EEF2FF]" : "border-slate-200/90 bg-white"}`}>
      <p className="type-label-field uppercase tracking-[0.08em] text-[#526071]">{titulo}</p>
      <p className="mt-1.5 break-words type-body-primary font-semibold text-[#0F172A]">{children}</p>
    </div>
  )
}