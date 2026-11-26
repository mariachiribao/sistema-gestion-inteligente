"use client"

import { useState } from "react"
import type { DocumentoVista } from "../types"

const ETIQUETAS: Record<string, string> = {
  nombre: "Nombre",
  apellido: "Apellido",
  numero: "Número",
  cuit: "CUIT",
  actividades: "Actividades",
  fecha_emision: "Fecha de emisión",
  locador: "Locador",
  locatario: "Locatario",
  domicilio: "Domicilio del inmueble",
  superficie_m2: "Superficie (m²)",
  fecha_inicio: "Inicio",
  fecha_fin: "Fin",
  menciona_entrepiso: "Menciona entrepiso",
  destino: "Destino",
  prohibe_actividad: "¿Prohíbe la actividad?",
  cita: "Cita",
}

// Campos que la persona puede corregir si la IA leyó mal (el backend acepta los mismos).
const CORREGIBLES: Record<string, string[]> = {
  dni: ["nombre", "apellido", "numero"],
  constancia: ["cuit", "nombre"],
  contrato: ["locatario", "domicilio", "superficie_m2", "fecha_inicio", "fecha_fin", "menciona_entrepiso"],
  reglamento: ["prohibe_actividad"],
}

function mostrar(valor: unknown): string {
  if (valor === null || valor === undefined || valor === "") return "—"
  if (typeof valor === "boolean") return valor ? "Sí" : "No"
  if (Array.isArray(valor)) return valor.join(" · ")
  return String(valor)
}

/**
 * Carga de un documento del kit y vista "Esto leyó la IA": la persona confirma o corrige cada
 * campo. Lo confirmado es lo que usan las reglas. La IA lee, no verifica autenticidad.
 */
export function DocumentoCarga({
  slot,
  titulo,
  doc,
  deshabilitado,
  onSubir,
  onQuitar,
  onConfirmar,
}: {
  slot: string
  titulo: string
  doc?: DocumentoVista
  deshabilitado?: boolean
  onSubir: (archivo: File) => Promise<boolean>
  onQuitar: () => Promise<boolean>
  onConfirmar: (correcciones: Record<string, unknown>) => Promise<boolean>
}) {
  const [editando, setEditando] = useState<Record<string, string>>({})
  const corregibles = CORREGIBLES[slot] ?? []

  if (!doc) {
    return (
      <div className="rounded-xl border border-dashed border-slate-300 bg-white p-4">
        <p className="text-sm font-semibold text-slate-900">{titulo}</p>
        <p className="mt-1 text-xs text-slate-600">Cargá el archivo del kit de muestra (PDF). No subas documentos reales.</p>
        <input
          type="file"
          accept="application/pdf,image/png,image/jpeg"
          disabled={deshabilitado}
          aria-label={`Cargar ${titulo}`}
          onChange={(e) => {
            const archivo = e.target.files?.[0]
            if (archivo) void onSubir(archivo)
            e.target.value = ""
          }}
          className="mt-3 block w-full text-xs file:mr-3 file:rounded-lg file:border-0 file:bg-[#2F4894] file:px-3 file:py-2 file:text-xs file:font-semibold file:text-white"
        />
      </div>
    )
  }

  const valores = { ...doc.read_by_ai, ...doc.corrections }

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-semibold text-slate-900">{titulo}</p>
        <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${doc.confirmed ? "bg-emerald-100 text-emerald-800" : "bg-sky-100 text-sky-900"}`}>
          {doc.confirmed ? "Confirmado" : "Confirmá lo que leyó la IA"}
        </span>
      </div>
      <p className="mt-1 text-[11px] text-slate-500">
        Esto leyó la IA{doc.cached ? " (lectura guardada de este mismo archivo)" : ""}. Verifica legibilidad y consistencia, no autenticidad.
        {doc.legible === false && " El documento no se pudo leer bien."}
      </p>

      <dl className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
        {Object.entries(valores)
          .filter(([k]) => k in ETIQUETAS)
          .map(([campo, valor]) => {
            const corregido = campo in doc.corrections
            const ilegible = doc.unreadable_fields.includes(campo)
            return (
              <div key={campo} className="rounded-lg bg-slate-50 px-3 py-2">
                <dt className="text-[10px] font-bold uppercase tracking-wide text-slate-500">
                  {ETIQUETAS[campo]}
                  {corregido && <span className="ml-1 text-sky-700">· corregido por vos</span>}
                  {ilegible && <span className="ml-1 text-amber-700">· ilegible</span>}
                </dt>
                {!doc.confirmed && corregibles.includes(campo) ? (
                  <input
                    className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1 text-sm"
                    defaultValue={mostrar(valor) === "—" ? "" : typeof valor === "boolean" ? (valor ? "sí" : "no") : String(valor)}
                    aria-label={`Corregir ${ETIQUETAS[campo]}`}
                    onChange={(e) => setEditando((prev) => ({ ...prev, [campo]: e.target.value }))}
                  />
                ) : (
                  <dd className="mt-0.5 text-sm font-medium text-slate-900">{mostrar(valor)}</dd>
                )}
              </div>
            )
          })}
      </dl>

      {doc.address_check && (
        <p className="mt-2 text-xs text-slate-600">
          Dirección del documento ubicada por USIG: {doc.address_check.normalized ?? "sin resultado"}
          {doc.address_check.smp ? ` · SMP ${doc.address_check.smp}` : ""}
        </p>
      )}

      <div className="mt-3 flex flex-wrap gap-2">
        {!doc.confirmed && (
          <button
            type="button"
            disabled={deshabilitado}
            onClick={() => {
              const correcciones: Record<string, unknown> = {}
              for (const [campo, texto] of Object.entries(editando)) {
                const original = valores[campo]
                if (campo === "superficie_m2") correcciones[campo] = Number(texto.replace(",", "."))
                else if (campo === "menciona_entrepiso") correcciones[campo] = /^s[ií]/i.test(texto.trim())
                else if (String(original ?? "") !== texto) correcciones[campo] = texto
              }
              void onConfirmar(correcciones).then((ok) => ok && setEditando({}))
            }}
            className="rounded-lg bg-[#2F4894] px-3 py-2 text-xs font-semibold text-white hover:bg-[#243875] disabled:opacity-50 cursor-pointer"
          >
            {Object.keys(editando).length ? "Guardar correcciones y confirmar" : "Confirmar lo leído"}
          </button>
        )}
        <button
          type="button"
          disabled={deshabilitado}
          onClick={() => void onQuitar()}
          className="rounded-lg px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-50 cursor-pointer"
        >
          Quitar y cargar otro
        </button>
      </div>
    </div>
  )
}
