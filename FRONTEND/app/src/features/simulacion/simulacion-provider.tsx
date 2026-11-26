"use client"

import React, { useCallback, useEffect, useMemo, useState } from "react"
import { useConsulta } from "../consulta/use-consulta"
import { SimulacionContext } from "./simulacion-context"
import type { DocumentoAdjunto } from "./components/SubirDocumentosSimulacion"
import type {
  DatosSolicitanteValues,
  PasoSimulacion,
  TipoTramiteSimulacion,
} from "./simulacion-types"

const ORDEN_PASOS: PasoSimulacion[] = [
  "tramite",
  "solicitante",
  "ubicacion",
  "actividad",
  "documento",
  "resumen",
]

const SOLICITANTE_INICIAL: DatosSolicitanteValues = {
  apellido: "",
  nombre: "",
  tipoDocumento: "DNI",
  numeroDocumento: "",
  cuit: "",
  tipoIngresosBrutos: "Régimen Simplificado",
  numeroIngresosBrutos: "",
  calle: "",
  nroPuerta: "",
  torre: "",
  piso: "",
  deptoUf: "",
  codigoPostal: "",
  provincia: "Ciudad Autónoma de Buenos Aires",
  localidad: "Buenos Aires",
  telefonoMovil: "",
  telefono: "",
  email: "",
  rolFirmante: "misma_persona",
}

function extraerCalleYAltura(dir?: string | null): { calle?: string; altura?: string } {
  const limpia = (dir ?? "").replace(/,\s*CABA$/i, "").trim()
  if (!limpia) return {}

  const conAvAlInicio = limpia.replace(
    /^(.+?)\s+(Av\.?|Avenida|Avda\.?)\s+(\d+.*)$/i,
    (_m, calle, _av, resto) => `Av. ${calle.trim()} ${resto.trim()}`
  )

  const match = conAvAlInicio.match(/^(.+?)\s+(\d+[A-Za-z0-9-]*)$/)
  if (!match) return { calle: conAvAlInicio }

  const calleRaw = match[1].trim()
  const calleFormateada =
    calleRaw === calleRaw.toUpperCase()
      ? calleRaw.toLowerCase().replace(/(^|\s)\S/g, (l) => l.toUpperCase())
      : calleRaw

  return {
    calle: calleFormateada,
    altura: match[2].trim(),
  }
}

function obtenerStorageKey(identificadorConsulta?: string | null): string {
  const idLimpio = (identificadorConsulta ?? "").trim()
  return idLimpio ? `simulacion:solicitante:${idLimpio}` : "simulacion:solicitante:default"
}

function leerSolicitanteDeStorage(storageKey: string): Partial<DatosSolicitanteValues> | null {
  if (typeof window === "undefined") return null
  try {
    const raw = window.localStorage.getItem(storageKey)
    if (!raw) return null
    const parsed = JSON.parse(raw) as unknown
    if (!parsed || typeof parsed !== "object") return null
    return parsed as Partial<DatosSolicitanteValues>
  } catch {
    return null
  }
}

function guardarSolicitanteEnStorage(
  storageKey: string,
  values: DatosSolicitanteValues
): void {
  if (typeof window === "undefined") return
  try {
    window.localStorage.setItem(storageKey, JSON.stringify(values))
  } catch {
    // Ignorar errores de cuota o modo privado
  }
}

function borrarSolicitanteDeStorage(storageKey: string): void {
  if (typeof window === "undefined") return
  try {
    window.localStorage.removeItem(storageKey)
  } catch {
    // Ignorar errores de acceso a localStorage
  }
}

interface SimulacionProviderProps {
  children: React.ReactNode
  initialSolicitante?: Partial<DatosSolicitanteValues>
  pasoInicial?: PasoSimulacion
  tipoTramiteInicial?: TipoTramiteSimulacion
}

