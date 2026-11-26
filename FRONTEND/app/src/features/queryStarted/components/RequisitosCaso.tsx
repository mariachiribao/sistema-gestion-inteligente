"use client"

import { useConsulta } from "../../consulta/use-consulta"
import {
  FIELD_LABELS,
  sourceById,
  type CaseData,
  type RequirementItem,
} from "../../caso/contract"

const ESTADO: Record<RequirementItem["status"], { texto: string; clase: string }> = {
  required: { texto: "Necesario", clase: "bg-slate-100 text-slate-700" },
  met: { texto: "Cumple", clase: "bg-emerald-100 text-emerald-800" },
  not_met: { texto: "No cumple", clase: "bg-red-100 text-red-800" },
  missing_data: { texto: "Falta un dato", clase: "bg-amber-100 text-amber-900" },
  needs_review: { texto: "A revisar", clase: "bg-amber-100 text-amber-900" },
  self_check: { texto: "Verificá vos", clase: "bg-sky-100 text-sky-900" },
  conditional: { texto: "Si corresponde", clase: "bg-violet-100 text-violet-800" },
  unknown: { texto: "Sin dato", clase: "bg-slate-100 text-slate-600" },
}

/**
 * Frases que la persona puede mandar al chat para declarar un dato del local. El backend las
 * reconoce de forma determinista (app/services/premises_extraction.py) y reevalúa el caso.
 */
const DECLARAR: Record<string, { label: string; mensaje: string }[]> = {
  has_mezzanine: [
    { label: "No tiene entrepiso", mensaje: "El local no tiene entrepiso" },
    { label: "Tiene entrepiso", mensaje: "El local tiene entrepiso" },
  ],
  location_type: [
    { label: "Da a la calle", mensaje: "Es un local a la calle" },
    { label: "Está en una galería", mensaje: "El local está en una galería" },
    { label: "Está en un shopping", mensaje: "El local está en un shopping" },
  ],
  accessibility_compliant: [
    { label: "Es accesible", mensaje: "El local es accesible" },
    { label: "No es accesible", mensaje: "El local no es accesible" },
  ],
}

function Fuente({ caso, id }: { caso: CaseData | null; id?: number | null }) {
  const fuente = sourceById(caso, id)
  if (!fuente) return null
  return (
    <span className="text-[11px] text-slate-500">
      Fuente:{" "}
      {fuente.url ? (
        <a href={fuente.url} target="_blank" rel="noreferrer" className="underline">
          {fuente.name}
        </a>
      ) : (
        fuente.name
      )}
      {fuente.version ? ` (${fuente.version})` : ""}
    </span>
  )
}

