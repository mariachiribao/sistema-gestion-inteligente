"use client"

import { useCallback, useEffect, useRef, useState } from "react"
import {
  ConsultaContext,
  type ConsultaGuardadaItem,
  type Interpretacion,
  type MensajeChat,
  type OpcionActividad,
  type Punto,
  type UbicacionMapaModal,
  type VistaHero,
} from "./consulta-context"
import {
  enviarChat,
  obtenerConversacion,
  reverseGeocodeCoordenadas,
} from "../main/actions"
import {
  variantFromChat,
  variantFromError,
  type BackendError,
  type CaseData,
  type CaseFieldValue,
  type ChatResponse,
  type FieldChange,
  type ResponseVariant,
} from "../caso/contract"

// La conversación vive en el servidor; el navegador guarda su id y el historial en localStorage.
const STORAGE_CONVERSATION_ID_KEY = "tadia_conversation_id_v2"
const STORAGE_CONSULTAS_KEY = "tadia_consultas_v2"

const COORDS_DEFAULT: Punto = { lat: -34.603722, lng: -58.381592 }

function leerStorage(key: string): string | null {
  if (typeof window === "undefined") return null
  try {
    return window.localStorage.getItem(key)
  } catch {
    return null
  }
}

function escribirStorage(key: string, value: string | null) {
  if (typeof window === "undefined") return
  try {
    if (value === null) window.localStorage.removeItem(key)
    else window.localStorage.setItem(key, value)
  } catch {
    // Storage bloqueado (modo privado): la página sigue funcionando sin recordar la consulta.
  }
}

function leerConsultasGuardadas(): ConsultaGuardadaItem[] {
  try {
    const parsed = JSON.parse(leerStorage(STORAGE_CONSULTAS_KEY) ?? "[]")
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return []
  }
}

