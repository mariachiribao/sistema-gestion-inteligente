"use client"

import React, { useContext, useEffect, useRef, useState } from "react"
import type { ConsultaGuardadaItem } from "../../features/consulta/consulta-context"
import { ConsultaContext } from "../../features/consulta/consulta-context"

function obtenerDatosItem(item: ConsultaGuardadaItem): {
  local: string
  ubicacion: string | null
  referencia: string
} {
  const tituloLimpio = (item.titulo ?? "").trim()
  const refCompleta = (item.conversationId ?? item.id ?? "").trim()
  const referencia = refCompleta ? refCompleta.slice(0, 8) : "Desconocido"

  if (!tituloLimpio) {
    return {
      local: "Desconocido",
      ubicacion: null,
      referencia,
    }
  }

  const partes = tituloLimpio.split(/\s+[—–-]\s+/)
  if (partes.length >= 2) {
    return {
      local: partes[0].trim(),
      ubicacion: partes.slice(1).join(" - ").trim(),
      referencia,
    }
  }

  return {
    local: tituloLimpio,
    ubicacion: null,
    referencia,
  }
}

function LineaConectora({ activa = false }: { activa?: boolean }) {
  return (
    <div
      aria-hidden="true"
      className="flex h-4 w-full items-center justify-center py-0.5 sm:h-5 sm:py-1"
    >
      <div
        className={`h-full w-[2px] rounded-full transition-all duration-300 ${
          activa
            ? "bg-white shadow-[0_0_0_1px_rgba(15,23,42,0.35),0_1px_3px_rgba(15,23,42,0.25)]"
            : "bg-white/95 shadow-[0_0_0_1px_rgba(15,23,42,0.25)]"
        }`}
      />
    </div>
  )
}

