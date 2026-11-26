"use client"

import React from "react"
import { useSimulacion } from "../use-simulacion"
import type {
  DatosSolicitanteValues,
  TipoDocumento,
  TipoIngresosBrutos,
} from "../simulacion-types"
import { BotonRellenarFicticios } from "./BotonRellenarFicticios"
import { Boton } from "../../../components/Boton"

interface DatosSolicitanteProps {
  onAnterior?: () => void | Promise<void>
  onSiguiente?: (values: DatosSolicitanteValues) => void | Promise<void>
}

const inputBaseClass =
  "w-full rounded-xl border border-slate-200 bg-slate-50/70 px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 transition-colors focus:border-[#2868A7] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#2868A7]/20"

const selectBaseClass =
  "w-full rounded-xl border border-slate-200 bg-slate-50/70 px-3.5 py-2.5 text-sm text-slate-900 transition-colors focus:border-[#2868A7] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#2868A7]/20"

function EtiquetaCampo({
  htmlFor,
  children,
  requerido = false,
}: {
  htmlFor: string
  children: React.ReactNode
  requerido?: boolean
}) {
  return (
    <label
      htmlFor={htmlFor}
      className="mb-1.5 block type-label-field text-slate-700"
    >
      {children}
      {requerido && <span className="ml-0.5 text-[#035C80]">*</span>}
    </label>
  )
}

