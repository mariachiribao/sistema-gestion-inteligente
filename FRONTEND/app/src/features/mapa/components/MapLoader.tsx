"use client"

import { useEffect, useState, type ComponentType } from "react"
import type { MapProps } from "../types.js"

export function MapLoader({lat, lng, height}: MapProps) {
  const [Mapa, setMapa] = useState<ComponentType<MapProps> | null>(null)

  useEffect(() => {
    import("./Map").then((m) => setMapa(() => m.AddressMap))
  }, [])

  if (!Mapa) return <div style={{ width: "100%", height: height }} />

  return <Mapa lat={lat} lng={lng} height={height} />
}