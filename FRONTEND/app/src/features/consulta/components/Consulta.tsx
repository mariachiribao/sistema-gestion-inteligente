"use client"

import { useState } from "react"
import { consultar } from "../services/Consultar"
import consulta from "../../mapa/fixtures/consulta.json"
import { MapLoader } from "../../mapa/components/MapLoader"

export function Consulta() {
  const [texto, setTexto] = useState("")
  const [punto, setPunto] = useState({
    lat: consulta.context.location.latitude,
    lng: consulta.context.location.longitude,
  })

  async function onConsultar() {
    const respuesta = await consultar(texto)

    setPunto({
      lat: respuesta.context.location.latitude,
      lng: respuesta.context.location.longitude,
    })
  }

  return (
    <section className="flex w-full flex-col gap-4">
      <div className="flex w-full gap-2">
      <input
        className="w-full rounded border px-3 py-2"
        value={texto}
        onChange={(event) => setTexto(event.target.value)}
        placeholder="Qué querés hacer y dónde"
      />
      <button type="button" className="bg-blue-500 hover:bg-blue-700 text-white font-bold py-2 px-4 border border-blue-700 rounded" onClick={onConsultar}>
        Consultar
      </button>
    </div>
    <div className="w-full">
      <MapLoader lat={punto.lat} lng={punto.lng} />
    </div>
    </section>
  )
}