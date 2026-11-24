"use client"

import { useEffect, useState } from "react"
import {
  ConsultaContext,
  type OpcionActividad,
  type Punto,
  type UbicacionMapaModal,
} from "./consulta-context"
import { ConsultaRespuesta } from "./types"
import {
  consultarTerritorioConDatos,
  enviarChatTerritorio,
  reverseGeocodeCoordenadas,
  type ChatResponse,
  type TerritoryInput,
} from "../main/actions"

const MENSAJE_SIN_ACTIVIDAD =
  "Tu consulta no indica una actividad concreta. Contanos qué tipo de negocio querés abrir para poder orientarte."

const OPCIONES_ACTIVIDAD_DEFAULT: OpcionActividad[] = [
  { label: "Cafetería" },
  { label: "Restaurante / Casa de comidas" },
  { label: "Comercio minorista" },
  { label: "Kiosco" },
  { label: "Local de indumentaria" },
  { label: "Oficina / Estudio profesional" },
]

const STORAGE_CONVERSATION_ID_KEY = "innova_chat_conversation_id_v1"
const STORAGE_CONSULTAS_KEY = "innova_consultas_por_conversacion_v1"
const STORAGE_ACTIVA_KEY = "innova_consulta_activa_id_v1"

export interface ConsultaGuardadaItem {
  id: string
  conversationId: string | null
  titulo: string
  textoConsulta: string
  activity: string
  address: string
  surfaceM2: number | null
  punto: Punto
  replyText: string | null
  pendiente: ConsultaRespuesta | null
  consultaConfirmada: ConsultaRespuesta | null
  estadoChat: ChatResponse["state"] | "confirmada" | "borrador"
  actualizadoEn: string
}

function leerStorage(key: string): string | null {
  if (typeof window === "undefined") return null
  try {
    return (
      window.localStorage.getItem(key) ?? window.sessionStorage.getItem(key)
    )
  } catch {
    return null
  }
}

function escribirStorage(key: string, value: string | null) {
  if (typeof window === "undefined") return
  try {
    if (value === null) {
      window.localStorage.removeItem(key)
      window.sessionStorage.removeItem(key)
    } else {
      window.localStorage.setItem(key, value)
      window.sessionStorage.setItem(key, value)
    }
  } catch {
    // Ignorar errores de storage en modo privado o bloqueado
  }
}

function leerConversationIdGuardado(): string | null {
  const val = leerStorage(STORAGE_CONVERSATION_ID_KEY)
  return val && val.trim() ? val.trim() : null
}

function guardarConversationId(id: string | null) {
  escribirStorage(
    STORAGE_CONVERSATION_ID_KEY,
    id && id.trim() ? id.trim() : null
  )
}

function leerConsultasGuardadas(): ConsultaGuardadaItem[] {
  const raw = leerStorage(STORAGE_CONSULTAS_KEY)
  if (!raw) return []
  try {
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return []
  }
}

function guardarConsultasEnStorage(items: ConsultaGuardadaItem[]) {
  try {
    escribirStorage(STORAGE_CONSULTAS_KEY, JSON.stringify(items))
  } catch {
    // Ignorar si supera cuota o está bloqueado
  }
}

function detectSurfaceM2(texto: string): number | null {
  const match = texto.match(
    /(\d+(?:[.,]\d+)?)\s*(?:m2|m²|metros\s*cuadrados|mts2|mts²)/i
  )
  if (!match) return null
  const val = parseFloat(match[1].replace(",", "."))
  return Number.isFinite(val) && val > 0 ? val : null
}

const COORDS_DEFAULT: Punto = {
  lat: -34.603722,
  lng: -58.381592,
}

function extraerActividadYDireccion(datosTerritorio: any, _textoFallback = "") {
  const activityStatus =
    typeof datosTerritorio?.activity === "object"
      ? datosTerritorio?.activity?.status
      : null

  const rawActivity =
    activityStatus === "not_found" || activityStatus === "ambiguous"
      ? ""
      : typeof datosTerritorio?.activity === "string"
        ? datosTerritorio.activity
        : datosTerritorio?.activity?.name

  const activity =
    (typeof rawActivity === "string" ? rawActivity.trim() : "") ||
    (typeof datosTerritorio?.query?.activity_input === "string"
      ? datosTerritorio.query.activity_input.trim()
      : "")

  const rawAddress =
    datosTerritorio?.location?.address_normalized ??
    datosTerritorio?.address ??
    datosTerritorio?.address_extracted ??
    datosTerritorio?.location?.address_input ??
    datosTerritorio?.query?.address_input ??
    datosTerritorio?.query?.address_extracted

  const address = typeof rawAddress === "string" ? rawAddress.trim() : ""

  return { activity, address, activityStatus }
}

