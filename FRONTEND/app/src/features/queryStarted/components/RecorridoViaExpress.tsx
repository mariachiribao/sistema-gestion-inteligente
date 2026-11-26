"use client"

import React, { useCallback, useEffect, useMemo, useState } from "react"
import { useConsulta } from "../../consulta/use-consulta"
import { TextoCambioTypewriter } from "../../../app/component/TextoCambioTypeWriter"

export type EstadoCompatibilidad =
  | "Compatible"
  | "No compatible"
  | "Desconocido"

export interface PasoItem {
  numero: string
  titulo: string
  descripcion: string
}

export interface ActualizacionPestana {
  id: string
  pregunta: string
  respuesta: string
}

export interface PestanaPaso {
  id: string
  pregunta: string
  claveNormalizada: string
  pasos: PasoItem[]
  textoLibre: string
  actualizaciones?: ActualizacionPestana[]
  esDefault?: boolean
  costoOficial?: string
  notaPie?: string
}

const STORAGE_PREFIX = "tadia_tabs_pasos_"
const DEFAULT_TAB_ID = "pestana-via-expres-default"

const STOPWORDS = new Set([
  "de",
  "la",
  "el",
  "los",
  "las",
  "un",
  "una",
  "unos",
  "unas",
  "en",
  "por",
  "para",
  "con",
  "sin",
  "del",
  "al",
  "y",
  "o",
  "u",
  "que",
  "como",
  "cómo",
  "cual",
  "cuál",
  "cuales",
  "cuáles",
  "si",
  "no",
  "es",
  "son",
  "ser",
  "estar",
  "tiene",
  "tienen",
  "hacer",
  "hace",
  "paso",
  "pasos",
  "via",
  "vía",
  "expres",
  "exprés",
  "mi",
  "mis",
  "tu",
  "tus",
  "su",
  "sus",
  "mas",
  "más",
  "local",
  "puede",
  "puedo",
  "donde",
  "dónde",
  "buscar",
])

const PASOS_VIA_EXPRES_DEFAULT: PasoItem[] = [
  {
    numero: "01",
    titulo: "Ingresá la solicitud",
    descripcion:
      "Desde “Iniciar trámite”, accedé a SSIT con miBA nivel 3 y elegí la habilitación Exprés.",
  },
  {
    numero: "02",
    titulo: "Declará la ubicación",
    descripcion:
      "Indicá dirección, número de partida, datos catastrales o una ubicación especial.",
  },
  {
    numero: "03",
    titulo: "Informá los datos del titular",
    descripcion: "Ingresá el CUIT de la persona física o jurídica solicitante.",
  },
  {
    numero: "04",
    titulo: "Completá los formularios del local",
    descripcion:
      "Indicá dimensiones, tipo de superficie, ventilación, destino de uso y conformidad de uso.",
  },
  {
    numero: "05",
    titulo: "Informá rubro y actividades",
    descripcion:
      "Declarará qué rubro y qué actividades tendrá el establecimiento.",
  },
  {
    numero: "06",
    titulo: "Revisá y confirmá",
    descripcion:
      "Verificá todos los datos antes de enviar. Al completar los formularios se genera automáticamente el CAA.",
  },
]

const NOTA_PIE_DEFAULT =
  "El CAA se genera al completar los formularios. Si no se cumple una condición, el sistema deriva al trámite correspondiente. Fuente F1."

function normalizarPregunta(texto: string): string {
  return texto
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^\w\s]/g, " ")
    .replace(/\s+/g, " ")
    .trim()
}

function formatearPreguntaVisible(texto: string): string {
  const sinEspacioInterrogacion = texto.replace(/\s+\?$/, "?").trim()
  if (!sinEspacioInterrogacion) return "Desconocido"
  return (
    sinEspacioInterrogacion.charAt(0).toUpperCase() +
    sinEspacioInterrogacion.slice(1)
  )
}

