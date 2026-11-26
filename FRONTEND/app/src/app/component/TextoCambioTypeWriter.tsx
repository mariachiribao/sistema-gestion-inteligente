"use client"

import React, { useEffect, useRef, useState } from "react"

interface TextoCambioTypewriterProps {
  texto: string
  clave?: string
  velocidadEscribirMs?: number
  velocidadBorrarMs?: number
  animarBorrado?: boolean
  className?: string
}

export function TextoCambioTypewriter({
  texto,
  clave = "",
  velocidadEscribirMs = 12,
  velocidadBorrarMs = 6,
  animarBorrado = true,
  className = "",
}: TextoCambioTypewriterProps) {
  const [mostrado, setMostrado] = useState<string>(texto)
  const [escribiendo, setEscribiendo] = useState<boolean>(false)

  const inicializadoRef = useRef(false)
  const textoRef = useRef(texto)
  const mostradoRef = useRef(texto)
  const sesionRef = useRef(0)

  textoRef.current = texto
  mostradoRef.current = mostrado

  useEffect(() => {
    const sesionActual = ++sesionRef.current

    if (!inicializadoRef.current) {
      inicializadoRef.current = true
      setMostrado(texto)
      mostradoRef.current = texto
      setEscribiendo(false)
      return
    }

    if (mostradoRef.current === texto) {
      setEscribiendo(false)
      return
    }

    let timerId: ReturnType<typeof setTimeout> | undefined
    setEscribiendo(true)

    const escribirDesde = (idxActual: number) => {
      if (sesionRef.current !== sesionActual) return
      const objetivo = textoRef.current

      if (idxActual >= objetivo.length) {
        setMostrado(objetivo)
        mostradoRef.current = objetivo
        setEscribiendo(false)
        return
      }

      const paso = objetivo.length > 160 ? 6 : objetivo.length > 80 ? 3 : 1
      const siguienteIdx = Math.min(objetivo.length, idxActual + paso)
      const siguienteTexto = objetivo.slice(0, siguienteIdx)

      setMostrado(siguienteTexto)
      mostradoRef.current = siguienteTexto

      timerId = setTimeout(() => {
        escribirDesde(siguienteIdx)
      }, velocidadEscribirMs)
    }

    const borrarDesde = (actual: string) => {
      if (sesionRef.current !== sesionActual) return

      if (!actual.length) {
        escribirDesde(0)
        return
      }

      const paso = actual.length > 140 ? 12 : actual.length > 60 ? 5 : 2
      const recortado = actual.slice(0, Math.max(0, actual.length - paso))

      setMostrado(recortado)
      mostradoRef.current = recortado

      timerId = setTimeout(() => {
        borrarDesde(recortado)
      }, velocidadBorrarMs)
    }

    if (animarBorrado && mostradoRef.current.length > 0) {
      borrarDesde(mostradoRef.current)
    } else {
      setMostrado("")
      mostradoRef.current = ""
      timerId = setTimeout(() => {
        escribirDesde(0)
      }, velocidadEscribirMs)
    }

    return () => {
      if (timerId) clearTimeout(timerId)
    }
  }, [texto, clave, animarBorrado, velocidadBorrarMs, velocidadEscribirMs])

  return (
    <span className={`break-words ${className}`}>
      {mostrado}
      {escribiendo && (
        <span
          aria-hidden="true"
          className="ml-0.5 inline-block h-[1em] w-[2px] animate-pulse bg-current align-middle opacity-80"
        />
      )}
    </span>
  )
}