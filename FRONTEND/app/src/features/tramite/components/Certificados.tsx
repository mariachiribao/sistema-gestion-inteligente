"use client"

import { useEffect, useState } from "react"
import QRCode from "qrcode"
import type { Expediente } from "../types"

const MARCA = "SIMULACIÓN — sin validez oficial"

/**
 * Certificados simulados y "Carpeta lista para TAD" para imprimir o guardar como PDF.
 * Sin logos ni formato del GCBA. El QR codifica solo el texto de simulación (ningún sitio oficial).
 */
export function Certificados({ expediente }: { expediente: Expediente }) {
  const sub = expediente.submission
  const [qr, setQr] = useState<string | null>(null)

  useEffect(() => {
    if (!sub) return
    let activo = true
    QRCode.toDataURL(sub.certificates.oblea_qr_payload, { margin: 1, width: 160 })
      .then((url) => activo && setQr(url))
      .catch(() => activo && setQr(null))
    return () => {
      activo = false
    }
  }, [sub])

  if (!sub) return null
  const fecha = new Date(sub.submitted_at).toLocaleString("es-AR")
  const flujo = expediente.flow
  const observaciones = expediente.review.observations.filter((o) => o.level !== "ok")

  return (
    <section className="print-area flex flex-col gap-4">
      <div className="no-print flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-slate-700">Podés imprimir la carpeta o guardarla como PDF desde el diálogo de impresión.</p>
        <button type="button" onClick={() => window.print()} className="rounded-lg bg-[#0D2B45] px-4 py-2 text-sm font-semibold text-white cursor-pointer">
          Imprimir / guardar PDF
        </button>
      </div>

      {[sub.certificates.caa, sub.certificates.autorizacion].map((c) => (
        <article key={c.number} className="certificado relative overflow-hidden rounded-2xl border-2 border-dashed border-red-400 bg-white p-6">
          <p aria-hidden className="pointer-events-none absolute inset-0 flex items-center justify-center -rotate-12 text-4xl font-black text-red-200/70">
            {MARCA}
          </p>
          <div className="relative">
            <p className="text-xs font-bold uppercase tracking-wider text-red-700">{MARCA}</p>
            <h3 className="mt-1 text-xl font-bold text-slate-900">{c.title}</h3>
            <p className="mt-1 text-sm text-slate-700">N° {c.number} · {fecha}</p>
            <p className="mt-2 text-sm text-slate-700">
              Titular: {expediente.holder.nombre} {expediente.holder.apellido} · Rubro {expediente.case.activity?.code}{" "}
              {expediente.case.activity?.name}
            </p>
            <p className="text-sm text-slate-700">
              Local: {expediente.case.location?.address_normalized} · SMP {expediente.case.location?.smp}
            </p>
            <p className="mt-2 text-xs text-slate-500">
              Ensayo generado por TADiA. No lo emite el Gobierno de la Ciudad ni la AGC y no autoriza el funcionamiento.
            </p>
          </div>
        </article>
      ))}

      <article className="certificado relative rounded-2xl border-2 border-dashed border-red-400 bg-white p-6">
        <p className="text-xs font-bold uppercase tracking-wider text-red-700">{MARCA}</p>
        <h3 className="mt-1 text-xl font-bold text-slate-900">Oblea con código QR (simulada)</h3>
        <div className="mt-3 flex items-center gap-4">
          {qr ? <img src={qr} alt="Código QR de la oblea simulada (contiene solo el texto de simulación)" width={160} height={160} /> : null}
          <p className="text-sm text-slate-700">{sub.certificates.oblea_qr_payload}</p>
        </div>
      </article>

      <article className="certificado rounded-2xl border border-slate-300 bg-white p-6">
        <p className="text-xs font-bold uppercase tracking-wider text-red-700">{MARCA}</p>
        <h3 className="mt-1 text-xl font-bold text-slate-900">Carpeta lista para TAD</h3>
        <p className="mt-1 text-sm text-slate-700">
          Datos revisados para cargar en el trámite real &ldquo;Habilitación de actividad económica exprés&rdquo; (TAD N° {flujo.tad_tramite}). Costo:{" "}
          {flujo.cost.label} ({flujo.cost.basis.replace(/\.$/, "")}; {flujo.cost.source.code}).
        </p>
        <h4 className="mt-4 text-sm font-bold text-slate-900">Datos</h4>
        <ul className="mt-1 text-sm text-slate-700">
          <li>Titular: {expediente.holder.nombre} {expediente.holder.apellido} · DNI {expediente.holder.dni} · CUIT {expediente.holder.cuit}</li>
          <li>Ubicación: {expediente.case.location?.address_normalized} · SMP {expediente.case.location?.smp}</li>
          <li>Rubro: {expediente.case.activity?.code} {expediente.case.activity?.name}</li>
          <li>Superficie declarada: {String(expediente.case_fields.surface_m2 ?? "sin dato")} m²</li>
        </ul>
        <h4 className="mt-4 text-sm font-bold text-slate-900">Documentos revisados</h4>
        <ul className="mt-1 text-sm text-slate-700">
          {Object.entries(expediente.documents).map(([slot, d]) => (
            <li key={slot}>{d.title}: {d.confirmed ? "confirmado" : "sin confirmar"}</li>
          ))}
        </ul>
        {observaciones.length > 0 && (
          <>
            <h4 className="mt-4 text-sm font-bold text-slate-900">Puntos a revisar antes del trámite real</h4>
            <ul className="mt-1 list-disc pl-5 text-sm text-slate-700">
              {observaciones.map((o) => (
                <li key={o.rule_id}>{o.reason} ({o.source.code} {o.source.ref})</li>
              ))}
            </ul>
          </>
        )}
        <h4 className="mt-4 text-sm font-bold text-slate-900">Después de la autorización</h4>
        <ul className="mt-1 list-disc pl-5 text-sm text-slate-700">
          {flujo.steps.filter((s) => s.stage === "C").map((s) => (
            <li key={s.id}>{s.title} ({s.sources.map((f) => `${f.code} ${f.ref}`).join("; ")})</li>
          ))}
        </ul>
        <p className="mt-4 text-sm text-slate-700">Trámite real: {flujo.real_procedure_url}</p>
      </article>
    </section>
  )
}
