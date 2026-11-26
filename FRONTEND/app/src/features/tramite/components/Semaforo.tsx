"use client"

import type { EstadoPaso, FuenteRef, Nivel, Observacion } from "../types"

export const NIVEL: Record<Nivel, { texto: string; punto: string; caja: string }> = {
  ok: { texto: "OK", punto: "bg-emerald-500", caja: "border-emerald-200 bg-emerald-50" },
  review: { texto: "A revisar", punto: "bg-amber-400", caja: "border-amber-200 bg-amber-50" },
  block: { texto: "Bloquea", punto: "bg-red-500", caja: "border-red-200 bg-red-50" },
  missing: { texto: "Falta", punto: "bg-slate-400", caja: "border-slate-200 bg-slate-50" },
}

export const ESTADO_PASO: Record<EstadoPaso, { texto: string; clase: string }> = {
  ok: { texto: "Listo", clase: "bg-emerald-100 text-emerald-800" },
  review: { texto: "A revisar", clase: "bg-amber-100 text-amber-900" },
  block: { texto: "Bloquea", clase: "bg-red-100 text-red-800" },
  pending: { texto: "Pendiente", clase: "bg-slate-100 text-slate-700" },
  to_confirm: { texto: "Confirmá lo leído", clase: "bg-sky-100 text-sky-900" },
  info: { texto: "Informativo", clase: "bg-violet-100 text-violet-800" },
  done: { texto: "Hecho", clase: "bg-emerald-100 text-emerald-800" },
}

export function Fuente({ fuente }: { fuente: FuenteRef }) {
  return (
    <span className="text-[11px] text-slate-500">
      Fuente: <strong>{fuente.code}</strong> {fuente.ref}
      {fuente.title ? ` · ${fuente.title}` : ""}
    </span>
  )
}

/** Resultado de una regla: semáforo con motivo, acción y fuente. */
export function ObservacionItem({ o }: { o: Observacion }) {
  const nivel = NIVEL[o.level]
  return (
    <li className={`flex flex-col gap-1 rounded-xl border p-3 ${nivel.caja}`}>
      <div className="flex items-start gap-2">
        <span className={`mt-1 h-2.5 w-2.5 shrink-0 rounded-full ${nivel.punto}`} aria-hidden />
        <p className="text-sm text-slate-900">
          <span className="sr-only">{nivel.texto}: </span>
          {o.reason}
        </p>
      </div>
      {o.action && o.level !== "ok" && <p className="pl-4 text-xs font-medium text-slate-700">Qué hacer: {o.action}</p>}
      {o.cita && <blockquote className="ml-4 border-l-2 border-slate-300 pl-2 text-xs italic text-slate-600">{o.cita}</blockquote>}
      <div className="pl-4">
        <Fuente fuente={o.source} />
        {o.origin === "declared" && <span className="ml-2 text-[11px] text-slate-500">· según lo que declaraste</span>}
      </div>
    </li>
  )
}

export function ListaObservaciones({ items }: { items: Observacion[] }) {
  if (!items.length) return null
  return (
    <ul className="flex flex-col gap-2">
      {items.map((o) => (
        <ObservacionItem key={o.rule_id} o={o} />
      ))}
    </ul>
  )
}
