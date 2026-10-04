"use client"

import { useState } from "react"
import { consultar } from "../services/Consultar"
import consulta from "../../mapa/fixtures/consulta.json"
import { MapLoader } from "../../mapa/components/MapLoader"

export function Consulta() {
  const [texto, setTexto] = useState("")
  const [cargando, setCargando] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [resultado, setResultado] = useState<string | null>(null)
  const [punto, setPunto] = useState({
    lat: consulta.context.location.latitude,
    lng: consulta.context.location.longitude,
  })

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

      setPunto({
        lat: respuesta.context.location.latitude,
        lng: respuesta.context.location.longitude,
      })

      setResultado(respuesta.answer || "Consulta procesada con éxito.")
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ocurrió un error inesperado al realizar la consulta.")
    } finally {
      setCargando(false)
    }
  }

  function handleInputChange(event: React.ChangeEvent<HTMLInputElement>) {
    setTexto(event.target.value)
    if (error) setError(null)
  }

  return (
    <section className="flex w-full flex-col gap-4">
      <form onSubmit={onConsultar} className="flex flex-col gap-2">
        <div className="flex w-full gap-2">
          <input
            className={`w-full rounded border px-3 py-2 text-zinc-900 dark:text-zinc-100 dark:bg-zinc-900 transition-colors focus:outline-none focus:ring-2 ${
              error
                ? "border-red-500 focus:ring-red-200"
                : "border-zinc-300 dark:border-zinc-700 focus:ring-blue-200 dark:focus:ring-blue-900"
            }`}
            value={texto}
            onChange={handleInputChange}
            disabled={cargando}
            placeholder="Qué querés hacer y dónde (ej. Habilitar verdulería en Cabildo 2000)"
          />
          <button
            type="submit"
            disabled={cargando || !texto.trim()}
            className="flex items-center justify-center gap-2 min-w-[120px] rounded bg-blue-600 px-4 py-2 font-semibold text-white transition-colors hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {cargando ? (
              <>
                <svg className="h-4 w-4 animate-spin text-white" viewBox="0 0 24 24" fill="none">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z" />
                </svg>
                <span>Buscando...</span>
              </>
            ) : (
              "Consultar"
            )}
          </button>
        </div>

        {error && (
          <div className="rounded bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-800/50 p-2.5 text-sm text-red-700 dark:text-red-300 flex items-center gap-2">
            <svg className="h-4 w-4 shrink-0 text-red-500" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
            <span>{error}</span>
          </div>
        )}
      </form>

      {resultado && !cargando && (
        <div className="rounded border border-blue-200 bg-blue-50/60 p-3 text-sm text-blue-950 dark:border-blue-900/40 dark:bg-blue-950/30 dark:text-blue-200">
          <span className="font-semibold">Respuesta: </span>
          {resultado}
        </div>
      )}

      <div className="w-full overflow-hidden rounded border border-zinc-200 dark:border-zinc-800">
        <MapLoader lat={punto.lat} lng={punto.lng} />
      </div>
    </section>
  )
}