function extraerPalabrasClave(texto: string): Set<string> {
  const normalizado = normalizarPregunta(texto)
  const palabras = normalizado
    .split(" ")
    .map((p) => p.trim())
    .filter((p) => p.length >= 4 && !STOPWORDS.has(p))
  return new Set(palabras)
}

function normalizarMixturasEnTexto(texto: string): string {
  const conSaltoYNumero = texto.replace(
    /(mixtura(?:\s+compatible(?:\s+para\s+mixtura)?)?)\s*[:\-]?\s*\n+\s*(\d+)[.)]?(?=\s|\n|$)/gi,
    (_match, _frase, num) => `Mixtura ${num}`
  )

  return conSaltoYNumero.replace(
    /\bmixtura\s*[:\-]?\s*(\d+)\b/gi,
    (_match, num) => `Mixtura ${num}`
  )
}

function limpiarTexto(texto: string): string {
  const base = texto
    .replace(/\[caso\]/gi, " ")
    .replace(/\[\d+\]/g, "")
    .replace(/\s+([.,;:!?])/g, "$1")
    .replace(/[ \t]{2,}/g, " ")
    .trim()

  const conMixtura = normalizarMixturasEnTexto(base)

  return conMixtura
    .split(/\r?\n/)
    .map((linea) => linea.trim())
    .filter((linea) => !/^\d+[.)]?$/.test(linea))
    .join("\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim()
}

function renderizarTextoConMixtura(texto: string): React.ReactNode {
  const limpio = normalizarMixturasEnTexto(texto)
  const partes = limpio.split(/(\bMixtura\s+\d+\b)/g)

  return partes.map((parte, idx) => {
    if (/^Mixtura\s+\d+$/.test(parte)) {
      return (
        <span
          key={`mixtura-${idx}`}
          className="mx-0.5 inline-flex items-center rounded-md bg-[#EEF2FF] px-1.5 py-0.5 text-[11px] font-bold text-[#1D5FD6] ring-1 ring-[#BFDBFE]"
        >
          {parte}
        </span>
      )
    }
    return <React.Fragment key={`txt-${idx}`}>{parte}</React.Fragment>
  })
}

function TextoAnimadoMixtura({
  texto,
  clave,
  velocidadEscribirMs = 13,
  velocidadBorrarMs = 6,
  className = "",
}: {
  texto: string
  clave: string
  velocidadEscribirMs?: number
  velocidadBorrarMs?: number
  className?: string
}) {
  return (
    <TextoCambioTypewriter
      texto={normalizarMixturasEnTexto(texto)}
      clave={clave}
      velocidadEscribirMs={velocidadEscribirMs}
      velocidadBorrarMs={velocidadBorrarMs}
      className={className}
    />
  )
}

function resolverCompatibilidad(
  datos: any,
  textoRespuestas = ""
): EstadoCompatibilidad {
  if (datos && typeof datos === "object") {
    const candidatosBooleanos = [
      datos.esCompatible,
      datos.compatible,
      datos.viaExpresCompatible,
      datos.esViaExpres,
      datos.habilitacionExpres,
      datos.eligibility?.compatible,
      datos.elegibilidad?.compatible,
      datos.result?.compatible,
    ]

    for (const val of candidatosBooleanos) {
      if (typeof val === "boolean") {
        return val ? "Compatible" : "No compatible"
      }
    }

    const candidatosTexto = [
      datos.estadoCompatibilidad,
      datos.compatibilidad,
      datos.dictamen,
      datos.resultado,
      datos.tramite,
      datos.modalidad,
      datos.eligibility?.status,
      datos.elegibilidad?.estado,
    ]

    for (const raw of candidatosTexto) {
      if (typeof raw !== "string" || !raw.trim()) continue
      const norm = normalizarPregunta(raw)

      if (
        /\bno\s+(es\s+)?compatible\b|\bno\s+apto\b|\bincompatible\b|\brechazad/i.test(
          norm
        )
      ) {
        return "No compatible"
      }

      if (
        /\bes\s+compatible\b|\bcompatible\b|\bapto\b|\bvia\s+expres\b|\bexpres\b/i.test(
          norm
        )
      ) {
        return "Compatible"
      }
    }
  }

  if (textoRespuestas.trim()) {
    const normResp = normalizarPregunta(textoRespuestas)
    if (
      /\bno\s+corresponde\s+la\s+via\s+expres\b|\bno\s+(es\s+)?compatible\s+con\s+via\s+expres\b|\bno\s+aplica\s+via\s+expres\b/i.test(
        normResp
      )
    ) {
      return "No compatible"
    }
  }

  return "Desconocido"
}