export function SimulacionProvider({
  children,
  initialSolicitante,
  pasoInicial = "tramite",
  tipoTramiteInicial,
}: SimulacionProviderProps) {
  const { caso, caseFields, conversationId } = useConsulta() as any
  const storageKey = useMemo(
    () => obtenerStorageKey(conversationId ?? caso?.conversation_id ?? caso?.id),
    [conversationId, caso?.conversation_id, caso?.id]
  )

  const tramiteSugerido = useMemo<TipoTramiteSimulacion>(() => {
    const distritosEspeciales =
      caso?.territory?.urbanism?.special_districts?.length ?? 0
    const superficieRaw =
      caseFields?.surface_m2 ??
      caso?.case_fields?.surface_m2 ??
      caso?.surface_m2
    const superficieObj =
      typeof superficieRaw === "object" && superficieRaw !== null
        ? ((superficieRaw as Record<string, unknown>).value ??
          (superficieRaw as Record<string, unknown>).surface_m2 ??
          superficieRaw)
        : superficieRaw
    const superficie =
      typeof superficieObj === "number" ? superficieObj : Number(superficieObj)
    const estadoCompat = caso?.compatibility?.status

    if (
      distritosEspeciales > 0 ||
      estadoCompat === "council_review" ||
      (Number.isFinite(superficie) && superficie > 500)
    ) {
      return "licencia"
    }

    return "habilitacion_expres"
  }, [caso, caseFields])

  const [simulacionActiva, setSimulacionActiva] = useState(false)
  const [pasoActual, setPasoActual] = useState<PasoSimulacion>(pasoInicial)
  const [tipoTramite, setTipoTramite] = useState<TipoTramiteSimulacion>(
    tipoTramiteInicial ?? tramiteSugerido
  )
  const [solicitante, setSolicitante] = useState<DatosSolicitanteValues>(() => ({
    ...SOLICITANTE_INICIAL,
    ...initialSolicitante,
  }))
  const [documentos, setDocumentos] = useState<DocumentoAdjunto[]>([])
  const [guardando, setGuardando] = useState(false)
  const [errorValidacion, setErrorValidacion] = useState<string | null>(null)

  // Hidratar desde localStorage cuando cambia el identificador de la consulta
  useEffect(() => {
    const guardado = leerSolicitanteDeStorage(storageKey)
    setSolicitante({
      ...SOLICITANTE_INICIAL,
      ...initialSolicitante,
      ...(guardado ?? {}),
    })
  }, [storageKey, initialSolicitante])

  // Persistir automáticamente cada cambio de solicitante bajo el ID de la consulta
  useEffect(() => {
    guardarSolicitanteEnStorage(storageKey, solicitante)
  }, [storageKey, solicitante])

  useEffect(() => {
    if (!tipoTramiteInicial) {
      setTipoTramite(tramiteSugerido)
    }
  }, [tramiteSugerido, tipoTramiteInicial])

  useEffect(() => {
    const dirCaso = caso?.location?.address_normalized ?? caso?.location?.address_input
    const { calle, altura } = extraerCalleYAltura(dirCaso)

    if (!calle && !altura) return

    setSolicitante((prev) => ({
      ...prev,
      calle: prev.calle || calle || "",
      nroPuerta: prev.nroPuerta || altura || "",
    }))
  }, [caso?.location?.address_normalized, caso?.location?.address_input])

  const iniciarSimulacion = useCallback(() => {
    setErrorValidacion(null)
    setPasoActual("tramite")
    setSimulacionActiva(true)
  }, [])

  const cerrarSimulacion = useCallback(() => {
    setSimulacionActiva(false)
  }, [])

  const actualizarCampoSolicitante = useCallback(
    <K extends keyof DatosSolicitanteValues>(
      campo: K,
      valor: DatosSolicitanteValues[K]
    ) => {
      setErrorValidacion(null)
      setSolicitante((prev) => ({ ...prev, [campo]: valor }))
    },
    []
  )

  const guardarSolicitante = useCallback(
    (values: DatosSolicitanteValues) => {
      setErrorValidacion(null)
      setSolicitante(values)
      guardarSolicitanteEnStorage(storageKey, values)
    },
    [storageKey]
  )

  const agregarDocumentos = useCallback((nuevos: DocumentoAdjunto[]) => {
    setErrorValidacion(null)
    setDocumentos((prev) => [...prev, ...nuevos])
  }, [])

  const eliminarDocumento = useCallback((id: string) => {
    setDocumentos((prev) => prev.filter((doc) => doc.id !== id))
  }, [])

  const irPasoSiguiente = useCallback(() => {
    setPasoActual((actual) => {
      const idx = ORDEN_PASOS.indexOf(actual)
      return idx >= 0 && idx < ORDEN_PASOS.length - 1
        ? ORDEN_PASOS[idx + 1]
        : actual
    })
  }, [])

  const irPasoAnterior = useCallback(() => {
    setPasoActual((actual) => {
      const idx = ORDEN_PASOS.indexOf(actual)
      return idx > 0 ? ORDEN_PASOS[idx - 1] : actual
    })
  }, [])

  const resetearSimulacion = useCallback(() => {
    borrarSolicitanteDeStorage(storageKey)
    setPasoActual(pasoInicial)
    setTipoTramite(tipoTramiteInicial ?? tramiteSugerido)
    setSolicitante({
      ...SOLICITANTE_INICIAL,
      ...initialSolicitante,
    })
    setDocumentos([])
    setErrorValidacion(null)
    setGuardando(false)
  }, [storageKey, initialSolicitante, pasoInicial, tipoTramiteInicial, tramiteSugerido])

  const value = useMemo(
    () => ({
      simulacionActiva,
      iniciarSimulacion,
      cerrarSimulacion,
      pasoActual,
      setPasoActual,
      irPasoSiguiente,
      irPasoAnterior,
      tipoTramite,
      setTipoTramite,
      tramiteSugerido,
      solicitante,
      actualizarCampoSolicitante,
      guardarSolicitante,
      documentos,
      setDocumentos,
      agregarDocumentos,
      eliminarDocumento,
      resetearSimulacion,
      guardando,
      setGuardando,
      errorValidacion,
      setErrorValidacion,
    }),
    [
      simulacionActiva,
      iniciarSimulacion,
      cerrarSimulacion,
      pasoActual,
      irPasoSiguiente,
      irPasoAnterior,
      tipoTramite,
      tramiteSugerido,
      solicitante,
      actualizarCampoSolicitante,
      guardarSolicitante,
      documentos,
      agregarDocumentos,
      eliminarDocumento,
      resetearSimulacion,
      guardando,
      errorValidacion,
    ]
  )

  return (
    <SimulacionContext.Provider value={value}>
      {children}
    </SimulacionContext.Provider>
  )
}