export function FormularioDatosSolicitante({
  onAnterior,
  onSiguiente,
}: DatosSolicitanteProps) {
  const {
    solicitante: form,
    actualizarCampoSolicitante: setCampo,
    guardarSolicitante,
    irPasoAnterior,
    irPasoSiguiente,
    guardando,
    setGuardando,
    errorValidacion,
    setErrorValidacion,
  } = useSimulacion()

  async function handleAnterior() {
    if (onAnterior) {
      await onAnterior()
      return
    }
    irPasoAnterior()
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()

    const obligatorios: Array<[keyof DatosSolicitanteValues, string]> = [
      ["apellido", "Apellido/s"],
      ["nombre", "Nombre/s"],
      ["numeroDocumento", "Número de documento"],
      ["cuit", "C.U.I.T."],
      ["calle", "Calle"],
      ["nroPuerta", "Nro de puerta"],
      ["codigoPostal", "Código postal"],
      ["provincia", "Provincia"],
      ["localidad", "Localidad"],
      ["email", "E-mail"],
    ]

    const faltantes = obligatorios
      .filter(([key]) => !String(form[key] ?? "").trim())
      .map(([, label]) => label)

    if (faltantes.length > 0) {
      setErrorValidacion(`Completá los campos obligatorios: ${faltantes.join(", ")}.`)
      return
    }

    setErrorValidacion(null)
    guardarSolicitante(form)

    try {
      setGuardando(true)
      if (onSiguiente) {
        await onSiguiente(form)
      } else {
        irPasoSiguiente()
      }
    } finally {
      setGuardando(false)
    }
  }

  return (
    <form
      onSubmit={(e) => void handleSubmit(e)}
      noValidate
      className="relative w-full max-w-full min-w-0 overflow-hidden rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm sm:p-7"
    >
      <div
        aria-hidden="true"
        style={{
          background: "linear-gradient(90deg, #00D2D3 0%, #4F7DF3 50%, #9B6EF3 100%)",
        }}
        className="pointer-events-none absolute inset-x-0 top-0 h-[3px]"
      />

      <header className="mb-6 flex flex-col gap-3 border-b border-slate-100 pb-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="type-label-eyebrow uppercase tracking-[0.12em] text-[#035C80]">
            PASO 2 · SOLICITANTE
          </p>
          <h2 className="type-heading-card text-[#0F172A]">
            Datos del titular o solicitante
          </h2>
        </div>

        <BotonRellenarFicticios />
      </header>

      <div className="space-y-6">
        {/* Fila 1: Identidad */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <EtiquetaCampo htmlFor="sol-apellido" requerido>
              Apellido/s
            </EtiquetaCampo>
            <input
              id="sol-apellido"
              type="text"
              value={form.apellido}
              onChange={(e) => setCampo("apellido", e.target.value)}
              placeholder="Ej. Sánchez"
              className={inputBaseClass}
            />
          </div>

          <div>
            <EtiquetaCampo htmlFor="sol-nombre" requerido>
              Nombre/s
            </EtiquetaCampo>
            <input
              id="sol-nombre"
              type="text"
              value={form.nombre}
              onChange={(e) => setCampo("nombre", e.target.value)}
              placeholder="Ej. Sabrina"
              className={inputBaseClass}
            />
          </div>

          <div>
            <EtiquetaCampo htmlFor="sol-tipo-doc" requerido>
              Tipo de documento
            </EtiquetaCampo>
            <select
              id="sol-tipo-doc"
              value={form.tipoDocumento}
              onChange={(e) =>
                setCampo("tipoDocumento", e.target.value as TipoDocumento)
              }
              className={selectBaseClass}
            >
              <option value="DNI">DNI</option>
              <option value="LC">LC</option>
              <option value="LE">LE</option>
              <option value="CI">CI</option>
              <option value="Pasaporte">Pasaporte</option>
            </select>
          </div>

          <div>
            <EtiquetaCampo htmlFor="sol-nro-doc" requerido>
              Número de documento
            </EtiquetaCampo>
            <input
              id="sol-nro-doc"
              type="text"
              inputMode="numeric"
              value={form.numeroDocumento}
              onChange={(e) => setCampo("numeroDocumento", e.target.value)}
              placeholder="Ej. 21214569"
              className={inputBaseClass}
            />
          </div>
        </div>

        {/* Fila 2: Datos fiscales (Ingresos Brutos) */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <EtiquetaCampo htmlFor="sol-cuit" requerido>
              C.U.I.T.
            </EtiquetaCampo>
            <input
              id="sol-cuit"
              type="text"
              inputMode="numeric"
              value={form.cuit}
              onChange={(e) => setCampo("cuit", e.target.value)}
              placeholder="Ej. 27212145697"
              className={inputBaseClass}
            />
          </div>

          <div className="sm:col-span-1 lg:col-span-1">
            <EtiquetaCampo htmlFor="sol-tipo-iibb" requerido>
              Tipo de Ingresos Brutos
            </EtiquetaCampo>
            <select
              id="sol-tipo-iibb"
              value={form.tipoIngresosBrutos}
              onChange={(e) =>
                setCampo(
                  "tipoIngresosBrutos",
                  e.target.value as TipoIngresosBrutos
                )
              }
              className={selectBaseClass}
            >
              <option value="Régimen Simplificado">Régimen Simplificado</option>
              <option value="Convenio Multilateral">Convenio Multilateral</option>
              <option value="Régimen General">Régimen General</option>
              <option value="Exento">Exento</option>
            </select>
          </div>

          <div className="sm:col-span-2 lg:col-span-2">
            <EtiquetaCampo htmlFor="sol-nro-iibb">
              Nº de Ingresos Brutos
            </EtiquetaCampo>
            <input
              id="sol-nro-iibb"
              type="text"
              inputMode="numeric"
              value={form.numeroIngresosBrutos}
              onChange={(e) => setCampo("numeroIngresosBrutos", e.target.value)}
              placeholder="Número de inscripción"
              className={inputBaseClass}
            />
          </div>
        </div>

        {/* Fila 3: Calle, altura y torre */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-12">
          <div className="sm:col-span-2 lg:col-span-6">
            <EtiquetaCampo htmlFor="sol-calle" requerido>
              Calle
            </EtiquetaCampo>
            <input
              id="sol-calle"
              type="text"
              value={form.calle}
              onChange={(e) => setCampo("calle", e.target.value)}
              placeholder="Ej. Av. Corrientes"
              className={inputBaseClass}
            />
          </div>

          <div className="lg:col-span-3">
            <EtiquetaCampo htmlFor="sol-puerta" requerido>
              Nro de puerta
            </EtiquetaCampo>
            <input
              id="sol-puerta"
              type="text"
              inputMode="numeric"
              value={form.nroPuerta}
              onChange={(e) => setCampo("nroPuerta", e.target.value)}
              placeholder="Ej. 2500"
              className={inputBaseClass}
            />
          </div>

          <div className="lg:col-span-3">
            <EtiquetaCampo htmlFor="sol-torre">Torre</EtiquetaCampo>
            <input
              id="sol-torre"
              type="text"
              value={form.torre}
              onChange={(e) => setCampo("torre", e.target.value)}
              placeholder="Opcional"
              className={inputBaseClass}
            />
          </div>
        </div>

        {/* Fila 4: Piso, depto, CP y provincia */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <EtiquetaCampo htmlFor="sol-piso">Piso</EtiquetaCampo>
            <input
              id="sol-piso"
              type="text"
              value={form.piso}
              onChange={(e) => setCampo("piso", e.target.value)}
              placeholder="Opcional"
              className={inputBaseClass}
            />
          </div>

          <div>
            <EtiquetaCampo htmlFor="sol-depto">Depto/UF</EtiquetaCampo>
            <input
              id="sol-depto"
              type="text"
              value={form.deptoUf}
              onChange={(e) => setCampo("deptoUf", e.target.value)}
              placeholder="Opcional"
              className={inputBaseClass}
            />
          </div>

          <div>
            <EtiquetaCampo htmlFor="sol-cp" requerido>
              Código postal
            </EtiquetaCampo>
            <input
              id="sol-cp"
              type="text"
              value={form.codigoPostal}
              onChange={(e) => setCampo("codigoPostal", e.target.value)}
              placeholder="Ej. 1412"
              className={inputBaseClass}
            />
          </div>

          <div>
            <EtiquetaCampo htmlFor="sol-provincia" requerido>
              Provincia
            </EtiquetaCampo>
            <select
              id="sol-provincia"
              value={form.provincia}
              onChange={(e) => setCampo("provincia", e.target.value)}
              className={selectBaseClass}
            >
              <option value="Ciudad Autónoma de Buenos Aires">
                Ciudad Autónoma de Buenos Aires
              </option>
              <option value="Buenos Aires">Buenos Aires</option>
              <option value="Córdoba">Córdoba</option>
              <option value="Santa Fe">Santa Fe</option>
              <option value="Mendoza">Mendoza</option>
            </select>
          </div>
        </div>

        {/* Fila 5: Localidad y teléfonos */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-12">
          <div className="lg:col-span-4">
            <EtiquetaCampo htmlFor="sol-localidad" requerido>
              Localidad
            </EtiquetaCampo>
            <input
              id="sol-localidad"
              type="text"
              value={form.localidad}
              onChange={(e) => setCampo("localidad", e.target.value)}
              placeholder="Ej. Buenos Aires"
              className={inputBaseClass}
            />
          </div>

          <div className="lg:col-span-4">
            <EtiquetaCampo htmlFor="sol-tel-movil">
              Teléfono móvil
            </EtiquetaCampo>
            <input
              id="sol-tel-movil"
              type="tel"
              value={form.telefonoMovil}
              onChange={(e) => setCampo("telefonoMovil", e.target.value)}
              placeholder="Ej. 11 5555-5555"
              className={inputBaseClass}
            />
          </div>

          <div className="sm:col-span-2 lg:col-span-4">
            <EtiquetaCampo htmlFor="sol-telefono">Teléfono</EtiquetaCampo>
            <input
              id="sol-telefono"
              type="tel"
              value={form.telefono}
              onChange={(e) => setCampo("telefono", e.target.value)}
              placeholder="Opcional"
              className={inputBaseClass}
            />
          </div>
        </div>

        {/* Fila 6: E-mail + aclaración */}
        <div className="max-w-2xl">
          <EtiquetaCampo htmlFor="sol-email" requerido>
            E-mail
          </EtiquetaCampo>
          <input
            id="sol-email"
            type="email"
            value={form.email}
            onChange={(e) => setCampo("email", e.target.value)}
            placeholder="titular@correo.com"
            className={inputBaseClass}
          />
          <p className="mt-1.5 type-body-caption text-slate-500">
            El e-mail debe ser del titular: en el trámite real se usa para las notificaciones.
          </p>
        </div>

        {/* Selector de firmante */}
        <div className="pt-1">
          <div
            role="radiogroup"
            aria-label="Condición del firmante"
            className="inline-flex flex-wrap rounded-xl border border-slate-200 bg-slate-100/80 p-1 gap-1"
          >
            <button
              type="button"
              role="radio"
              aria-checked={form.rolFirmante === "misma_persona"}
              onClick={() => setCampo("rolFirmante", "misma_persona")}
              className={`cursor-pointer rounded-lg px-3.5 py-2 text-xs sm:text-sm font-semibold transition-all ${form.rolFirmante === "misma_persona"
                ? "bg-[#0D2B45] text-white shadow-xs"
                : "text-slate-600 hover:bg-white/80 hover:text-slate-900"
                }`}
            >
              El firmante es la misma persona
            </button>

            <button
              type="button"
              role="radio"
              aria-checked={form.rolFirmante === "apoderado"}
              onClick={() => setCampo("rolFirmante", "apoderado")}
              className={`cursor-pointer rounded-lg px-3.5 py-2 text-xs sm:text-sm font-semibold transition-all ${form.rolFirmante === "apoderado"
                ? "bg-[#0D2B45] text-white shadow-xs"
                : "text-slate-600 hover:bg-white/80 hover:text-slate-900"
                }`}
            >
              El firmante es otra persona (apoderado)
            </button>
          </div>
        </div>

        {errorValidacion && (
          <div
            role="alert"
            className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs sm:text-sm font-medium text-red-800"
          >
            {errorValidacion}
          </div>
        )}
      </div>

      {/* Barra inferior: Anterior / Siguiente */}
      <footer className="mt-7 flex items-center justify-between gap-3 border-t border-slate-100 pt-5">
        <Boton
          type="button"
          onClick={() => void handleAnterior()}
          variante="secundario"
          disabled={guardando}
          className="inline-flex cursor-pointer items-center justify-center rounded-xl border border-[#B7CDE5] bg-white px-4 py-2.5 text-sm font-semibold text-[#1D3343] transition-colors hover:bg-[#EDF2F8] disabled:cursor-not-allowed disabled:opacity-50"
        >
          Anterior
        </Boton>

        <Boton
          type="submit"
          disabled={guardando}
          className="inline-flex cursor-pointer items-center justify-center rounded-xl bg-[#0D2B45] px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-[#153D61] disabled:cursor-not-allowed disabled:opacity-60"
        >
          {guardando ? "Guardando..." : "Siguiente"}
        </Boton>
      </footer>
    </form>
  )
}