function construirPestanaDefault(
  _compatibilidad: EstadoCompatibilidad
): PestanaPaso {
  return {
    id: DEFAULT_TAB_ID,
    pregunta: "6 pasos para la vía Exprés",
    claveNormalizada: normalizarPregunta("6 pasos para la via expres"),
    pasos: PASOS_VIA_EXPRES_DEFAULT,
    textoLibre: "",
    actualizaciones: [],
    esDefault: true,
    costoOficial: "Gratuito",
    notaPie: NOTA_PIE_DEFAULT,
  }
}

function extraerPasos(texto: string): PasoItem[] {
  const limpio = limpiarTexto(texto)
  if (!limpio) return []

  const lineas = limpio
    .split(/\r?\n+/)
    .map((l) => l.trim())
    .filter(Boolean)

  const pasos: PasoItem[] = []

  for (const linea of lineas) {
    const match = linea.match(/^(?:paso\s*)?0?(\d+)[.)\-:]\s*(.+)$/i)
    if (!match) continue

    const num = String(Number(match[1])).padStart(2, "0")
    const cuerpo = match[2].trim()
    const sepIdx = cuerpo.search(/[:.]/)

    if (sepIdx > 0 && sepIdx < 65) {
      pasos.push({
        numero: num,
        titulo: cuerpo.slice(0, sepIdx).trim(),
        descripcion: cuerpo.slice(sepIdx + 1).trim() || "Desconocido",
      })
    } else {
      pasos.push({
        numero: num,
        titulo: cuerpo,
        descripcion: "Desconocido",
      })
    }
  }

  return pasos
}

function calcularRelevanciaPestana(
  pestana: PestanaPaso,
  preguntaNorm: string,
  palabrasPregunta: Set<string>
): number {
  if (preguntaNorm === pestana.claveNormalizada) {
    return 100
  }

  const palabrasPreguntaPestana = extraerPalabrasClave(pestana.pregunta)
  if (palabrasPreguntaPestana.size === 0 || palabrasPregunta.size === 0) {
    return 0
  }

  let coincidencias = 0
  palabrasPregunta.forEach((palabra) => {
    if (palabrasPreguntaPestana.has(palabra)) {
      coincidencias += 1
    }
  })

  return coincidencias
}

