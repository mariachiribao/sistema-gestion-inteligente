"use client"

import { useEffect, useState, type ComponentType } from "react"
import type { Coordenadas } from "../types.js"

export function MapLoader(props: Coordenadas) {
  const [Mapa, setMapa] = useState<ComponentType<Coordenadas> | null>(null)

  useEffect(() => {
    import("./Map").then((m) => setMapa(() => m.AddressMap))
  }, [])

  if (!Mapa) return <div style={{ width: "100%", height: 700 }} />

  return <Mapa {...props} />
}