export function QuerySelector() {
  const ctx = useContext(ConsultaContext) as any
  const [mounted, setMounted] = useState(false)
  // Arranca siempre colapsado en cualquier tamaño de pantalla
  const [colapsado, setColapsado] = useState(true)
  const [seleccionVisualId, setSeleccionVisualId] = useState<string | null>(
    null
  )

  // Estado y referencias para arrastrar el panel
  const navRef = useRef<HTMLElement | null>(null)
  const [posicion, setPosicion] = useState<{ x: number; y: number } | null>(
    null
  )
  const [arrastrando, setArrastrando] = useState(false)
  const dragInfoRef = useRef<{
    pointerId: number
    startX: number
    startY: number
    origX: number
    origY: number
    seMovio: boolean
  } | null>(null)
  const ignorarClickRef = useRef(false)

  useEffect(() => {
    setMounted(true)
    setSeleccionVisualId(null)
  }, [])

  // Mantiene el componente dentro de la pantalla si se redimensiona la ventana
  useEffect(() => {
    if (!posicion) return

    const ajustarAlViewport = () => {
      if (!navRef.current) return
      const rect = navRef.current.getBoundingClientRect()
      const maxX = Math.max(8, window.innerWidth - rect.width - 8)
      const maxY = Math.max(8, window.innerHeight - rect.height - 8)

      setPosicion((prev) => {
        if (!prev) return null
        return {
          x: Math.min(Math.max(8, prev.x), maxX),
          y: Math.min(Math.max(8, prev.y), maxY),
        }
      })
    }

    window.addEventListener("resize", ajustarAlViewport)
    return () => window.removeEventListener("resize", ajustarAlViewport)
  }, [posicion])

  const consultas: ConsultaGuardadaItem[] = ctx?.consultasGuardadas ?? []

  useEffect(() => {
    if (
      seleccionVisualId &&
      !consultas.some((item) => item.id === seleccionVisualId)
    ) {
      setSeleccionVisualId(null)
    }
  }, [consultas, seleccionVisualId])

  if (!mounted || consultas.length === 0) return null

  const manejarPointerDown = (e: React.PointerEvent<HTMLButtonElement>) => {
    if (e.button !== 0 && e.pointerType === "mouse") return
    const nav = navRef.current
    if (!nav) return

    const rect = nav.getBoundingClientRect()
    dragInfoRef.current = {
      pointerId: e.pointerId,
      startX: e.clientX,
      startY: e.clientY,
      origX: rect.left,
      origY: rect.top,
      seMovio: false,
    }

    e.currentTarget.setPointerCapture(e.pointerId)
  }

  const manejarPointerMove = (e: React.PointerEvent<HTMLButtonElement>) => {
    const info = dragInfoRef.current
    const nav = navRef.current
    if (!info || info.pointerId !== e.pointerId || !nav) return

    const deltaX = e.clientX - info.startX
    const deltaY = e.clientY - info.startY

    // Umbral de 5px para distinguir entre un tap/click y un arrastre real
    if (!info.seMovio && Math.hypot(deltaX, deltaY) < 5) return

    if (!info.seMovio) {
      info.seMovio = true
      setArrastrando(true)
    }

    const rect = nav.getBoundingClientRect()
    const maxX = Math.max(8, window.innerWidth - rect.width - 8)
    const maxY = Math.max(8, window.innerHeight - rect.height - 8)

    const nuevoX = Math.min(Math.max(8, info.origX + deltaX), maxX)
    const nuevoY = Math.min(Math.max(8, info.origY + deltaY), maxY)

    setPosicion({ x: nuevoX, y: nuevoY })
  }

  const finalizarArrastre = (e: React.PointerEvent<HTMLButtonElement>) => {
    const info = dragInfoRef.current
    if (!info || info.pointerId !== e.pointerId) return

    if (e.currentTarget.hasPointerCapture(e.pointerId)) {
      e.currentTarget.releasePointerCapture(e.pointerId)
    }

    if (info.seMovio) {
      ignorarClickRef.current = true
      setTimeout(() => {
        ignorarClickRef.current = false
      }, 0)
    }

    dragInfoRef.current = null
    setArrastrando(false)
  }

  const manejarToggleColapso = () => {
    if (ignorarClickRef.current) return
    setColapsado((prev) => !prev)
  }

  const estiloBaseNodo =
    "border-white/15 bg-slate-900/85 text-slate-200 hover:border-white/30 hover:bg-slate-900/95"

  const manejarSeleccionar = (id: string) => {
    setSeleccionVisualId(id)
    ctx?.seleccionarConsulta?.(id)
    if (typeof window !== "undefined" && window.innerWidth < 640) {
      setColapsado(true)
    }
  }

  const manejarEliminar = (e: React.MouseEvent, id: string) => {
    e.stopPropagation()
    if (seleccionVisualId === id) {
      setSeleccionVisualId(null)
    }
    ctx?.eliminarConsulta?.(id)
  }

  const manejarNuevaConsulta = () => {
    setSeleccionVisualId(null)
    ctx?.nuevaConsulta?.()
    if (typeof window !== "undefined" && window.innerWidth < 640) {
      setColapsado(true)
    }
  }

  // Empieza arriba a la derecha; al arrastrarlo toma coordenadas exactas (left/top)
  const clasesPosicion = posicion
    ? colapsado
      ? "w-auto items-center"
      : "w-[min(16rem,calc(100vw-1.25rem))] items-center sm:w-60"
    : colapsado
      ? "right-2.5 top-3 w-auto items-center sm:right-5 sm:top-4"
      : "right-2.5 top-3 w-[min(16rem,calc(100vw-1.25rem))] items-center sm:right-5 sm:top-4 sm:w-60"

  return (
    <nav
      ref={navRef}
      aria-label="Selector vertical de consultas"
      style={
        posicion
          ? {
              left: `${posicion.x}px`,
              top: `${posicion.y}px`,
            }
          : undefined
      }
      className={`fixed z-40 flex max-h-[calc(100dvh-1.5rem)] flex-col bg-transparent sm:max-h-[82vh] ${
        arrastrando ? "transition-none" : "transition-all duration-300"
      } ${clasesPosicion}`}
    >
      {/* Etiqueta Consultas (zona arrastrable + botón expandir/contraer) */}
      <button
        type="button"
        onPointerDown={manejarPointerDown}
        onPointerMove={manejarPointerMove}
        onPointerUp={finalizarArrastre}
        onPointerCancel={finalizarArrastre}
        onClick={manejarToggleColapso}
        aria-expanded={!colapsado}
        title={
          colapsado
            ? "Arrastrar o expandir consultas"
            : "Arrastrar o contraer consultas"
        }
        className={`mx-auto flex min-h-9 w-fit touch-none select-none items-center justify-center gap-2 rounded-lg border py-1.5 shadow-sm backdrop-blur-md transition-all duration-300 active:scale-95 ${
          arrastrando ? "cursor-grabbing ring-1 ring-sky-400/50" : "cursor-grab"
        } ${colapsado ? "px-3" : "px-3.5"} ${estiloBaseNodo}`}
      >
        <span
          className={`h-1.5 w-1.5 rounded-full transition-colors duration-300 ${
            colapsado ? "bg-sky-400" : "bg-slate-300"
          }`}
        />
        <span className="text-[11px] font-bold uppercase tracking-[0.12em] text-slate-100 sm:text-[10px] sm:tracking-[0.14em]">
          Consultas
        </span>
        <span
          className={`overflow-hidden rounded bg-white/10 font-mono text-[10px] font-semibold leading-none text-sky-300 transition-all duration-300 ${
            colapsado
              ? "max-w-[2.5rem] px-1.5 py-0.5 opacity-100"
              : "max-w-0 px-0 py-0.5 opacity-0"
          }`}
        >
          {consultas.length}
        </span>
        <span
          aria-hidden="true"
          className={`text-xs font-bold text-slate-300 transition-transform duration-300 ease-out sm:text-[10px] ${
            colapsado ? "rotate-0" : "rotate-90"
          }`}
        >
          ›
        </span>
      </button>

      {/* Contenedor animado para despliegue vertical */}
      <div
        aria-hidden={colapsado}
        className={`grid w-full transition-all duration-300 ease-out ${
          colapsado
            ? "pointer-events-none grid-rows-[0fr] -translate-y-2 opacity-0"
            : "grid-rows-[1fr] translate-y-0 opacity-100"
        }`}
      >
        <div className="flex min-h-0 w-full flex-col items-center overflow-hidden">
          <LineaConectora activa={false} />

          {/* Lista vertical conectada */}
          <div
            style={{ scrollbarWidth: "none" }}
            className="flex max-h-[62dvh] w-full flex-1 flex-col items-center overflow-y-auto px-0.5 sm:max-h-[68vh] [&::-webkit-scrollbar]:hidden"
          >
            {consultas.map((item, index) => {
              const esActiva = seleccionVisualId === item.id
              const { local, ubicacion, referencia } = obtenerDatosItem(item)

              return (
                <React.Fragment key={item.id}>
                  <div
                    className={`group flex w-full items-start justify-between gap-2 rounded-lg border px-2.5 py-2 shadow-sm backdrop-blur-md transition-all duration-200 sm:py-1.5 ${
                      esActiva
                        ? "border-sky-400 bg-sky-950/90 text-sky-100"
                        : estiloBaseNodo
                    }`}
                  >
                    <button
                      type="button"
                      tabIndex={colapsado ? -1 : 0}
                      onClick={() => manejarSeleccionar(item.id)}
                      className="flex min-w-0 flex-1 cursor-pointer items-start gap-2 text-left"
                    >
                      <span
                        className={`mt-1 h-1.5 w-1.5 shrink-0 rounded-full transition-colors duration-200 ${
                          esActiva ? "bg-sky-400" : "bg-slate-400"
                        }`}
                      />
                      <span className="min-w-0 flex-1 break-words">
                        <span className="block text-xs font-semibold leading-snug sm:text-[11px]">
                          {local}
                        </span>

                        {ubicacion && (
                          <span
                            className={`mt-0.5 block text-[11px] font-medium leading-snug sm:text-[10px] ${
                              esActiva ? "text-sky-200/90" : "text-slate-300"
                            }`}
                          >
                            {ubicacion}
                          </span>
                        )}

                        <span
                          className={`mt-0.5 block break-all font-mono text-[10px] leading-tight ${
                            esActiva ? "text-sky-300/75" : "text-slate-400"
                          }`}
                        >
                          {referencia}
                        </span>
                      </span>
                    </button>

                    <button
                      type="button"
                      tabIndex={colapsado ? -1 : 0}
                      onClick={(e) => manejarEliminar(e, item.id)}
                      aria-label={`Eliminar ${local}`}
                      title="Eliminar consulta"
                      className={`flex h-6 w-6 shrink-0 cursor-pointer items-center justify-center rounded text-sm leading-none transition-colors sm:h-5 sm:w-5 sm:text-xs ${
                        esActiva
                          ? "text-sky-300 hover:bg-sky-400/20 hover:text-white"
                          : "text-slate-400 hover:bg-red-500/20 hover:text-red-300"
                      }`}
                    >
                      ×
                    </button>
                  </div>

                  {index < consultas.length - 1 && (
                    <LineaConectora activa={esActiva} />
                  )}
                </React.Fragment>
              )
            })}

            <LineaConectora />

            {/* Botón de nueva consulta */}
            <button
              type="button"
              tabIndex={colapsado ? -1 : 0}
              onClick={manejarNuevaConsulta}
              className="min-h-9 w-full cursor-pointer rounded-lg border border-dashed border-slate-400/60 bg-slate-900/85 px-3.5 py-1.5 text-center text-xs font-medium text-slate-200 shadow-sm backdrop-blur-md transition-all duration-200 hover:border-sky-400 hover:bg-slate-900/95 hover:text-sky-300 sm:w-fit sm:text-[11px]"
            >
              + Nueva consulta
            </button>
          </div>
        </div>
      </div>
    </nav>
  )
}