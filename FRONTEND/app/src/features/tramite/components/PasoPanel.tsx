"use client"

import { useState } from "react"
import { Certificados } from "./Certificados"
import { DocumentoCarga } from "./DocumentoCarga"
import { Fuente, ListaObservaciones, NIVEL } from "./Semaforo"
import type { Expediente, ExpedienteUpdate, PasoFlujo } from "../types"

type Acciones = {
  cargando: boolean
  actualizar: (c: ExpedienteUpdate) => Promise<boolean>
  subir: (slot: string, archivo: File) => Promise<boolean>
  quitar: (slot: string) => Promise<boolean>
  presentar: () => Promise<boolean>
}

const UBICACIONES: [string, string][] = [
  ["ninguna", "A la calle (ninguna de las excluidas)"],
  ["galeria", "Galería"],
  ["centro_comercial", "Centro comercial / shopping"],
  ["paseo_compras", "Paseo de compras"],
  ["mercado", "Mercado"],
  ["patio_gastronomico", "Patio gastronómico"],
  ["estacion_subte", "Estación de subte"],
  ["estacion_tren", "Estación de tren"],
  ["aeropuerto", "Aeropuerto"],
  ["complejo_comercial", "Complejo comercial"],
]

function SiNo({ etiqueta, valor, onCambio, deshabilitado }: { etiqueta: string; valor: unknown; onCambio: (v: boolean) => void; deshabilitado?: boolean }) {
  return (
    <fieldset className="flex flex-wrap items-center gap-2" disabled={deshabilitado}>
      <legend className="mb-1 w-full text-sm font-medium text-slate-800">{etiqueta}</legend>
      {[true, false].map((v) => (
        <button
          key={String(v)}
          type="button"
          aria-pressed={valor === v}
          onClick={() => onCambio(v)}
          className={`rounded-lg border px-3 py-1.5 text-xs font-semibold cursor-pointer ${valor === v ? "border-[#2F4894] bg-[#2F4894] text-white" : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"}`}
        >
          {v ? "Sí" : "No"}
        </button>
      ))}
      {valor === undefined || valor === null ? <span className="text-xs text-slate-500">Sin declarar</span> : null}
    </fieldset>
  )
}

function FormTitular({ exp, acc }: { exp: Expediente; acc: Acciones }) {
  const [h, setH] = useState(exp.holder)
  const persona = exp.kit.persona
  const campo = (k: "nombre" | "apellido" | "dni" | "cuit", label: string) => (
    <label className="flex flex-col gap-1 text-sm text-slate-800">
      {label}
      <input
        value={h[k] ?? ""}
        onChange={(e) => setH({ ...h, [k]: e.target.value })}
        className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
        maxLength={k === "dni" ? 12 : k === "cuit" ? 14 : 120}
        inputMode={k === "dni" || k === "cuit" ? "numeric" : undefined}
      />
    </label>
  )
  return (
    <div className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4">
      <p className="text-sm font-semibold text-slate-900">Datos del titular</p>
      <p className="text-xs text-amber-800">Usá los datos de la persona de muestra del kit, no los tuyos.</p>
      <fieldset className="flex gap-2">
        <legend className="mb-1 text-sm text-slate-800">El titular es</legend>
        {(["humana", "juridica"] as const).map((k) => (
          <button key={k} type="button" aria-pressed={h.kind === k} onClick={() => setH({ ...h, kind: k })}
            className={`rounded-lg border px-3 py-1.5 text-xs font-semibold cursor-pointer ${h.kind === k ? "border-[#2F4894] bg-[#2F4894] text-white" : "border-slate-300 bg-white"}`}>
            {k === "humana" ? "Persona humana" : "Persona jurídica"}
          </button>
        ))}
      </fieldset>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {campo("nombre", "Nombre")}
        {campo("apellido", "Apellido")}
        {campo("dni", "DNI")}
        {campo("cuit", "CUIT")}
      </div>
      <div className="flex flex-wrap gap-2">
        <button type="button" disabled={acc.cargando} onClick={() => void acc.actualizar({ holder: h })}
          className="rounded-lg bg-[#2F4894] px-3 py-2 text-xs font-semibold text-white disabled:opacity-50 cursor-pointer">
          Guardar titular
        </button>
        {persona?.nombre && (
          <button type="button" onClick={() => setH({ kind: "humana", nombre: persona.nombre, apellido: persona.apellido, dni: persona.dni, cuit: persona.cuit })}
            className="rounded-lg px-3 py-2 text-xs font-semibold text-[#2F4894] hover:bg-slate-100 cursor-pointer">
            Completar con la persona de muestra
          </button>
        )}
      </div>
    </div>
  )
}