function nuevoId(): string {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(16).slice(2)}`
}

/** Actividad y dirección del caso tal como las validó el backend (nunca inventadas). */
export function interpretacionDelCaso(caso: CaseData | null): Interpretacion {
  const activity =
    caso?.activity?.code && caso.activity.status !== "ambiguous" && caso.activity.status !== "not_found"
      ? `${caso.activity.name ?? ""} (${caso.activity.code})`.trim()
      : ""
  const address = caso?.location?.address_normalized ?? caso?.location?.address_input ?? ""
  return { activity, address }
}

function vistaDesdeChat(chat: ChatResponse, caso: CaseData | null): VistaHero {
  if (chat.reply.kind === "out_of_scope" || chat.reply.kind === "unavailable") return "error"
  if (chat.missing.includes("address") && !chat.address_not_found) return "falta_ubicacion"
  if (chat.state === "case_ready" && caso?.location) return "interpretacion"
  return "aclaracion"
}

export function ConsultaProvider({ children }: { children: React.ReactNode }) {
  const [texto, setTexto] = useState("")
  const [cargando, setCargando] = useState(false)

  const [conversationId, setConversationId] = useState<string | null>(null)
  const [chat, setChat] = useState<ChatResponse | null>(null)
  const [caso, setCaso] = useState<CaseData | null>(null)
  const [caseFields, setCaseFields] = useState<Record<string, CaseFieldValue>>({})
  const [cambios, setCambios] = useState<FieldChange[]>([])
  const [mensajes, setMensajes] = useState<MensajeChat[]>([])

  const [vistaHero, setVistaHero] = useState<VistaHero>("idle")
  const [variante, setVariante] = useState<ResponseVariant | null>(null)
  const [errorBackend, setErrorBackend] = useState<BackendError | null>(null)
  const [reintentarEn, setReintentarEn] = useState<number | null>(null)

  const [consultaIniciada, setConsultaIniciada] = useState(false)
  const [punto, setPunto] = useState<Punto>(COORDS_DEFAULT)
  const [radius, setRadius] = useState(0.3)
  const [placesRefreshKey, setPlacesRefreshKey] = useState(0)
  const [ubicacionMapaModal, setUbicacionMapaModal] = useState<UbicacionMapaModal | null>(null)

  const [consultasGuardadas, setConsultasGuardadas] = useState<ConsultaGuardadaItem[]>(() => leerConsultasGuardadas())
  const enVuelo = useRef(false)

  // ---------------------------------------------------------------- persistencia
  const restaurar = useCallback(async (id: string) => {
    const res = await obtenerConversacion(id)
    if (!res.ok) {
      escribirStorage(STORAGE_CONVERSATION_ID_KEY, null)
      return
    }
    const data = res.data as typeof res.data & {
      turns?: { message: string; reply: { kind: ChatResponse["reply"]["kind"]; text: string } }[]
    }
    setConversationId(id)
    setCaso(data.case)
    setCaseFields(data.case_fields ?? {})
    setCambios([])
    setMensajes(
      (data.turns ?? []).flatMap((t) => [
        ...(t.message ? [{ id: nuevoId(), rol: "persona" as const, texto: t.message }] : []),
        { id: nuevoId(), rol: "tadia" as const, texto: t.reply.text, kind: t.reply.kind },
      ])
    )
    const loc = data.case?.location
    if (loc?.latitude && loc?.longitude) setPunto({ lat: loc.latitude, lng: loc.longitude })
    setVistaHero(data.state === "case_ready" && data.case?.location ? "interpretacion" : "idle")
  }, [])

  useEffect(() => {
    const guardado = leerStorage(STORAGE_CONVERSATION_ID_KEY)
    // Se restaura fuera del render inicial (lee el backend: GET /chat/{id}).
    if (guardado) void Promise.resolve().then(() => restaurar(guardado))
  }, [restaurar])

  useEffect(() => {
    escribirStorage(STORAGE_CONVERSATION_ID_KEY, conversationId)
  }, [conversationId])

  useEffect(() => {
    escribirStorage(STORAGE_CONSULTAS_KEY, JSON.stringify(consultasGuardadas))
  }, [consultasGuardadas])

  // Cuenta regresiva de "probá de nuevo en N s" (429 o IA sin cuota).
  useEffect(() => {
    if (!reintentarEn || reintentarEn <= 0) return
    const timer = setTimeout(() => setReintentarEn((s) => (s && s > 1 ? s - 1 : null)), 1000)
    return () => clearTimeout(timer)
  }, [reintentarEn])

  function guardarConsulta(convId: string, nuevoCaso: CaseData | null, textoConsulta: string) {
    const { activity, address } = interpretacionDelCaso(nuevoCaso)
    setConsultasGuardadas((prev) => {
      const existente = prev.find((c) => c.conversationId === convId)
      const item: ConsultaGuardadaItem = {
        id: convId,
        conversationId: convId,
        textoConsulta: existente?.textoConsulta || textoConsulta,
        activity: activity || existente?.activity || "",
        address: address || existente?.address || "",
        titulo: "",
        actualizadoEn: new Date().toISOString(),
      }
      item.titulo =
        [item.activity, item.address].filter(Boolean).join(" — ") ||
        item.textoConsulta.slice(0, 60) ||
        `Consulta ${convId.slice(0, 8)}`
      return [item, ...prev.filter((c) => c.conversationId !== convId)].slice(0, 20)
    })
  }

  // ---------------------------------------------------------------- chat
  async function enviarMensaje(
    mensaje: string,
    opcion: OpcionActividad | null = null
  ): Promise<ChatResponse | null> {
    const limpio = mensaje.trim()
    if (!limpio && !opcion) {
      // Hero E / estado "Campo vacío": validación local, sin llamar al backend.
      setVariante("campo_vacio")
      setErrorBackend(null)
      setVistaHero("error")
      return null
    }
    if (enVuelo.current) return null
    enVuelo.current = true
    setCargando(true)
    setErrorBackend(null)
    setVariante(null)
    if (!consultaIniciada) setVistaHero("cargando")
    setMensajes((prev) => [
      ...prev,
      { id: nuevoId(), rol: "persona", texto: opcion?.label ?? limpio },
    ])

    try {
      const res = await enviarChat({
        conversation_id: conversationId,
        message: opcion ? "" : limpio,
        choice: opcion ? { option_id: opcion.optionId } : null,
      })
      if (!res.ok) {
        setErrorBackend(res.error)
        setVariante(variantFromError(res.error))
        setReintentarEn(res.error.retryAfterSeconds ?? null)
        setVistaHero("error")
        setMensajes((prev) => [
          ...prev,
          { id: nuevoId(), rol: "tadia", texto: res.error.message, error: true },
        ])
        return null
      }

      const data = res.data
      const nuevosFields: Record<string, CaseFieldValue> =
        data.case_fields && Object.keys(data.case_fields).length > 0
          ? { ...caseFields, ...data.case_fields }
          : caseFields

      const cambiosCalculados: FieldChange[] =
        data.changes && data.changes.length > 0
          ? data.changes
          : Object.entries(nuevosFields)
            .filter(([campo, dato]) => caseFields[campo]?.value !== dato.value)
            .map(([campo, dato]) => ({
              field: campo,
              before: caseFields[campo]?.value ?? null,
              after: dato.value,
              origin: dato.origin,
            }))

      let nuevoCaso = data.case ?? caso

      // Si cambiaron campos del local (ej. surface_m2) pero /chat no devolvió `case`,
      // pedimos GET /chat/{id} para traer el caso y la vía de trámite recalculados.
      if (!data.case && cambiosCalculados.length > 0) {
        const conv = await obtenerConversacion(data.conversation_id)
        if (conv.ok && conv.data.case) {
          nuevoCaso = conv.data.case
        }
      }

      if (data.conversation_id !== conversationId) {
        setConversationId(data.conversation_id)
      }
      setChat(data)
      setCaso(nuevoCaso)
      setCaseFields(nuevosFields)
      setCambios(cambiosCalculados)
      setVariante(variantFromChat(data))
      setReintentarEn(data.reply.retry_after_seconds ?? null)
      setMensajes((prev) => [
        ...prev,
        {
          id: nuevoId(),
          rol: "tadia",
          texto: data.reply.text,
          kind: data.reply.kind,
          citas: data.reply.citations,
          avisos: data.reply.notices,
        },
      ])

      const loc = nuevoCaso?.location
      if (loc?.latitude && loc?.longitude) {
        setPunto({ lat: loc.latitude, lng: loc.longitude })
        setPlacesRefreshKey((k) => k + 1)
      }
      if (!consultaIniciada) {
        setVistaHero(vistaDesdeChat(data, nuevoCaso))
      }
      guardarConsulta(data.conversation_id, nuevoCaso, limpio || opcion?.label || "")
      return data
    } finally {
      enVuelo.current = false
      setCargando(false)
    }
  }

  async function refrescarCaso() {
    if (!conversationId) return
    const res = await obtenerConversacion(conversationId)
    if (!res.ok) return
    const anteriores = caseFields
    const nuevos = res.data.case_fields ?? {}
    setCaso(res.data.case)
    setCaseFields(nuevos)
    // Lo que cambió desde el formulario se resalta igual que lo dicho en el chat.
    setCambios(
      Object.entries(nuevos)
        .filter(([campo, dato]) => anteriores[campo]?.value !== dato.value)
        .map(([campo, dato]) => ({ field: campo, before: anteriores[campo]?.value ?? null, after: dato.value, origin: dato.origin }))
    )
  }

  async function consultar(e?: React.FormEvent) {
    e?.preventDefault()
    const enviado = await enviarMensaje(texto)
    if (enviado) setTexto("")
  }

  async function seleccionarOpcionActividad(opcion: OpcionActividad) {
    await enviarMensaje("", opcion)
  }

  // ---------------------------------------------------------------- navegación
  function confirmarConsulta(e?: React.FormEvent) {
    e?.preventDefault()
    if (!caso?.location) return
    setConsultaIniciada(true)
    setPlacesRefreshKey((k) => k + 1)
  }

  function editar() {
    setVistaHero("aclaracion")
  }

  function volverAConsulta() {
    setConsultaIniciada(false)
    setVistaHero(caso?.location && chat?.state !== "collecting" ? "interpretacion" : "idle")
  }

  function nuevaConsulta() {
    setConversationId(null)
    setChat(null)
    setCaso(null)
    setCaseFields({})
    setCambios([])
    setMensajes([])
    setTexto("")
    setVariante(null)
    setErrorBackend(null)
    setVistaHero("idle")
    setConsultaIniciada(false)
    setPunto(COORDS_DEFAULT)
  }

  function seleccionarConsulta(id: string) {
    const encontrada = consultasGuardadas.find((c) => c.id === id)
    if (!encontrada) return
    nuevaConsulta()
    void restaurar(encontrada.conversationId)
  }

  function eliminarConsulta(id: string) {
    setConsultasGuardadas((prev) => prev.filter((c) => c.id !== id))
    if (conversationId === id) nuevaConsulta()
  }

  // ---------------------------------------------------------------- mapa (Hero D: "Ver mapa")
  async function seleccionarUbicacionEnMapa(lat: number, lng: number) {
    setPunto({ lat, lng })
    setUbicacionMapaModal({ lat, lng, direccion: null, cargandoDireccion: true })
    const direccion = await reverseGeocodeCoordenadas(lat, lng)
    setUbicacionMapaModal((actual) =>
      actual && actual.lat === lat && actual.lng === lng
        ? { ...actual, direccion, cargandoDireccion: false }
        : actual
    )
  }

  function cerrarUbicacionMapaModal() {
    setUbicacionMapaModal(null)
  }

  async function usarUbicacionDelMapa() {
    const direccion = ubicacionMapaModal?.direccion
    if (!direccion) return
    setUbicacionMapaModal(null)
    // La dirección la valida el backend con USIG, igual que si la persona la escribiera.
    await enviarMensaje(`El local está en ${direccion}`)
  }

  const interpretacion = interpretacionDelCaso(caso)
  const pendiente = vistaHero === "interpretacion" && (interpretacion.activity || interpretacion.address) ? interpretacion : null
  const ultimaTadia = [...mensajes].reverse().find((m) => m.rol === "tadia")

  return (
    <ConsultaContext.Provider
      value={{
        texto,
        setTexto,
        cargando,
        conversationId,
        chat,
        caso,
        caseFields,
        cambios,
        mensajes,
        replyText: ultimaTadia && !ultimaTadia.error ? ultimaTadia.texto : null,
        opcionesActividad: (chat?.quick_replies ?? []).map((q) => ({ label: q.label, optionId: q.option_id })),
        enviarMensaje,
        refrescarCaso,
        consultar,
        seleccionarOpcionActividad,
        vistaHero,
        variante,
        error: errorBackend?.message ?? null,
        errorBackend,
        reintentarEn,
        pendiente,
        consultaConfirmada: consultaIniciada ? caso : null,
        consultaIniciada,
        confirmarConsulta,
        editar,
        volverAConsulta,
        nuevaConsulta,
        punto,
        radius,
        setRadius,
        placesRefreshKey,
        ubicacionMapaModal,
        seleccionarUbicacionEnMapa,
        cerrarUbicacionMapaModal,
        usarUbicacionDelMapa,
        consultasGuardadas,
        consultaActivaId: conversationId,
        seleccionarConsulta,
        eliminarConsulta,
      }}
    >
      {children}
    </ConsultaContext.Provider>
  )
}