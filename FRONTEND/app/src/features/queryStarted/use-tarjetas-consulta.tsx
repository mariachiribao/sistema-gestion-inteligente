"use client"

import React, { createContext, useCallback, useContext, useState } from "react"

export type DireccionScroll = "subir" | "bajar" | null

interface TarjetasConsultaContextValue {
  tarjetaExpandida: string | null
  seccionAnimada: string | null
  direccionScroll: DireccionScroll
  abrirYEnfocarTarjeta: (id: string) => void
  alternarTarjeta: (id: string) => void
  cerrarTodas: () => void
}

const TarjetasConsultaContext = createContext<TarjetasConsultaContextValue | null>(null)

const OFFSET_NAV_FLOTANTE = 84

function scrollHastaElemento(id: string) {
  const target = document.getElementById(id)
  if (!target) return

  const rect = target.getBoundingClientRect()
  const destinoY = Math.max(0, window.scrollY + rect.top - OFFSET_NAV_FLOTANTE)

  window.scrollTo({
    top: destinoY,
    behavior: "smooth",
  })
}

export function TarjetasConsultaProvider({ children }: { children: React.ReactNode }) {
  const [tarjetaExpandida, setTarjetaExpandida] = useState<string | null>(null)
  const [seccionAnimada, setSeccionAnimada] = useState<string | null>(null)
  const [direccionScroll, setDireccionScroll] = useState<DireccionScroll>(null)

  const abrirYEnfocarTarjeta = useCallback((id: string) => {
    const target = document.getElementById(id)
    const rect = target?.getBoundingClientRect()

    // Si el elemento está por encima del offset superior, la página sube hacia él
    const direccion: DireccionScroll =
      rect && rect.top < OFFSET_NAV_FLOTANTE ? "subir" : "bajar"

    setTarjetaExpandida(id)
    setDireccionScroll(direccion)
    setSeccionAnimada(null)

    requestAnimationFrame(() => {
      setSeccionAnimada(id)
    })

    window.setTimeout(() => {
      scrollHastaElemento(id)
    }, 180)

    window.setTimeout(() => {
      setSeccionAnimada((actual) => (actual === id ? null : actual))
      setDireccionScroll(null)
    }, 700)
  }, [])

  const alternarTarjeta = useCallback((id: string) => {
    setTarjetaExpandida((actual) => (actual === id ? null : id))
  }, [])

  const cerrarTodas = useCallback(() => {
    setTarjetaExpandida(null)
  }, [])

  return (
    <TarjetasConsultaContext.Provider
      value={{
        tarjetaExpandida,
        seccionAnimada,
        direccionScroll,
        abrirYEnfocarTarjeta,
        alternarTarjeta,
        cerrarTodas,
      }}
    >
      {children}
    </TarjetasConsultaContext.Provider>
  )
}

export function useTarjetasConsulta() {
  const ctx = useContext(TarjetasConsultaContext)
  if (!ctx) {
    throw new Error("useTarjetasConsulta debe usarse dentro de TarjetasConsultaProvider")
  }
  return ctx
}