function FormLocal({ exp, acc }: { exp: Expediente; acc: Acciones }) {
  const f = exp.case_fields
  const [superficie, setSuperficie] = useState(f.surface_m2 != null ? String(f.surface_m2) : "")
  const declarar = (premises: Record<string, unknown>) => void acc.actualizar({ premises })
  const bloqueado = acc.cargando || Boolean(exp.submission)
  return (
    <div className="flex flex-col gap-4 rounded-xl border border-slate-200 bg-white p-4">
      <p className="text-sm font-semibold text-slate-900">Datos del local (los mismos que ve el chat y el panel)</p>
      <label className="flex flex-col gap-1 text-sm text-slate-800">
        Superficie cubierta (m²)
        <span className="flex gap-2">
          <input value={superficie} onChange={(e) => setSuperficie(e.target.value)} inputMode="decimal"
            className="w-32 rounded-lg border border-slate-300 px-3 py-2 text-sm" />
          <button type="button" disabled={bloqueado || !(Number(superficie.replace(",", ".")) > 0)}
            onClick={() => void acc.actualizar({ surface_m2: Number(superficie.replace(",", ".")) })}
            className="rounded-lg bg-[#2F4894] px-3 py-2 text-xs font-semibold text-white disabled:opacity-50 cursor-pointer">
            Guardar
          </button>
        </span>
      </label>
      <SiNo etiqueta="¿Tiene entrepiso?" valor={f.has_mezzanine} deshabilitado={bloqueado} onCambio={(v) => declarar({ has_mezzanine: v })} />
      <label className="flex flex-col gap-1 text-sm text-slate-800">
        ¿Dónde está el local?
        <select value={String(f.location_type ?? "")} disabled={bloqueado} onChange={(e) => e.target.value && declarar({ location_type: e.target.value })}
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm">
          <option value="">Sin declarar</option>
          {UBICACIONES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      </label>
      <SiNo etiqueta="¿Cumple las condiciones de accesibilidad?" valor={f.accessibility_compliant} deshabilitado={bloqueado} onCambio={(v) => declarar({ accessibility_compliant: v })} />
      <SiNo etiqueta="¿Vas a vender explosivos, inflamables o medicamentos sin envasar?" valor={f.sells_excluded_products} deshabilitado={bloqueado} onCambio={(v) => declarar({ sells_excluded_products: v })} />
      <SiNo etiqueta="¿La actividad tiene un régimen específico que la excluya?" valor={f.requires_specific_regime} deshabilitado={bloqueado} onCambio={(v) => declarar({ requires_specific_regime: v })} />
    </div>
  )
}

/** Contenido de un paso del flujo: descripción, fuentes, formularios/documentos y su semáforo. */
export function PasoPanel({ exp, paso, acc }: { exp: Expediente; paso: PasoFlujo; acc: Acciones }) {
  const estado = exp.review.steps[paso.id]
  const observaciones = exp.review.observations.filter((o) => paso.rules.includes(o.rule_id))
  const bloqueado = acc.cargando || Boolean(exp.submission)
  const esPH = exp.case_fields.is_ph === true

  return (
    <article className="flex flex-col gap-4" aria-labelledby={`paso-${paso.id}`}>
      <header>
        <p className="text-[11px] font-bold uppercase tracking-[0.12em] text-[#3B5BDB]">
          Paso {paso.id}{paso.corpus_steps.length ? ` · guía: paso ${paso.corpus_steps.join(", ")}` : ""}
        </p>
        <h2 id={`paso-${paso.id}`} className="mt-1 text-xl font-bold text-slate-900 sm:text-2xl">{paso.title}</h2>
        <p className="mt-1.5 text-sm text-slate-600">{paso.description}</p>
        <div className="mt-1.5 flex flex-col">{paso.sources.map((f) => <Fuente key={`${f.code}${f.ref}`} fuente={{ ...f, title: exp.flow.sources[f.code]?.title }} />)}</div>
        {paso.url && <a href={paso.url} target="_blank" rel="noreferrer" className="mt-1 inline-block text-xs font-semibold text-[#2F4894] underline">Sitio oficial</a>}
      </header>

      {paso.id === "A1" && <FormTitular exp={exp} acc={acc} />}
      {paso.id === "A4" && (
        <SiNo etiqueta="¿El inmueble es una propiedad horizontal (PH)?" valor={exp.case_fields.is_ph} deshabilitado={bloqueado}
          onCambio={(v) => void acc.actualizar({ premises: { is_ph: v } })} />
      )}
      {paso.documents
        .filter((slot) => slot !== "reglamento" || esPH)
        .map((slot) => (
          <DocumentoCarga
            key={slot}
            slot={slot}
            titulo={exp.flow.documents[slot]?.title ?? slot}
            doc={exp.documents[slot]}
            deshabilitado={bloqueado}
            onSubir={(archivo) => acc.subir(slot, archivo)}
            onQuitar={() => acc.quitar(slot)}
            onConfirmar={(corrections) => acc.actualizar({ documents: { [slot]: { corrections, confirm: true } } })}
          />
        ))}
      {paso.id === "B1" && (
        <p className="rounded-xl border border-slate-200 bg-white p-4 text-sm text-slate-800">
          {exp.case.location?.address_normalized} · SMP {exp.case.location?.smp} (verificado en el diagnóstico con USIG y el catastro).
        </p>
      )}
      {paso.id === "B2" && (
        <p className="rounded-xl border border-slate-200 bg-white p-4 text-sm text-slate-800">
          {exp.holder.nombre} {exp.holder.apellido} · DNI {exp.holder.dni ?? "—"} · CUIT {exp.holder.cuit ?? "—"}. Se edita en el paso A1.
        </p>
      )}
      {paso.id === "B3" && <FormLocal exp={exp} acc={acc} />}
      {paso.id === "B4" && (
        <div className="flex flex-col gap-2 rounded-xl border border-slate-200 bg-white p-4">
          <p className="text-sm font-semibold text-slate-900">Declaraciones juradas (simuladas)</p>
          <p className="text-xs text-slate-600">Si tenés dudas sobre alguna, preguntale al asistente.</p>
          {Object.entries(exp.declarations).filter(([, d]) => d.required).map(([code, d]) => (
            <label key={code} className="flex items-start gap-2 text-sm text-slate-800">
              <input type="checkbox" className="mt-1" checked={Boolean(d.accepted_at)} disabled={bloqueado}
                onChange={(e) => void acc.actualizar({ declarations: { [code]: e.target.checked } })} />
              <span>
                {d.text}
                <span className="block"><Fuente fuente={d.source} /></span>
              </span>
            </label>
          ))}
        </div>
      )}
      {paso.id === "B5" && (
        <div className="flex flex-col gap-3">
          <p className="rounded-xl border border-sky-200 bg-sky-50 p-3 text-xs text-sky-900">{exp.notices.verification}</p>
          <div className="flex flex-wrap gap-2 text-xs">
            {(["block", "missing", "review"] as const).map((n) => (
              <span key={n} className={`rounded-full border px-2.5 py-1 ${NIVEL[n].caja}`}>
                {NIVEL[n].texto}: {exp.review.observations.filter((o) => o.level === n).length}
              </span>
            ))}
            {exp.review.unconfirmed_documents.length > 0 && (
              <span className="rounded-full border border-sky-200 bg-sky-50 px-2.5 py-1">Documentos sin confirmar: {exp.review.unconfirmed_documents.length}</span>
            )}
          </div>
          <ListaObservaciones items={exp.review.observations.filter((o) => o.level !== "ok")} />
          {exp.review.ready_to_submit && <p className="text-sm font-semibold text-emerald-800">Listo para presentar (simulación).</p>}
        </div>
      )}
      {paso.id === "B6" && (
        exp.submission ? (
          <Certificados expediente={exp} />
        ) : (
          <div className="flex flex-col gap-2 rounded-xl border border-slate-200 bg-white p-4">
            <p className="text-sm text-slate-800">
              Al presentar se generan versiones simuladas del Certificado de Aptitud Ambiental, del Certificado de Autorización y de la oblea con QR, todas marcadas como SIMULACIÓN.
            </p>
            <button type="button" disabled={!exp.review.ready_to_submit || acc.cargando} onClick={() => void acc.presentar()}
              className="w-fit rounded-lg bg-[#0D2B45] px-4 py-2 text-sm font-semibold text-white disabled:opacity-50 cursor-pointer">
              Presentar (simulación)
            </button>
            {!exp.review.ready_to_submit && <p className="text-xs text-slate-600">Resolvé lo que bloquea o falta en la pre-revisión (paso B5).</p>}
          </div>
        )
      )}
      {paso.mode === "checklist" && (
        <label className="flex items-center gap-2 rounded-xl border border-slate-200 bg-white p-4 text-sm text-slate-800">
          <input type="checkbox" checked={Boolean(exp.stage_acks[paso.id])} disabled={acc.cargando || !exp.submission}
            onChange={(e) => void acc.actualizar({ stage_acks: { [paso.id]: e.target.checked } })} />
          {exp.submission ? "Lo tengo en cuenta / ya lo hice" : "Se habilita después de presentar (simulación)."}
        </label>
      )}

      {paso.id !== "B5" && observaciones.length > 0 && (
        <section aria-label="Resultado de las verificaciones de este paso">
          <h3 className="mb-2 text-xs font-bold uppercase tracking-[0.08em] text-slate-500">Verificaciones ({estado?.status})</h3>
          <ListaObservaciones items={observaciones} />
        </section>
      )}
    </article>
  )
}
