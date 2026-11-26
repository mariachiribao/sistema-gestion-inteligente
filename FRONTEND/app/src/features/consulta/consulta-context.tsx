"use client"

import { createContext } from "react"
import type {
  BackendError,
  CaseData,
  CaseFieldValue,
  ChatResponse,
  Citation,
  FieldChange,
  ResponseVariant,
} from "../caso/contract"

export type Punto = { lat: number; lng: number }

export type UbicacionMapaModal = {
  lat: number
  lng: number
  direccion: string | null
  cargandoDireccion: boolean
}

export type OpcionActividad = {
  label: string
  optionId: string
}

/** Un mensaje de la conversación (hero y chat flotante comparten la misma). */
export type MensajeChat = {
  id: string
  rol: "persona" | "tadia"
  texto: string
  kind?: ChatResponse["reply"]["kind"]
  citas?: Citation[]
  avisos?: { code: string; text: string }[]
  error?: boolean
}

/** Lo que muestra el hero según el diseño (UXUI): A idle, B cargando, C interpretación, D falta ubicación, E vacío. */
export type VistaHero = "idle" | "cargando" | "aclaracion" | "falta_ubicacion" | "interpretacion" | "error"

/** Resumen mínimo para la tarjeta "Esto entendimos de tu consulta" (Hero C). */
export type Interpretacion = {
  activity: string
  address: string
}

export type ConsultaGuardadaItem = {
  id: string
  conversationId: string
  titulo: string
  textoConsulta: string
  activity: string
  address: string
  actualizadoEn: string
}

export type ConsultaContextValue = {
  // Entrada
  texto: string
  setTexto: (texto: string) => void
  cargando: boolean

  // Conversación y caso (única fuente de verdad)
  conversationId: string | null
  chat: ChatResponse | null
  caso: CaseData | null
  caseFields: Record<string, CaseFieldValue>
  cambios: FieldChange[]
  mensajes: MensajeChat[]
  replyText: string | null
  opcionesActividad: OpcionActividad[]
  enviarMensaje: (mensaje: string, opcion?: OpcionActividad | null) => Promise<ChatResponse | null>
  /** Relee el caso del backend (después de cambiar datos en el formulario del expediente). */
  refrescarCaso: () => Promise<void>
  consultar: (e?: React.FormEvent) => void
  seleccionarOpcionActividad: (opcion: OpcionActividad) => Promise<void>

  // Estados del diseño
  vistaHero: VistaHero
  variante: ResponseVariant | null
  error: string | null
  errorBackend: BackendError | null
  reintentarEn: number | null

  // Confirmación y navegación
  pendiente: Interpretacion | null
  consultaConfirmada: CaseData | null
  consultaIniciada: boolean
  confirmarConsulta: (e?: React.FormEvent) => void
  editar: () => void
  volverAConsulta: () => void
  nuevaConsulta: () => void

  // Mapa
  punto: Punto
  radius: number
  setRadius: (radius: number) => void
  placesRefreshKey: number
  ubicacionMapaModal: UbicacionMapaModal | null
  seleccionarUbicacionEnMapa: (lat: number, lng: number) => void
  cerrarUbicacionMapaModal: () => void
  usarUbicacionDelMapa: () => Promise<void>

  // Consultas guardadas (sessionStorage)
  consultasGuardadas: ConsultaGuardadaItem[]
  consultaActivaId: string | null
  seleccionarConsulta: (id: string) => void
  eliminarConsulta: (id: string) => void
}

export const ConsultaContext = createContext<ConsultaContextValue | null>(null)