function armarTituloConsulta(
  activity: string,
  address: string,
  textoFallback: string,
  convId: string | null
): string {
  if (activity && address) return `${activity} — ${address}`
  if (activity) return activity
  if (address) return address
  if (textoFallback.trim()) return textoFallback.trim().slice(0, 60)
  return convId ? `Consulta ${convId.slice(0, 8)}` : "Nueva consulta"
}

export function ConsultaProvider({ children }: { children: React.ReactNode }) {
  const [texto, setTexto] = useState("")
  const [cargando, setCargando] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [resultado, setResultado] = useState<string | null>(null)
  const [radius, setRadius] = useState(0.3)

  const [punto, setPunto] = useState<Punto>(COORDS_DEFAULT)

  const [pendiente, setPendiente] = useState<ConsultaRespuesta | null>(null)
  const [consultaConfirmada, setConsultaConfirmada] =
    useState<ConsultaRespuesta | null>(null)
  const [consultaIniciada, setConsultaIniciada] = useState<boolean>(false)
  const [ubicacionMapaModal, setUbicacionMapaModal] =
    useState<UbicacionMapaModal | null>(null)
  const [opcionesActividad, setOpcionesActividad] = useState<OpcionActividad[]>(
    OPCIONES_ACTIVIDAD_DEFAULT
  )
  const [conversationId, setConversationId] = useState<string | null>(() =>
    leerConversationIdGuardado()
  )
  const [replyText, setReplyText] = useState<string | null>(null)

  const [consultasGuardadas, setConsultasGuardadas] = useState<
    ConsultaGuardadaItem[]
  >(() => leerConsultasGuardadas())
  const [consultaActivaId, setConsultaActivaId] = useState<string | null>(() =>
    leerStorage(STORAGE_ACTIVA_KEY)
  )

  const [placesRefreshKey, setPlacesRefreshKey] = useState(0)

  useEffect(() => {
    guardarConversationId(conversationId)
  }, [conversationId])

  useEffect(() => {
    guardarConsultasEnStorage(consultasGuardadas)
  }, [consultasGuardadas])

  useEffect(() => {
    escribirStorage(STORAGE_ACTIVA_KEY, consultaActivaId)
  }, [consultaActivaId])

  function upsertConsultaPorConversacion(
    convId: string,
    parcial: Partial<ConsultaGuardadaItem>
  ) {
    const idLimpio = convId.trim()
    if (!idLimpio) return

    setConsultaActivaId(idLimpio)

    setConsultasGuardadas((prev) => {
      const idx = prev.findIndex(
        (item) => item.id === idLimpio || item.conversationId === idLimpio
      )
      const ahora = new Date().toISOString()

      if (idx >= 0) {
        const existente = prev[idx]
        const act = parcial.activity ?? existente.activity
        const dir = parcial.address ?? existente.address
        const txt = parcial.textoConsulta ?? existente.textoConsulta

        const actualizada: ConsultaGuardadaItem = {
          ...existente,
          ...parcial,
          id: idLimpio,
          conversationId: idLimpio,
          titulo:
            parcial.titulo ||
            armarTituloConsulta(act, dir, txt, idLimpio),
          actualizadoEn: ahora,
        }

        const copia = [...prev]
        copia[idx] = actualizada
        copia.splice(idx, 1)
        return [actualizada, ...copia]
      }

      const act = parcial.activity ?? ""
      const dir = parcial.address ?? ""
      const txt = parcial.textoConsulta ?? texto

      const nueva: ConsultaGuardadaItem = {
        id: idLimpio,
        conversationId: idLimpio,
        titulo:
          parcial.titulo ||
          armarTituloConsulta(act, dir, txt, idLimpio),
        textoConsulta: txt,
        activity: act,
        address: dir,
        surfaceM2: parcial.surfaceM2 ?? null,
        punto: parcial.punto ?? punto,
        replyText: parcial.replyText ?? null,
        pendiente: parcial.pendiente ?? null,
        consultaConfirmada: parcial.consultaConfirmada ?? null,
        estadoChat: parcial.estadoChat ?? "collecting",
        actualizadoEn: ahora,
      }

      return [nueva, ...prev]
    })
  }

  function procesarChatResponse(
    chatRes: ChatResponse,
    superficieM2: number | null,
    labelElegido = "",
    textoEnviado = ""
  ) {
    const nuevoConvId = chatRes?.conversation_id?.trim() || conversationId
    if (chatRes?.conversation_id) {
      setConversationId(chatRes.conversation_id)
    }

    const textoRespuesta = chatRes?.reply?.text?.trim() || null
    setReplyText(textoRespuesta)

    const caso = chatRes?.case ?? null
    const lat = caso?.location?.latitude ?? 0
    const lng = caso?.location?.longitude ?? 0
    const nuevoPunto: Punto = lat && lng ? { lat, lng } : punto

    if (lat && lng) {
      setPunto(nuevoPunto)
    }

    const { activity, address } = extraerActividadYDireccion(caso)
    const actividadFinal = activity || labelElegido

    if (chatRes?.state === "out_of_scope") {
      setPendiente(null)
      setError(
        textoRespuesta ||
          "Consulta fuera de alcance: INNOVA orienta sobre actividades económicas en CABA."
      )
      if (nuevoConvId) {
        upsertConsultaPorConversacion(nuevoConvId, {
          textoConsulta: textoEnviado || texto,
          activity: actividadFinal,
          address,
          surfaceM2: caso?.surface_m2 ?? superficieM2,
          punto: nuevoPunto,
          replyText: textoRespuesta,
          pendiente: null,
          estadoChat: "out_of_scope",
        })
      }
      return
    }

    if (chatRes?.state === "error") {
      setPendiente(null)
      setError(textoRespuesta || "No pudimos cargar los datos en este momento.")
      if (nuevoConvId) {
        upsertConsultaPorConversacion(nuevoConvId, {
          textoConsulta: textoEnviado || texto,
          activity: actividadFinal,
          address,
          surfaceM2: caso?.surface_m2 ?? superficieM2,
          punto: nuevoPunto,
          replyText: textoRespuesta,
          pendiente: null,
          estadoChat: "error",
        })
      }
      return
    }

    const clarOptions = Array.isArray(chatRes?.clarification?.options)
      ? chatRes.clarification.options
          .filter((o) => o?.option_id && o?.label)
          .map((o) => ({
            optionId: o.option_id,
            label: o.label.trim(),
          }))
      : []

    if (
      chatRes?.state === "needs_clarification" ||
      chatRes?.state === "collecting"
    ) {
      setError(null)
      setOpcionesActividad(
        clarOptions.length > 0 ? clarOptions : OPCIONES_ACTIVIDAD_DEFAULT
      )
      setPendiente(null)
      if (nuevoConvId) {
        upsertConsultaPorConversacion(nuevoConvId, {
          textoConsulta: textoEnviado || texto,
          activity: actividadFinal,
          address,
          surfaceM2: caso?.surface_m2 ?? superficieM2,
          punto: nuevoPunto,
          replyText: textoRespuesta,
          pendiente: null,
          estadoChat: chatRes.state,
        })
      }
      return
    }

    // state === "case_ready"
    if (!actividadFinal) {
      setOpcionesActividad(OPCIONES_ACTIVIDAD_DEFAULT)
      setPendiente(null)
      setError(textoRespuesta || MENSAJE_SIN_ACTIVIDAD)
      return
    }

    const pendienteArmado: ConsultaRespuesta = {
      ...(caso ?? {}),
      query_id:
        caso?.trace?.query_run_id ??
        caso?.query_run_id ??
        caso?.query_id ??
        chatRes?.conversation_id ??
        "temp",
      answer: textoRespuesta ?? caso?.answer ?? "",
      activity: actividadFinal,
      address,
      surface_m2: caso?.surface_m2 ?? superficieM2,
      location: {
        latitude: lat,
        longitude: lng,
        smp: caso?.location?.smp ?? null,
      },
    }

    setPendiente(pendienteArmado)

    if (nuevoConvId) {
      upsertConsultaPorConversacion(nuevoConvId, {
        textoConsulta: textoEnviado || texto,
        activity: actividadFinal,
        address,
        surfaceM2: caso?.surface_m2 ?? superficieM2,
        punto: nuevoPunto,
        replyText: textoRespuesta,
        pendiente: pendienteArmado,
        estadoChat: "case_ready",
      })
    }
  }

  async function onConsultar(e?: React.FormEvent) {
    if (e) e.preventDefault()

    const consultaLimpia = texto.trim()

    if (!consultaLimpia) {
      setError(
        "Por favor, ingresá qué actividad deseás realizar y en qué dirección de la Ciudad."
      )
      return
    }

    setCargando(true)
    setError(null)
    setConsultaConfirmada(null)
    setPendiente(null)
    setReplyText(null)

    const superficieM2 = detectSurfaceM2(consultaLimpia)

    try {
      const chatRes = await enviarChatTerritorio({
        conversation_id: conversationId,
        message: consultaLimpia,
        choice: null,
      })

      procesarChatResponse(chatRes, superficieM2, "", consultaLimpia)
    } catch (err) {
      setPendiente(null)
      setError(
        err instanceof Error
          ? err.message
          : "Ocurrió un error inesperado al realizar la consulta."
      )
    } finally {
      setCargando(false)
    }
  }

  async function seleccionarOpcionActividad(opcion: OpcionActividad) {
    setCargando(true)
    setError(null)
    setConsultaConfirmada(null)
    setPendiente(null)
    setReplyText(null)

    const superficieM2 = detectSurfaceM2(texto)

    try {
      const chatRes = await enviarChatTerritorio({
        conversation_id: conversationId,
        message: opcion.optionId ? "" : opcion.label,
        choice: opcion.optionId ? { option_id: opcion.optionId } : null,
      })

      if (chatRes?.reply?.text) {
        setTexto(opcion.label)
      }

      procesarChatResponse(
        chatRes,
        superficieM2,
        opcion.label,
        opcion.label || texto
      )
    } catch (err) {
      setPendiente(null)
      setError(
        err instanceof Error
          ? err.message
          : "Ocurrió un error inesperado al realizar la consulta."
      )
    } finally {
      setCargando(false)
    }
  }

  async function confirmarConsulta(arg?: string | React.FormEvent<Element>) {
    if (arg && typeof arg === "object" && "preventDefault" in arg) {
      arg.preventDefault()
    }
    const activityCode = typeof arg === "string" ? arg : undefined
    if (!pendiente) return

    setCargando(true)
    setError(null)

    const actividad = pendiente.activity ?? ""
    const direccion = pendiente.address ?? ""
    const superficieM2 = pendiente.surface_m2 ?? detectSurfaceM2(texto)
    const latGuardada = pendiente.location?.latitude
    const lngGuardada = pendiente.location?.longitude

    const yaTieneDatosDeBackend =
      pendiente.query_id !== "temp-mapa" &&
      !activityCode &&
      Boolean(latGuardada && lngGuardada && (pendiente as any)?.territory)

    try {
      if (yaTieneDatosDeBackend && latGuardada && lngGuardada) {
        setConsultaConfirmada(pendiente)
        setResultado(pendiente.answer || "Consulta procesada con éxito.")
        setPunto({ lat: latGuardada, lng: lngGuardada })
        setPendiente(null)
        setConsultaIniciada(true)
        setPlacesRefreshKey((k) => k + 1)

        if (conversationId) {
          upsertConsultaPorConversacion(conversationId, {
            activity: actividad,
            address: direccion,
            surfaceM2: superficieM2,
            punto: { lat: latGuardada, lng: lngGuardada },
            pendiente: null,
            consultaConfirmada: pendiente,
            estadoChat: "confirmada",
          })
        }
        return
      }

      const payload: TerritoryInput = {
        activity: actividad || undefined,
        address: direccion || undefined,
        surface_m2: superficieM2,
        activity_code: activityCode,
      }

      if (!payload.activity && !payload.address && texto.trim()) {
        payload.query = texto.trim()
      }

      const respuesta = await consultarTerritorioConDatos(payload)
      const lat = respuesta?.location?.latitude || latGuardada
      const lng = respuesta?.location?.longitude || lngGuardada

      if (!lat || !lng) {
        throw new Error("No se encontraron coordenadas válidas")
      }

      if (superficieM2 && !respuesta.surface_m2) {
        respuesta.surface_m2 = superficieM2
      }

      const { activity: actFinal, address: dirFinal } =
        extraerActividadYDireccion(respuesta, actividad)

      const confirmadaFinal: ConsultaRespuesta = {
        ...respuesta,
        activity: actFinal || actividad,
        address: dirFinal || direccion,
      }

      setConsultaConfirmada(confirmadaFinal)
      setResultado(respuesta.answer || "Consulta procesada con éxito.")
      setPunto({ lat, lng })
      setPendiente(null)
      setConsultaIniciada(true)
      setPlacesRefreshKey((k) => k + 1)

      if (conversationId) {
        upsertConsultaPorConversacion(conversationId, {
          activity: actFinal || actividad,
          address: dirFinal || direccion,
          surfaceM2: superficieM2 ?? respuesta.surface_m2 ?? null,
          punto: { lat, lng },
          replyText: respuesta.answer ?? replyText,
          pendiente: null,
          consultaConfirmada: confirmadaFinal,
          estadoChat: "confirmada",
        })
      }
    } catch (backendErr) {
      if (latGuardada && lngGuardada) {
        const confirmadaMapa: ConsultaRespuesta = {
          query_id: "mapa",
          activity: actividad,
          address: direccion,
          surface_m2: superficieM2,
          location: {
            latitude: latGuardada,
            longitude: lngGuardada,
            smp: null,
          },
        }
        setConsultaConfirmada(confirmadaMapa)
        setResultado("Consulta procesada con ubicación seleccionada en el mapa.")
        setPunto({ lat: latGuardada, lng: lngGuardada })
        setPendiente(null)
        setConsultaIniciada(true)
        setPlacesRefreshKey((k) => k + 1)

        if (conversationId) {
          upsertConsultaPorConversacion(conversationId, {
            activity: actividad,
            address: direccion,
            surfaceM2: superficieM2,
            punto: { lat: latGuardada, lng: lngGuardada },
            pendiente: null,
            consultaConfirmada: confirmadaMapa,
            estadoChat: "confirmada",
          })
        }
      } else {
        setError(
          backendErr instanceof Error ? backendErr.message : "Error al confirmar"
        )
      }
    } finally {
      setCargando(false)
    }
  }

  async function seleccionarUbicacionEnMapa(lat: number, lng: number) {
    setPunto({ lat, lng })
    setError(null)
    setUbicacionMapaModal({
      lat,
      lng,
      direccion: null,
      cargandoDireccion: true,
    })

    const direccion = await reverseGeocodeCoordenadas(lat, lng)
    setUbicacionMapaModal((actual) => {
      if (!actual || actual.lat !== lat || actual.lng !== lng) return actual
      return {
        ...actual,
        direccion,
        cargandoDireccion: false,
      }
    })
  }

  function cerrarUbicacionMapaModal() {
    setUbicacionMapaModal(null)
  }

  async function confirmarActividadEnMapa(actividadTexto: string) {
    if (!ubicacionMapaModal) return

    const actividadLimpia = actividadTexto.trim()
    if (!actividadLimpia) {
      setError("Ingresá una actividad para la ubicación seleccionada.")
      return
    }

    setCargando(true)
    setError(null)

    try {
      const { lat, lng, direccion: dirYaCalculada } = ubicacionMapaModal
      const direccion =
        dirYaCalculada ||
        (await reverseGeocodeCoordenadas(lat, lng)) ||
        `${lat.toFixed(5)}, ${lng.toFixed(5)}`
      const surfaceM2 = detectSurfaceM2(actividadLimpia)

      setTexto(`${actividadLimpia} en ${direccion}`)
      setUbicacionMapaModal(null)

      setPendiente({
        query_id: "temp-mapa",
        answer: "",
        activity: actividadLimpia,
        address: direccion,
        surface_m2: surfaceM2,
        location: {
          latitude: lat,
          longitude: lng,
          smp: null,
        },
        territory: undefined,
        procedures: [],
        evidence: [],
      })
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "No se pudo procesar la ubicación seleccionada."
      )
    } finally {
      setCargando(false)
    }
  }

  async function updateMap() {
    if (!punto?.lat || !punto?.lng) return

    const latPrueba = -34.6037 + Math.random() * 0.01
    const lngPrueba = -58.3816 + Math.random() * 0.01

    setPunto({
      lat: latPrueba,
      lng: lngPrueba,
    })

    setPlacesRefreshKey((k) => k + 1)

    if (texto.trim()) {
      await onConsultar()
    }
  }

  function editar() {
    setPendiente(null)
  }

  function nuevaConsulta() {
    setConversationId(null)
    setConsultaActivaId(null)
    setTexto("")
    setError(null)
    setResultado(null)
    setReplyText(null)
    setPendiente(null)
    setConsultaConfirmada(null)
    setConsultaIniciada(false)
    setPunto(COORDS_DEFAULT)
  }

  function seleccionarConsulta(id: string) {
    const encontrada = consultasGuardadas.find(
      (c) => c.id === id || c.conversationId === id
    )
    if (!encontrada) return

    setConversationId(encontrada.conversationId)
    setConsultaActivaId(encontrada.id)
    setTexto(encontrada.textoConsulta)
    setPunto(encontrada.punto || COORDS_DEFAULT)
    setReplyText(encontrada.replyText)
    setError(null)

    if (encontrada.consultaConfirmada) {
      setConsultaConfirmada(encontrada.consultaConfirmada)
      setResultado(encontrada.replyText || "Consulta cargada desde el historial.")
      setPendiente(null)
      setConsultaIniciada(true)
      setPlacesRefreshKey((k) => k + 1)
    } else {
      setConsultaConfirmada(null)
      setConsultaIniciada(false)
      setPendiente(encontrada.pendiente ?? null)
    }
  }

  function eliminarConsulta(id: string) {
    setConsultasGuardadas((prev) => {
      const filtradas = prev.filter(
        (c) => c.id !== id && c.conversationId !== id
      )

      if (consultaActivaId === id || conversationId === id) {
        const siguiente = filtradas[0] ?? null
        if (siguiente) {
          setConversationId(siguiente.conversationId)
          setConsultaActivaId(siguiente.id)
          setTexto(siguiente.textoConsulta)
          setPunto(siguiente.punto || COORDS_DEFAULT)
          setReplyText(siguiente.replyText)
          setConsultaConfirmada(siguiente.consultaConfirmada)
          setConsultaIniciada(Boolean(siguiente.consultaConfirmada))
          setPendiente(
            siguiente.consultaConfirmada ? null : (siguiente.pendiente ?? null)
          )
        } else {
          setConversationId(null)
          setConsultaActivaId(null)
          setTexto("")
          setResultado(null)
          setReplyText(null)
          setPendiente(null)
          setConsultaConfirmada(null)
          setConsultaIniciada(false)
          setPunto(COORDS_DEFAULT)
        }
      }

      return filtradas
    })
  }

  function volverAConsulta() {
    setConsultaIniciada(false)
    setPendiente(null)
    setConversationId(null)
    setReplyText(null)
  }

  function cambiarTexto(value: string) {
    setTexto(value)
    if (error) setError(null)
  }

  return (
    <ConsultaContext.Provider
      value={
        {
          texto,
          cargando,
          error,
          resultado,
          punto,
          pendiente,
          consultaConfirmada,
          consultaIniciada,
          ubicacionMapaModal,
          placesRefreshKey,
          radius,
          opcionesActividad,
          conversationId,
          replyText,
          consultasGuardadas,
          consultaActivaId,
          setRadius,
          setPendiente,
          setTexto: cambiarTexto,
          consultar: onConsultar,
          seleccionarOpcionActividad,
          editar,
          confirmarConsulta,
          seleccionarUbicacionEnMapa,
          cerrarUbicacionMapaModal,
          confirmarActividadEnMapa,
          updateMap,
          volverAConsulta,
          nuevaConsulta,
          seleccionarConsulta,
          eliminarConsulta,
        } as any
      }
    >
      {children}
    </ConsultaContext.Provider>
  )
}