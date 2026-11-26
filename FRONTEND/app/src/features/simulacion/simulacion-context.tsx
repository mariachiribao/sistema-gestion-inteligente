"use client"

import React, { createContext } from "react"
import type { DocumentoAdjunto } from "./components/SubirDocumentosSimulacion"
import type {
  DatosSolicitanteValues,
  PasoSimulacion,
  TipoTramiteSimulacion,
} from "./simulacion-types"

export interface SimulacionContextValue {
  pasoActual: PasoSimulacion
  setPasoActual: (paso: PasoSimulacion) => void
  irPasoSiguiente: () => void
  irPasoAnterior: () => void

  tipoTramite: TipoTramiteSimulacion
  setTipoTramite: (tipo: TipoTramiteSimulacion) => void
  tramiteSugerido: TipoTramiteSimulacion

  solicitante: DatosSolicitanteValues
  actualizarCampoSolicitante: <K extends keyof DatosSolicitanteValues>(
    campo: K,
    valor: DatosSolicitanteValues[K]
  ) => void
  guardarSolicitante: (values: DatosSolicitanteValues) => void

  documentos: DocumentoAdjunto[]
  setDocumentos: React.Dispatch<React.SetStateAction<DocumentoAdjunto[]>>
  agregarDocumentos: (nuevos: DocumentoAdjunto[]) => void
  eliminarDocumento: (id: string) => void

  resetearSimulacion: () => void

  guardando: boolean
  setGuardando: (guardando: boolean) => void
  errorValidacion: string | null
  setErrorValidacion: (error: string | null) => void
  simulacionActiva: boolean
  iniciarSimulacion: () => void
  cerrarSimulacion: () => void
}

export const SimulacionContext = createContext<SimulacionContextValue | null>(null)