function Item({ item, caso }: { item: RequirementItem; caso: CaseData | null }) {
  const estado = ESTADO[item.status] ?? ESTADO.unknown
  return (
    <li className="flex flex-col gap-1 rounded-xl border border-slate-200 bg-white p-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <span className="text-sm font-semibold text-[#0F172A]">
          {item.title}
          {item.is_document && <span className="ml-1.5 text-[10px] font-medium uppercase text-slate-500">documento</span>}
        </span>
        <span className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-semibold ${estado.clase}`}>{estado.texto}</span>
      </div>
      {item.detail && <p className="text-xs text-slate-600">{item.detail}</p>}
      {!item.detail && item.description && <p className="text-xs text-slate-600">{item.description}</p>}
      {item.origin === "declared" && <p className="text-[11px] text-slate-500">Según lo que declaraste.</p>}
      {item.unlocked_by && (
        <p className="text-[11px] text-amber-800">Lo desbloquea: {FIELD_LABELS[item.unlocked_by] ?? item.unlocked_by}</p>
      )}
      <Fuente caso={caso} id={item.source_version_id} />
    </li>
  )
}

/** "Requisitos y documentación de tu caso": tres grupos, con qué dato desbloquea cada pendiente. */
export function RequisitosCaso() {
  const { caso, enviarMensaje, cargando } = useConsulta()
  const req = caso?.case_requirements

  if (!req) {
    return (
      <section className="w-full rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm sm:p-7">
        <p className="text-[11px] font-bold uppercase tracking-[0.12em] text-[#3B5BDB]">REQUISITOS Y DOCUMENTACIÓN DE TU CASO</p>
        <p className="mt-2 text-sm text-slate-600">
          Todavía no hay un trámite evaluado para tu caso. Cuando elijas el rubro y la dirección, acá vas a ver qué necesitás.
        </p>
      </section>
    )
  }

  const pendientesDeclarables = req.pending.filter((p) => DECLARAR[p.field])
  const faltaSuperficie = req.pending.some((p) => p.field === "surface_m2")

  return (
    <section className="w-full rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm sm:p-7" aria-labelledby="titulo-requisitos">
      <p className="text-[11px] font-bold uppercase tracking-[0.12em] text-[#3B5BDB]">02</p>
      <h2 id="titulo-requisitos" className="mt-1 text-xl font-bold text-[#0F172A] sm:text-2xl">Requisitos y documentación de tu caso</h2>
      <p className="mt-1.5 text-sm text-slate-600">
        {req.procedures.map((p) => p.variant_name ?? p.name).join(" · ")}. Lo que es condicional depende de tu local: no lo des por obligatorio ni por descartado.
      </p>

      {(pendientesDeclarables.length > 0 || faltaSuperficie) && (
        <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-3.5">
          <p className="text-xs font-semibold text-amber-900">Faltan datos de tu local para saber si aplica la vía. Contalos en el chat o tocá una opción:</p>
          {faltaSuperficie && <p className="mt-1 text-xs text-amber-900">· Superficie del local en m² (escribila en el chat, por ejemplo &ldquo;tiene 40 m2&rdquo;).</p>}
          <div className="mt-2 flex flex-col gap-2">
            {pendientesDeclarables.map((p) => (
              <div key={p.field} className="flex flex-wrap items-center gap-2">
                <span className="text-xs text-amber-900">{FIELD_LABELS[p.field] ?? p.field}:</span>
                {DECLARAR[p.field].map((o) => (
                  <button
                    key={o.label}
                    type="button"
                    disabled={cargando}
                    onClick={() => void enviarMensaje(o.mensaje)}
                    className="rounded-lg border border-amber-300 bg-white px-2.5 py-1 text-xs font-medium text-amber-900 hover:bg-amber-100 disabled:opacity-50 cursor-pointer"
                  >
                    {o.label}
                  </button>
                ))}
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="mt-5 grid grid-cols-1 gap-5 lg:grid-cols-3">
        <Grupo titulo="Necesitás sí o sí" items={req.required} caso={caso} />
        <Grupo titulo="Depende de tu caso" items={req.conditional} caso={caso} vacio="No hay requisitos condicionales cargados para esta vía." />
        <Grupo titulo="Verificá vos" items={req.self_check} caso={caso} vacio="Ya declaraste todas las condiciones que el sistema no puede verificar." />
      </div>
    </section>
  )
}

function Grupo({ titulo, items, caso, vacio }: { titulo: string; items: RequirementItem[]; caso: CaseData | null; vacio?: string }) {
  return (
    <div className="min-w-0">
      <h3 className="text-xs font-bold uppercase tracking-[0.08em] text-[#526071]">
        {titulo} <span className="text-slate-400">({items.length})</span>
      </h3>
      {items.length === 0 ? (
        <p className="mt-2 text-xs text-slate-500">{vacio ?? "Sin ítems."}</p>
      ) : (
        <ul className="mt-2 flex flex-col gap-2">
          {items.map((item) => (
            <Item key={`${item.kind}-${item.code}`} item={item} caso={caso} />
          ))}
        </ul>
      )}
    </div>
  )
}