function fusionarInformacionEnPestana(
  pestana: PestanaPaso,
  preguntaVisible: string,
  respuestaLimpia: string
): { actualizada: PestanaPaso; huboCambio: boolean } {
  const nuevosPasos = extraerPasos(respuestaLimpia)
  const actualizacionesPrevias = pestana.actualizaciones ?? []

  const contenidoActualNorm = normalizarPregunta(
    [
      pestana.textoLibre,
      ...pestana.pasos.flatMap((p) => [p.titulo, p.descripcion]),
      ...actualizacionesPrevias.flatMap((a) => [a.pregunta, a.respuesta]),
    ].join(" ")
  )
  const respuestaNorm = normalizarPregunta(respuestaLimpia)

  if (!respuestaLimpia || respuestaLimpia === "Desconocido") {
    return { actualizada: pestana, huboCambio: false }
  }

  if (respuestaNorm && contenidoActualNorm.includes(respuestaNorm)) {
    return { actualizada: pestana, huboCambio: false }
  }

  if (pestana.pasos.length > 0 && nuevosPasos.length > 0) {
    const titulosExistentes = new Set(
      pestana.pasos.map((p) => normalizarPregunta(p.titulo))
    )
    const pasosPorAgregar: PasoItem[] = []

    for (const np of nuevosPasos) {
      const claveTitulo = normalizarPregunta(np.titulo)
      if (titulosExistentes.has(claveTitulo)) continue
      titulosExistentes.add(claveTitulo)

      const siguienteNum = String(
        pestana.pasos.length + pasosPorAgregar.length + 1
      ).padStart(2, "0")

      pasosPorAgregar.push({
        numero: siguienteNum,
        titulo: np.titulo || "Desconocido",
        descripcion: np.descripcion || "Desconocido",
      })
    }

    if (pasosPorAgregar.length > 0) {
      return {
        actualizada: {
          ...pestana,
          pasos: [...pestana.pasos, ...pasosPorAgregar],
          actualizaciones: [
            ...actualizacionesPrevias,
            {
              id: `act-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
              pregunta: preguntaVisible,
              respuesta: respuestaLimpia,
            },
          ],
        },
        huboCambio: true,
      }
    }
  }

  return {
    actualizada: {
      ...pestana,
      actualizaciones: [
        ...actualizacionesPrevias,
        {
          id: `act-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
          pregunta: preguntaVisible,
          respuesta: respuestaLimpia,
        },
      ],
    },
    huboCambio: true,
  }
}

function obtenerClaveStorage(idConsulta?: string): string {
  const limpio = (idConsulta ?? "").trim()
  return `${STORAGE_PREFIX}${limpio || "general"}`
}

function leerPestanasDeLocalStorage(
  claveStorage: string,
  pestanaDefault: PestanaPaso
): PestanaPaso[] {
  if (typeof window === "undefined") return [pestanaDefault]
  try {
    const raw = window.localStorage.getItem(claveStorage)
    if (!raw) return [pestanaDefault]
    const parsed = JSON.parse(raw)
    if (!Array.isArray(parsed)) return [pestanaDefault]

    const vistas = new Set<string>([pestanaDefault.claveNormalizada])
    const limpias: PestanaPaso[] = [pestanaDefault]

    for (const item of parsed) {
      if (!item || typeof item.pregunta !== "string") continue
      if (item.id === DEFAULT_TAB_ID || item.esDefault) continue

      const preguntaLimpia = limpiarTexto(item.pregunta)
      const clave =
        typeof item.claveNormalizada === "string" && item.claveNormalizada.trim()
          ? item.claveNormalizada
          : normalizarPregunta(preguntaLimpia)

      if (!clave || vistas.has(clave)) continue
      vistas.add(clave)

      limpias.push({
        id: String(
          item.id || `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`
        ),
        pregunta: formatearPreguntaVisible(preguntaLimpia),
        claveNormalizada: clave,
        pasos: Array.isArray(item.pasos) ? item.pasos : [],
        textoLibre:
          typeof item.textoLibre === "string" && item.textoLibre.trim()
            ? limpiarTexto(item.textoLibre)
            : "Desconocido",
        actualizaciones: Array.isArray(item.actualizaciones)
          ? item.actualizaciones.map((act: any, i: number) => ({
              id: String(act?.id || `act-${i}`),
              pregunta: formatearPreguntaVisible(String(act?.pregunta || "")),
              respuesta: limpiarTexto(String(act?.respuesta || "")),
            }))
          : [],
      })
    }

    return limpias
  } catch {
    return [pestanaDefault]
  }
}

function guardarPestanasEnLocalStorage(
  claveStorage: string,
  pestanas: PestanaPaso[]
): void {
  if (typeof window === "undefined") return
  try {
    const sinDefault = pestanas.filter(
      (p) => !p.esDefault && p.id !== DEFAULT_TAB_ID
    )
    window.localStorage.setItem(claveStorage, JSON.stringify(sinDefault))
  } catch {
    // Ignorar errores de cuota o acceso restringido a storage
  }
}

function estilosBadgeCompatibilidad(estado: EstadoCompatibilidad): string {
  if (estado === "Compatible") {
    return "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200"
  }
  if (estado === "No compatible") {
    return "bg-rose-50 text-rose-700 ring-1 ring-rose-200"
  }
  return "bg-slate-100 text-slate-600 ring-1 ring-slate-200"
}

export function RecorridoViaExpres() {
  const ctx = useConsulta() as any

  const datos = ctx?.consultaConfirmada ?? ctx?.pendiente ?? null
  const idConsulta: string | undefined =
    datos?.trace?.query_run_id ??
    datos?.query_run_id ??
    datos?.query_id ??
    ctx?.conversationId

  const claveAnimacion = String(
    ctx?.consultaActivaId ?? idConsulta ?? "recorrido-default"
  )

  const claveStorage = useMemo(
    () => obtenerClaveStorage(idConsulta),
    [idConsulta]
  )

  const [pestanas, setPestanas] = useState<PestanaPaso[]>(() =>
    leerPestanasDeLocalStorage(
      obtenerClaveStorage(idConsulta),
      construirPestanaDefault("Desconocido")
    )
  )
  const [pestanaActivaId, setPestanaActivaId] = useState<string>(DEFAULT_TAB_ID)

  const textoAcumuladoPestanas = useMemo(
    () =>
      pestanas
        .map((p) =>
          [
            p.textoLibre,
            ...(p.actualizaciones ?? []).map((a) => a.respuesta),
          ].join("\n")
        )
        .join("\n"),
    [pestanas]
  )

  const compatibilidad = useMemo(
    () => resolverCompatibilidad(datos ?? ctx, textoAcumuladoPestanas),
    [datos, ctx, textoAcumuladoPestanas]
  )

  const pestanaDefault = useMemo(
    () => construirPestanaDefault(compatibilidad),
    [compatibilidad]
  )

  useEffect(() => {
    const cargadas = leerPestanasDeLocalStorage(claveStorage, pestanaDefault)
    setPestanas(cargadas)
    setPestanaActivaId((prevId) =>
      cargadas.some((p) => p.id === prevId) ? prevId : DEFAULT_TAB_ID
    )
  }, [claveStorage, pestanaDefault])

  useEffect(() => {
    guardarPestanasEnLocalStorage(claveStorage, pestanas)
  }, [claveStorage, pestanas])

  const agregarConsulta = useCallback(
    (preguntaRaw: string, respuestaRaw: string) => {
      const preguntaLimpia = limpiarTexto(preguntaRaw)
      const preguntaNorm = normalizarPregunta(preguntaLimpia)
      if (!preguntaNorm) return

      const preguntaVisible = formatearPreguntaVisible(preguntaLimpia)
      const respuestaLimpia = limpiarTexto(respuestaRaw)
      const palabrasPregunta = extraerPalabrasClave(preguntaLimpia)

      setPestanas((prev) => {
        let mejorIndice = -1
        let mejorPuntaje = 0

        prev.forEach((p, idx) => {
          if (p.esDefault || p.id === DEFAULT_TAB_ID) return
          const puntaje = calcularRelevanciaPestana(
            p,
            preguntaNorm,
            palabrasPregunta
          )
          if (puntaje > mejorPuntaje) {
            mejorPuntaje = puntaje
            mejorIndice = idx
          }
        })

        if (mejorIndice >= 0 && mejorPuntaje >= 2) {
          const objetivo = prev[mejorIndice]
          const { actualizada, huboCambio } = fusionarInformacionEnPestana(
            objetivo,
            preguntaVisible,
            respuestaLimpia
          )

          setPestanaActivaId(objetivo.id)

          if (!huboCambio) {
            return prev
          }

          const copia = [...prev]
          copia[mejorIndice] = actualizada
          return copia
        }

        const yaExisteExacto = prev.some(
          (p) => p.claveNormalizada === preguntaNorm
        )
        if (yaExisteExacto) {
          return prev
        }

        const nuevaPestana: PestanaPaso = {
          id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
          pregunta: preguntaVisible,
          claveNormalizada: preguntaNorm,
          pasos: extraerPasos(respuestaLimpia),
          textoLibre: respuestaLimpia || "Desconocido",
          actualizaciones: [],
        }

        const siguientes = [...prev, nuevaPestana]
        setPestanaActivaId(nuevaPestana.id)
        return siguientes
      })
    },
    []
  )

  useEffect(() => {
    const onConsultaAsistente = (event: Event) => {
      const customEvent = event as CustomEvent<{
        pregunta?: string
        respuesta?: string
      }>
      const pregunta = customEvent.detail?.pregunta ?? ""
      const respuesta = customEvent.detail?.respuesta ?? ""
      if (pregunta.trim()) {
        agregarConsulta(pregunta, respuesta)
      }
    }

    window.addEventListener("tadia:consulta-asistente", onConsultaAsistente)
    return () => {
      window.removeEventListener(
        "tadia:consulta-asistente",
        onConsultaAsistente
      )
    }
  }, [agregarConsulta])

  const pestanaActiva = useMemo(
    () => pestanas.find((p) => p.id === pestanaActivaId) ?? pestanas[0],
    [pestanas, pestanaActivaId]
  )

  const textoCompatibilidad =
    compatibilidad === "Compatible"
      ? "Compatible con Vía Exprés"
      : compatibilidad === "No compatible"
        ? "No compatible con Vía Exprés"
        : "Compatibilidad: Desconocido"

  const actualizacionesActivas = pestanaActiva?.actualizaciones ?? []
  const clavePestana = `${claveAnimacion}-${pestanaActiva?.id ?? "default"}`

  return (
    <section className="w-full max-w-full min-w-0 rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm sm:p-7">
      {/* Barra de pestañitas: deslizable en mobile, wrap en sm+ */}
      <div
        role="tablist"
        aria-label="Consultas de pasos"
        className="flex flex-nowrap items-center gap-2 overflow-x-auto border-b border-slate-100 pb-3 sm:flex-wrap sm:overflow-x-visible sm:pb-3.5"
      >
        {pestanas.map((pestana, index) => {
          const activa = pestana.id === pestanaActiva?.id
          return (
            <button
              key={pestana.id}
              type="button"
              role="tab"
              aria-selected={activa}
              onClick={() => setPestanaActivaId(pestana.id)}
              className={`min-h-9 shrink-0 cursor-pointer rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
                activa
                  ? "bg-[#EEF2FF] text-[#1D5FD6] ring-1 ring-[#BFDBFE]"
                  : "bg-slate-50 text-slate-600 hover:bg-slate-100"
              }`}
            >
              {pestana.esDefault
                ? "00 · Vía Exprés"
                : `${String(index).padStart(2, "0")} · ${pestana.pregunta}`}
            </button>
          )
        })}
      </div>

      {/* Contenido de la pestaña activa */}
      <div className="mt-4 min-w-0 sm:mt-5">
        <div className="flex flex-wrap items-start justify-between gap-2 sm:items-center">
          <h2 className="min-w-0 flex-1 break-words text-base font-bold tracking-tight text-slate-900 sm:text-lg">
            {pestanaActiva?.pregunta ? (
              <TextoAnimadoMixtura
                texto={pestanaActiva.pregunta}
                clave={`${clavePestana}-tit`}
              />
            ) : (
              "Desconocido"
            )}
          </h2>
          <span
            className={`shrink-0 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${estilosBadgeCompatibilidad(
              compatibilidad
            )}`}
          >
            <TextoCambioTypewriter
              texto={textoCompatibilidad}
              clave={`${claveAnimacion}-badge`}
            />
          </span>
        </div>

        {pestanaActiva && pestanaActiva.pasos.length > 0 ? (
          <ol className="mt-4 space-y-3.5 sm:space-y-4">
            {pestanaActiva.pasos.map((paso) => (
              <li
                key={paso.numero}
                className="flex min-w-0 items-start gap-3 sm:gap-3.5"
              >
                <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-[#EEF2FF] font-mono text-xs font-bold text-[#1D5FD6]">
                  {paso.numero}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="break-words text-sm font-bold text-slate-900">
                    <TextoAnimadoMixtura
                      texto={paso.titulo || "Desconocido"}
                      clave={`${clavePestana}-p-${paso.numero}-t`}
                    />
                  </p>
                  <p className="mt-0.5 break-words whitespace-pre-line text-xs leading-relaxed text-slate-500 sm:text-sm">
                    <TextoAnimadoMixtura
                      texto={paso.descripcion || "Desconocido"}
                      clave={`${clavePestana}-p-${paso.numero}-d`}
                      velocidadEscribirMs={9}
                      velocidadBorrarMs={4}
                    />
                  </p>
                </div>
              </li>
            ))}
          </ol>
        ) : (
          <p className="mt-4 break-words whitespace-pre-line text-xs leading-relaxed text-slate-600 sm:text-sm">
            <TextoAnimadoMixtura
              texto={pestanaActiva?.textoLibre || "Desconocido"}
              clave={`${clavePestana}-libre`}
              velocidadEscribirMs={9}
              velocidadBorrarMs={4}
            />
          </p>
        )}

        {/* Preguntas y respuestas de actualización resaltadas */}
        {actualizacionesActivas.length > 0 && (
          <div className="mt-5 space-y-3">
            {actualizacionesActivas.map((act) => (
              <div
                key={act.id}
                className="min-w-0 rounded-xl border border-[#BFDBFE] bg-[#F8FAFF] p-3.5 sm:p-4"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span className="shrink-0 rounded-md bg-[#1D5FD6] px-2 py-0.5 text-[10px] font-bold uppercase tracking-[0.08em] text-white">
                    ACTUALIZACIÓN
                  </span>
                  <p className="min-w-0 flex-1 break-words text-xs font-bold text-[#1E3A8A] sm:text-sm">
                    <TextoAnimadoMixtura
                      texto={act.pregunta}
                      clave={`${clavePestana}-${act.id}-q`}
                    />
                  </p>
                </div>
                <p className="mt-2 break-words whitespace-pre-line text-xs leading-relaxed text-slate-700 sm:text-sm">
                  <TextoAnimadoMixtura
                    texto={act.respuesta || "Desconocido"}
                    clave={`${clavePestana}-${act.id}-a`}
                    velocidadEscribirMs={9}
                    velocidadBorrarMs={4}
                  />
                </p>
              </div>
            ))}
          </div>
        )}

        {pestanaActiva?.esDefault && (
          <>
            <div className="mt-5 rounded-xl border border-emerald-200/80 bg-[#F2FBF5] px-4 py-3.5 sm:mt-6">
              <p className="text-[10px] font-bold uppercase tracking-[0.1em] text-[#15803D]">
                COSTO OFICIAL · HABILITACIÓN EXPRÉS (FUENTE F1)
              </p>
              <p className="mt-1 text-base font-bold text-slate-900">
                <TextoCambioTypewriter
                  texto={pestanaActiva.costoOficial || "Gratuito"}
                  clave={`${claveAnimacion}-costo`}
                />
              </p>
            </div>

            {pestanaActiva.notaPie && (
              <p className="mt-4 break-words text-xs leading-relaxed text-[#2563EB]">
                <TextoAnimadoMixtura
                  texto={pestanaActiva.notaPie}
                  clave={`${claveAnimacion}-nota`}
                  velocidadEscribirMs={9}
                  velocidadBorrarMs={4}
                />
              </p>
            )}
          </>
        )}
      </div>
    </section>
  )
}