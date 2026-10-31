"use client"

import { useState } from "react"
import { consultar } from "./services/Consultar"
import { ConsultaContext, type Punto } from "./consulta-context"
import { ConsultaRespuesta } from "./types"

export function ConsultaProvider({ children }: { children: React.ReactNode }) {
  const [texto, setTexto] = useState("")
  const [cargando, setCargando] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [resultado, setResultado] = useState<string | null>(null)
  const [radius, setRadius] = useState(0.3)

  const COORDS_DEFAULT: Punto = {
    lat: -34.603722,
    lng: -58.381592,
  }
  const [punto, setPunto] = useState<Punto>(COORDS_DEFAULT)

  const [pendiente, setPendiente] = useState<ConsultaRespuesta | null>(null)
  const [consultaConfirmada, setConsultaConfirmada] = useState<ConsultaRespuesta | null>(null)
  const [consultaIniciada, setConsultaIniciada] = useState<boolean>(false)

  const [placesRefreshKey, setPlacesRefreshKey] = useState(0)

  async function onConsultar(e?: React.FormEvent) {
    if (e) e.preventDefault()

    const consultaLimpia = texto.trim()
    if (!consultaLimpia) {
      setError("Por favor, ingresa qué trámite o actividad deseas realizar y la dirección.")
      return
    }

    setError(null)
    setCargando(true)
    setConsultaConfirmada(null)

    try {
      const respuesta = await consultar(consultaLimpia)

      if (!respuesta?.context?.location?.latitude || !respuesta?.context?.location?.longitude) {
        throw new Error("No se encontraron coordenadas válidas para esta consulta.")
      }

      setPendiente(respuesta)
      setResultado(respuesta.answer || "Consulta procesada con éxito.")

      setPunto({
        lat: respuesta.context.location.latitude,
        lng: respuesta.context.location.longitude,
      })
      setPlacesRefreshKey((k) => k + 1)

    } catch (err) {
      setError(err instanceof Error ? err.message : "Ocurrió un error inesperado al realizar la consulta.")
    } finally {
      setCargando(false)
    }
  }

  function confirmarConsulta() {
    if (!pendiente) return

    setConsultaConfirmada(pendiente)
    actualizarMapa()
    setResultado(pendiente.answer || "Consulta procesada con éxito.")
    setPendiente(null)
    setConsultaIniciada(true)
    setPlacesRefreshKey((k) => k + 1)   // ← también aquí si quieres
  }

  async function updateMap() {
    if (!punto?.lat || !punto?.lng) return

    // 1. Cambia las coordenadas (para probar que el mapa se mueve)
    const latPrueba = -34.6037 + Math.random() * 0.01
    const lngPrueba = -58.3816 + Math.random() * 0.01

    setPunto({
      lat: latPrueba,
      lng: lngPrueba,
    })

    // 2. Refresca los locales
    setPlacesRefreshKey((k) => k + 1)

    if (texto.trim()) {
      await onConsultar()
    }

    console.log("updateMap ejecutado → mapa movido y locales refrescados")
  }


  
  function editar() {
    setPendiente(null)
  }

  function actualizarMapa() {
    if (!pendiente?.context?.location) return
    setPunto({
      lat: pendiente.context.location.latitude,
      lng: pendiente.context.location.longitude,
    })
  }

  function cambiarTexto(value: string) {
    setTexto(value)
    if (error) setError(null)
  }

  return (
    <ConsultaContext.Provider
      value={{
        texto,
        cargando,
        error,
        resultado,
        punto,
        pendiente,
        consultaConfirmada,
        consultaIniciada,
        placesRefreshKey,
        radius,
        setRadius,
        setTexto: cambiarTexto,
        consultar: onConsultar,
        editar,
        confirmarConsulta,
        updateMap,
      }}
    >
      {children}
    </ConsultaContext.Provider>
  )
}