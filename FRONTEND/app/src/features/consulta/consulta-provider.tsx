"use client"

import { useState } from "react"
import { consultar } from "./services/Consultar"
import consulta from "../mapa/fixtures/consulta.json"
import { ConsultaContext, type Punto } from "./consulta-context"
import { ConsultaRespuesta } from "./types"

export function ConsultaProvider({ children }: { children: React.ReactNode }) {
  const [texto, setTexto] = useState("")
  const [cargando, setCargando] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [resultado, setResultado] = useState<string | null>(null)
  const [punto, setPunto] = useState<Punto>({
    lat: consulta.context.location.latitude,
    lng: consulta.context.location.longitude,
  })
  const [pendiente, setPendiente] = useState< ConsultaRespuesta | null>(null)

  async function onConsultar(e?: React.FormEvent) {
    if (e) e.preventDefault()

    const consultaLimpia = texto.trim()
    if (!consultaLimpia) {
      setError("Por favor, ingresa qué trámite o actividad deseas realizar y la dirección.")
      return
    }

    setError(null)
    setCargando(true)

    try {
      const respuesta = await consultar(consultaLimpia)

      if (!respuesta?.context?.location?.latitude || !respuesta?.context?.location?.longitude) {
        throw new Error("No se encontraron coordenadas válidas para esta consulta.")
      }

      setPendiente(respuesta)     
      setResultado(respuesta.answer || "Consulta procesada con éxito.")
      console.log(respuesta.context)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ocurrió un error inesperado al realizar la consulta.")
    } finally {
      setCargando(false)
    }
  }

  function confirmarConsulta() {
    if (!pendiente) return

    setPunto({
      lat: pendiente.context.location.latitude,
      lng: pendiente.context.location.longitude,
    })
    setResultado(pendiente.answer || "Consulta procesada con éxito.")
    setPendiente(null)
  }

  function editar() {
    setPendiente(null)
  }


  function cambiarTexto(value: string) {
    setTexto(value)
    if (error) setError(null)
  }

  return (
    <ConsultaContext.Provider
      value={{ texto, cargando, error, resultado, punto, setTexto: cambiarTexto, consultar: onConsultar, pendiente, editar, confirmarConsulta }}
    >
      {children}
    </ConsultaContext.Provider>
  )
}